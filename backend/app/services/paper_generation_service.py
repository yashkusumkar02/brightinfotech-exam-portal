"""Shared Question Bank pre-generation and per-student varied Paper Assembly service (Modules 1, 2, 4, 6, 7, 11)."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import math
import random
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.ai.curriculum import (
    is_strict_curriculum_topics,
    resolve_curriculum_capabilities,
    validate_question_curriculum_and_difficulty,
)
from app.ai.question_generator import (
    AIProviderError,
    BatchParseError,
    BatchValidationError,
    _estimate_cost_usd,
    _meaningful_tokens,
    _resolve_model_for_provider,
    _slice_chunk_counts,
    _tokenize,
    classify_duplicate,
    compute_question_fingerprint,
    compute_structural_signature,
    generate_questions_from_syllabus,
    is_semantically_duplicate,
)
from app.models.models import (
    AIGenerationLog,
    Admin,
    Exam,
    ExamAssignment,
    ExamAttempt,
    ExamGenerationJob,
    ExamGenerationLog,
    ExamQuestionAllocation,
    InstituteSettings,
    QuestionBank,
    SecurityAuditLog,
    Student,
    StudentExamPaper,
    StudentExamPaperQuestion,
)
from app.schemas.schemas import AIGenerateRequest
from app.services.ai_provider_manager import get_ordered_provider_chain, record_provider_health

_exam_gen_locks: Dict[str, threading.Lock] = {}
_exam_gen_locks_guard = threading.Lock()


def _get_exam_gen_lock(exam_id: str) -> threading.Lock:
    with _exam_gen_locks_guard:
        if exam_id not in _exam_gen_locks:
            _exam_gen_locks[exam_id] = threading.Lock()
        return _exam_gen_locks[exam_id]


def compute_shared_bank_targets(
    exam: Exam,
    num_students: int,
    reserve_ratio: float = 1.5,
) -> Dict[str, int]:
    """Calculate token-optimized shared Question Bank size supporting varied student combinations."""
    ratio = max(1.0, float(reserve_ratio or getattr(exam, "paper_reserve_ratio", 1.5) or 1.5))
    counts = {
        "mcq": int(exam.mcq_count or 0),
        "output_based": int(exam.output_count or 0),
        "coding": int(exam.coding_count or 0),
    }
    targets: Dict[str, int] = {}
    for qtype, needed in counts.items():
        if needed <= 0:
            targets[qtype] = 0
        elif num_students <= 1 or ratio <= 1.0:
            targets[qtype] = needed
        else:
            extra_min = 2 if needed >= 3 else 1
            desired = max(needed + extra_min, math.ceil(needed * ratio))
            # Never generate more than needed * num_students (or overly excessive bank on huge batches)
            upper = max(needed + extra_min, min(needed * num_students, needed * 3))
            targets[qtype] = min(desired, upper)
    return targets


def _normalize_marks_for_paper(questions: List[QuestionBank], target_total: float) -> List[float]:
    raw_sum = sum(float(q.marks or 1.0) for q in questions) or 1.0
    scale = float(target_total) / raw_sum
    marks_list: List[float] = []
    running = 0.0
    for idx, q in enumerate(questions):
        if idx < len(questions) - 1:
            m = round(float(q.marks or 1.0) * scale, 2)
            if m <= 0:
                m = round(float(target_total) / len(questions), 2)
            marks_list.append(m)
            running += m
        else:
            marks_list.append(round(max(0.5, float(target_total) - running), 2))
    return marks_list


def _allocate_counts_largest_remainder(total: int, ratios: Dict[str, float]) -> Dict[str, int]:
    if total <= 0:
        return {"easy": 0, "medium": 0, "hard": 0}
    raw = {k: max(0.0, float(ratios.get(k, 0.0))) * total for k in ("easy", "medium", "hard")}
    counts = {k: int(math.floor(raw[k])) for k in raw}
    rem = total - sum(counts.values())
    for k in sorted(raw.keys(), key=lambda d: raw[d] - math.floor(raw[d]), reverse=True):
        if rem <= 0:
            break
        counts[k] += 1
        rem -= 1
    return counts


def revalidate_exam_question_row(exam: Exam, row: QuestionBank) -> Tuple[bool, str, Dict[str, Any]]:
    """Run live curriculum + structural compliance check for a QuestionBank row against exam.syllabus_topics."""
    if not row.is_approved:
        reason = "Needs Review: Question is not approved for examination delivery."
        return False, reason, {"curriculum_compatible": False, "status": "needs_review", "notes": reason}

    if row.question_type in ("mcq", "output_based"):
        opts = list(row.options or [])
        if not row.correct_answer or row.correct_answer not in opts:
            reason = "Rejected: Objective question is missing a valid correct answer matching its options."
            return False, reason, {"curriculum_compatible": False, "status": "rejected", "notes": reason}
    elif row.question_type == "coding":
        if not (row.public_test_cases or []) and not (row.hidden_test_cases or []):
            reason = "Rejected: Coding question has no test cases."
            return False, reason, {"curriculum_compatible": False, "status": "rejected", "notes": reason}

    selected_topics = list(exam.syllabus_topics or [])
    strict_topics = is_strict_curriculum_topics(selected_topics)
    # Run AST + concept check on ALL coding questions when syllabus_topics is configured,
    # and on ALL question types when granular checklist topics are selected.
    if selected_topics and (strict_topics or row.question_type == "coding"):
        ok, err, summary = validate_question_curriculum_and_difficulty(
            language=getattr(exam, "coding_language", "python") or "python",
            selected_topics=selected_topics,
            difficulty=row.difficulty or "easy",
            question_type=row.question_type or "coding",
            question_text=row.question_text or "",
            topic=row.topic or "",
            code_snippet=row.code_snippet,
            reference_solution=row.reference_solution,
            starter_code=row.starter_code,
            input_format=row.input_description or "",
            output_format=row.output_description or "",
            test_cases=[*(row.public_test_cases or []), *(row.hidden_test_cases or [])],
        )
        if not ok:
            return False, err or "Curriculum validation failed.", summary
        return True, "", summary

    summary = dict(getattr(row, "validation_summary", None) or {})
    summary.setdefault("curriculum_compatible", True)
    summary["status"] = "valid"
    summary["checked_topics"] = selected_topics
    return True, "", summary


def evaluate_exam_syllabus_compliance(
    db: Session,
    exam: Exam,
    *,
    persist: bool = True,
) -> Dict[str, Any]:
    """Audit all active bank questions & active student papers against the latest exam syllabus."""
    bank_ver = int(getattr(exam, "question_bank_version", 1) or 1)
    rows = (
        db.query(QuestionBank)
        .filter(
            QuestionBank.exam_id == exam.id,
            QuestionBank.question_bank_version == bank_ver,
        )
        .order_by(QuestionBank.sort_order.asc(), QuestionBank.created_at.asc())
        .all()
    )

    validated_cnt = 0
    rejected_cnt = 0
    needs_review_cnt = 0
    rejected_items: List[Dict[str, Any]] = []
    dirty = False

    for row in rows:
        is_ok, reason, summary = revalidate_exam_question_row(exam, row)
        if is_ok:
            validated_cnt += 1
            if persist and (row.validation_status != "valid" or not bool(getattr(row, "syllabus_topic_verified", True))):
                row.validation_status = "valid"
                row.syllabus_topic_verified = True
                row.validation_summary = summary
                dirty = True
        else:
            item_status = summary.get("status", "rejected")
            if item_status == "needs_review":
                needs_review_cnt += 1
            else:
                rejected_cnt += 1
            if persist:
                target_val_status = "needs_review" if item_status == "needs_review" else "rejected"
                if row.validation_status != target_val_status or bool(getattr(row, "syllabus_topic_verified", True)):
                    row.validation_status = target_val_status
                    row.syllabus_topic_verified = False
                    row.validation_summary = summary
                    dirty = True
            rejected_items.append({
                "id": row.id,
                "topic": row.topic,
                "question_type": row.question_type,
                "difficulty": row.difficulty,
                "question_text": (row.question_text or "")[:180],
                "status": item_status,
                "reason": reason,
            })

    active_papers = (
        db.query(StudentExamPaper)
        .filter(
            StudentExamPaper.exam_id == exam.id,
            StudentExamPaper.is_active.is_(True),
            StudentExamPaper.status == "ready",
        )
        .all()
    )
    row_by_id = {r.id: r for r in rows}
    paper_invalid_reasons: List[str] = []
    for p in active_papers:
        if int(getattr(p, "question_bank_version", 1) or 1) != bank_ver:
            paper_invalid_reasons.append(f"Student paper v{p.paper_version} belongs to outdated bank version.")
            continue
        pqs = db.query(StudentExamPaperQuestion).filter(StudentExamPaperQuestion.paper_id == p.id).all()
        for pq in pqs:
            q_row = row_by_id.get(pq.question_id)
            if not q_row or q_row.validation_status != "valid" or not bool(getattr(q_row, "syllabus_topic_verified", True)):
                paper_invalid_reasons.append(
                    f"Paper includes unvalidated/rejected question {pq.question_id[:8]}."
                )

    papers_outdated = bool(getattr(exam, "papers_outdated", False)) or bool(paper_invalid_reasons)
    if dirty and persist:
        if rejected_cnt > 0 or papers_outdated:
            exam.papers_ready = False
        db.commit()

    publish_block_reason = None
    if papers_outdated:
        publish_block_reason = "Syllabus or bank changed; existing generated papers are outdated and must be regenerated."
    elif rejected_cnt > 0 or needs_review_cnt > 0:
        publish_block_reason = (
            f"{rejected_cnt} rejected and {needs_review_cnt} review-pending question(s) fail syllabus compliance."
        )
    elif len(rows) == 0:
        publish_block_reason = "No validated questions generated for the current syllabus yet."

    return {
        "exam_id": exam.id,
        "selected_syllabus_topics": list(exam.syllabus_topics or []),
        "syllabus_snapshot": list(getattr(exam, "syllabus_snapshot", None) or exam.syllabus_topics or []),
        "question_bank_version": bank_ver,
        "total_generated": len(rows),
        "curriculum_validated": validated_cnt,
        "rejected": rejected_cnt,
        "needs_review": needs_review_cnt,
        "papers_outdated": papers_outdated,
        "publish_blocked": bool(publish_block_reason),
        "publish_block_reason": publish_block_reason,
        "rejected_questions": rejected_items,
    }


def compute_question_bank_readiness(
    db: Session,
    exam: Exam,
    *,
    num_students: Optional[int] = None,
    reserve_ratio: Optional[float] = None,
) -> Dict[str, Any]:
    """Audit Question Bank quotas per type & difficulty plus answer/test-case readiness."""
    if num_students is None:
        assigned_sids = [a.student_id for a in db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).all()]
        num_students = (
            db.query(Student).filter(Student.id.in_(assigned_sids), Student.is_active.is_(True)).count()
            if assigned_sids
            else 0
        )

    eff_ratio = float(reserve_ratio or getattr(exam, "paper_reserve_ratio", 1.5) or 1.5)
    targets = compute_shared_bank_targets(exam, max(1, int(num_students or 0)), reserve_ratio=eff_ratio)
    req_per_student = {
        "mcq": int(exam.mcq_count or 0),
        "output_based": int(exam.output_count or 0),
        "coding": int(exam.coding_count or 0),
    }

    bank_ver = int(getattr(exam, "question_bank_version", 1) or 1)
    candidate_rows = (
        db.query(QuestionBank)
        .filter(
            QuestionBank.exam_id == exam.id,
            QuestionBank.question_bank_version == bank_ver,
            QuestionBank.is_approved.is_(True),
            QuestionBank.validation_status == "valid",
        )
        .all()
    )
    valid_rows: List[QuestionBank] = []
    syllabus_verified = True
    for r in candidate_rows:
        ok_curr, _err_curr, _sum_curr = revalidate_exam_question_row(exam, r)
        if ok_curr:
            valid_rows.append(r)
        else:
            syllabus_verified = False

    by_type: Dict[str, List[QuestionBank]] = defaultdict(list)
    diff_valid = Counter()
    answer_keys_valid = True
    coding_tests_valid = True

    for row in valid_rows:
        if row.question_type in ("mcq", "output_based", "coding"):
            by_type[row.question_type].append(row)
        diff_valid[row.difficulty or "medium"] += 1
        if row.question_type in ("mcq", "output_based"):
            opts = list(row.options or [])
            if not row.correct_answer or row.correct_answer not in opts:
                answer_keys_valid = False
        elif row.question_type == "coding":
            if not (row.public_test_cases or []) and not (row.hidden_test_cases or []):
                coding_tests_valid = False
        if not bool(getattr(row, "syllabus_topic_verified", True)):
            syllabus_verified = False

    # Aggregate batch telemetry from latest generation job logs
    latest_job = (
        db.query(ExamGenerationJob)
        .filter(ExamGenerationJob.exam_id == exam.id, ExamGenerationJob.question_bank_version == bank_ver)
        .order_by(ExamGenerationJob.created_at.desc())
        .first()
    )
    telemetry_by_type: Dict[str, Dict[str, int]] = defaultdict(lambda: {"generated": 0, "duplicate": 0, "rejected": 0})
    if latest_job:
        job_logs = (
            db.query(ExamGenerationLog)
            .filter(ExamGenerationLog.job_id == latest_job.id, ExamGenerationLog.stage == "question_bank")
            .all()
        )
        for lg in job_logs:
            qt_key = lg.question_type_target or "mixed"
            telemetry_by_type[qt_key]["generated"] += int(getattr(lg, "generated_count", 0) or 0)
            telemetry_by_type[qt_key]["duplicate"] += int(getattr(lg, "duplicate_count", 0) or 0)
            telemetry_by_type[qt_key]["rejected"] += int(getattr(lg, "rejected_count", 0) or 0)

    labels = {"mcq": "MCQ", "output_based": "Output Prediction", "coding": "Coding"}
    categories: Dict[str, Dict[str, Any]] = {}
    missing_summary: List[str] = []
    type_quotas_met = True
    paper_types_met = True

    for qt in ("mcq", "output_based", "coding"):
        req_cnt = int(targets.get(qt, 0))
        min_cnt = int(req_per_student.get(qt, 0))
        val_cnt = len(by_type[qt])
        miss_cnt = max(0, req_cnt - val_cnt)
        if req_cnt > 0 and val_cnt < req_cnt:
            type_quotas_met = False
        if min_cnt > 0 and val_cnt < min_cnt:
            paper_types_met = False
        if miss_cnt > 0:
            missing_summary.append(f"{miss_cnt} {labels[qt]} question{'s' if miss_cnt != 1 else ''}")
        if req_cnt == 0 and val_cnt == 0:
            continue
        tel = telemetry_by_type[qt]
        categories[qt] = {
            "question_type": qt,
            "label": labels[qt],
            "required": req_cnt,
            "paper_minimum": min_cnt,
            "generated": tel["generated"] if tel["generated"] > 0 else val_cnt,
            "validated": val_cnt,
            "duplicate": tel["duplicate"],
            "rejected": tel["rejected"],
            "missing": miss_cnt,
            "status": "complete" if miss_cnt == 0 else ("not_started" if val_cnt == 0 else "incomplete"),
        }

    total_required = sum(targets.values())
    total_validated = sum(len(by_type[qt]) for qt in ("mcq", "output_based", "coding"))
    total_missing = sum(max(0, targets[qt] - len(by_type[qt])) for qt in ("mcq", "output_based", "coding"))

    allowed_total_q = sum(req_per_student.values())
    diff_sum_exam = int(exam.easy_count or 0) + int(exam.medium_count or 0) + int(exam.hard_count or 0)
    if diff_sum_exam == allowed_total_q and allowed_total_q > 0:
        diff_ratios = {
            "easy": int(exam.easy_count or 0) / allowed_total_q,
            "medium": int(exam.medium_count or 0) / allowed_total_q,
            "hard": int(exam.hard_count or 0) / allowed_total_q,
        }
    else:
        dmode = exam.difficulty if exam.difficulty in ("easy", "medium", "hard") else "mixed"
        diff_ratios = (
            {"easy": 1.0, "medium": 0.0, "hard": 0.0}
            if dmode == "easy"
            else {"easy": 0.0, "medium": 1.0, "hard": 0.0}
            if dmode == "medium"
            else {"easy": 0.0, "medium": 0.0, "hard": 1.0}
            if dmode == "hard"
            else {"easy": 0.2, "medium": 0.5, "hard": 0.3}
        )
    diff_targets = _allocate_counts_largest_remainder(total_required, diff_ratios)
    min_diff_targets = _allocate_counts_largest_remainder(allowed_total_q, diff_ratios)
    difficulty_info = {
        d: {
            "required": diff_targets[d],
            "paper_minimum": min_diff_targets[d],
            "validated": int(diff_valid[d]),
            "missing": max(0, diff_targets[d] - int(diff_valid[d])),
        }
        for d in ("easy", "medium", "hard")
    }
    difficulty_met = all(diff_valid[d] >= min_diff_targets[d] for d in ("easy", "medium", "hard"))

    checks = {
        "total_count_met": total_validated >= total_required and total_validated >= allowed_total_q,
        "type_quotas_met": type_quotas_met,
        "paper_minimums_met": paper_types_met,
        "difficulty_distribution_met": difficulty_met,
        "marks_valid": float(exam.total_marks or 0) > 0,
        "answer_keys_valid": answer_keys_valid,
        "coding_test_cases_valid": coding_tests_valid,
        "syllabus_verified": syllabus_verified,
    }
    ready_for_papers = bool(paper_types_met and checks["marks_valid"] and answer_keys_valid and coding_tests_valid)
    bank_complete = bool(type_quotas_met and ready_for_papers and total_missing == 0)

    return {
        "ready_for_papers": ready_for_papers,
        "bank_complete": bank_complete,
        "total_required": total_required,
        "total_validated": total_validated,
        "total_missing": total_missing,
        "missing_summary": missing_summary,
        "categories": categories,
        "difficulty": difficulty_info,
        "checks": checks,
    }


def _select_varied_questions_for_student(
    *,
    exam: Exam,
    student_id: str,
    pool_by_type: Dict[str, List[QuestionBank]],
    usage_counts: Dict[str, int],
    seen_signatures: Set[Tuple[str, ...]],
) -> List[QuestionBank]:
    """Select questions matching type & difficulty quotas while preferring least-used questions and unique combinations."""
    req_by_type = {
        "mcq": int(exam.mcq_count or 0),
        "output_based": int(exam.output_count or 0),
        "coding": int(exam.coding_count or 0),
    }
    seed_hex = hashlib.sha256(f"{exam.id}:{student_id}:{exam.question_bank_version}:{len(seen_signatures)}".encode()).hexdigest()
    rng = random.Random(int(seed_hex, 16))

    diff_total = int(exam.easy_count or 0) + int(exam.medium_count or 0) + int(exam.hard_count or 0)
    total_q = sum(req_by_type.values())
    has_diff_target = diff_total == total_q and total_q > 0
    target_diff = {
        "easy": int(exam.easy_count or 0),
        "medium": int(exam.medium_count or 0),
        "hard": int(exam.hard_count or 0),
    }

    best_selection: List[QuestionBank] = []
    best_diff_penalty = 10**9

    for attempt_try in range(18):
        candidate_list: List[QuestionBank] = []
        used_ids: Set[str] = set()

        for qtype, needed in req_by_type.items():
            if needed <= 0:
                continue
            avail = list(pool_by_type.get(qtype, []))
            if len(avail) < needed:
                raise ValueError(f"Insufficient validated '{qtype}' questions ({len(avail)}/{needed}).")

            # Add subtle random jitter on top of global usage frequency to create varied combinations
            rng.shuffle(avail)
            avail.sort(key=lambda q: (usage_counts[q.id] + (attempt_try % 3) * rng.random()))

            picked: List[QuestionBank] = []
            remaining = [q for q in avail if q.id not in used_ids]
            if has_diff_target:
                cur_diff = Counter(q.difficulty for q in candidate_list)
                for _ in range(needed):
                    remaining.sort(
                        key=lambda q: (
                            0 if cur_diff[q.difficulty] < target_diff.get(q.difficulty, 0) else 1,
                            usage_counts[q.id],
                            rng.random(),
                        )
                    )
                    if not remaining:
                        break
                    chosen = remaining.pop(0)
                    picked.append(chosen)
                    used_ids.add(chosen.id)
                    cur_diff[chosen.difficulty] += 1
            else:
                for q in remaining:
                    picked.append(q)
                    used_ids.add(q.id)
                    if len(picked) == needed:
                        break
            candidate_list.extend(picked)

        sig = tuple(sorted(q.id for q in candidate_list))
        diff_actual = Counter(q.difficulty for q in candidate_list)
        penalty = (
            sum(abs(diff_actual[d] - target_diff[d]) for d in ("easy", "medium", "hard"))
            if has_diff_target
            else 0
        )

        if not best_selection or penalty < best_diff_penalty:
            best_selection = candidate_list
            best_diff_penalty = penalty

        if sig not in seen_signatures and penalty == 0:
            best_selection = candidate_list
            break
        if sig not in seen_signatures and attempt_try >= 6:
            best_selection = candidate_list
            break

    return best_selection


def _persist_student_paper_from_selection(
    db: Session,
    *,
    exam: Exam,
    student: Student,
    questions: List[QuestionBank],
    paper_version: int,
    provider_used: Optional[str],
) -> StudentExamPaper:
    """Create StudentExamPaper, StudentExamPaperQuestion, and synced ExamQuestionAllocation rows atomically."""
    ordered = list(questions)
    seed_hex = hashlib.sha256(f"{exam.id}:{student.id}:v{paper_version}".encode()).hexdigest()
    rng = random.Random(int(seed_hex, 16))
    if exam.randomize_questions:
        rng.shuffle(ordered)

    marks_list = _normalize_marks_for_paper(ordered, float(exam.total_marks))

    # Deactivate any prior active papers for this student on this exam
    for prev in (
        db.query(StudentExamPaper)
        .filter(
            StudentExamPaper.exam_id == exam.id,
            StudentExamPaper.student_id == student.id,
            StudentExamPaper.is_active.is_(True),
        )
        .all()
    ):
        prev.is_active = False
        if prev.status == "ready":
            prev.status = "invalidated"

    paper = StudentExamPaper(
        exam_id=exam.id,
        student_id=student.id,
        paper_version=paper_version,
        question_bank_version=int(getattr(exam, "question_bank_version", 1) or 1),
        status="ready",
        is_active=True,
        total_marks=float(exam.total_marks),
        question_count=len(ordered),
        provider_used=provider_used,
        generated_at=datetime.now(timezone.utc),
    )
    db.add(paper)
    db.flush()

    # Sync ExamQuestionAllocation so execution, evaluation, and reporting queries stay consistent
    db.query(ExamQuestionAllocation).filter(
        ExamQuestionAllocation.exam_id == exam.id,
        ExamQuestionAllocation.student_id == student.id,
    ).delete()
    db.flush()

    for idx, (q, alloc_m) in enumerate(zip(ordered, marks_list), start=1):
        opt_order = list(range(len(q.options))) if q.options else []
        if exam.randomize_options and len(opt_order) > 1:
            rng.shuffle(opt_order)

        db.add(
            StudentExamPaperQuestion(
                paper_id=paper.id,
                exam_id=exam.id,
                student_id=student.id,
                question_id=q.id,
                question_order=idx,
                option_order=opt_order,
                allocated_marks=float(alloc_m),
            )
        )
        db.add(
            ExamQuestionAllocation(
                exam_id=exam.id,
                student_id=student.id,
                paper_id=paper.id,
                paper_version=paper_version,
                question_id=q.id,
                question_order=idx,
                option_order=opt_order,
                allocated_marks=float(alloc_m),
            )
        )

    db.flush()
    return paper


def generate_and_prepare_exam_papers(
    db: Session,
    exam_id: str,
    *,
    preferred_provider: Optional[str] = None,
    preferred_model: Optional[str] = None,
    reserve_ratio: Optional[float] = None,
    resume: bool = True,
    mode: str = "full",
    only_types: Optional[List[str]] = None,
    assemble_if_ready: bool = True,
    admin_id: Optional[str] = None,
    admin_email: Optional[str] = None,
    existing_job_id: Optional[str] = None,
) -> ExamGenerationJob:
    """Pre-generate shared validated QuestionBank + individual varied StudentExamPapers for all assigned students.

    Modes:
    - "full": resume/fill missing bank questions (or fresh version if resume=False) then assemble student papers.
    - "bank": generate/fill shared bank only (no paper assembly unless assemble_if_ready=True).
    - "missing": generate ONLY missing question types/difficulties preserving all existing valid questions.
    - "assemble": validate bank readiness and assemble papers from DB with ZERO LLM requests.
    """
    lock = _get_exam_gen_lock(exam_id)
    with lock:
        exam = db.query(Exam).filter(Exam.id == exam_id).first()
        if not exam:
            raise ValueError("Examination not found.")
        if exam.is_archived or exam.status == "archived":
            raise ValueError("Restore archived examination before generating papers.")

        assignments = (
            db.query(ExamAssignment)
            .filter(ExamAssignment.exam_id == exam.id)
            .order_by(ExamAssignment.student_id.asc())
            .all()
        )
        if not assignments:
            raise ValueError("Assign at least one student or batch before generating question papers.")

        allowed_total_q = int(exam.mcq_count or 0) + int(exam.output_count or 0) + int(exam.coding_count or 0)
        if allowed_total_q <= 0:
            raise ValueError("Configure at least 1 question across MCQ, Output Prediction, or Programming.")

        assigned_student_ids = [a.student_id for a in assignments]
        students_map = {
            s.id: s
            for s in db.query(Student).filter(Student.id.in_(assigned_student_ids), Student.is_active.is_(True)).all()
        }
        eligible_students = [students_map[sid] for sid in assigned_student_ids if sid in students_map]
        if not eligible_students:
            raise ValueError("No active assigned students found.")

        bank_version = int(getattr(exam, "question_bank_version", 1) or 1)
        if not resume and mode == "full":
            has_started_attempts = db.query(ExamAttempt).filter(ExamAttempt.exam_id == exam.id).count() > 0
            if not has_started_attempts:
                bank_version += 1
                exam.question_bank_version = bank_version
                exam.papers_ready = False
                for p in (
                    db.query(StudentExamPaper)
                    .filter(StudentExamPaper.exam_id == exam.id, StudentExamPaper.is_active.is_(True))
                    .all()
                ):
                    p.is_active = False
                    if p.status == "ready":
                        p.status = "invalidated"
                db.flush()

        eff_ratio = float(reserve_ratio or getattr(exam, "paper_reserve_ratio", 1.5) or 1.5)
        targets = compute_shared_bank_targets(exam, len(eligible_students), reserve_ratio=eff_ratio)
        total_bank_required = sum(targets.values())
        token_budget = int(getattr(exam, "max_tokens_budget", None) or 200000)

        job = db.query(ExamGenerationJob).filter(ExamGenerationJob.id == existing_job_id).first() if existing_job_id else None
        if job:
            job.status = "running"
            job.question_bank_version = bank_version
            job.provider_selected = preferred_provider or exam.selected_ai_provider
            job.model_selected = preferred_model or exam.selected_ai_model
            job.total_required_bank_questions = total_bank_required
            job.assigned_students_total = len(eligible_students)
            job.token_budget = token_budget
            job.started_at = job.started_at or datetime.now(timezone.utc)
        else:
            job = ExamGenerationJob(
                exam_id=exam.id,
                status="running",
                question_bank_version=bank_version,
                provider_selected=preferred_provider or exam.selected_ai_provider,
                model_selected=preferred_model or exam.selected_ai_model,
                total_required_bank_questions=total_bank_required,
                assigned_students_total=len(eligible_students),
                token_budget=token_budget,
                started_at=datetime.now(timezone.utc),
            )
            db.add(job)
        db.flush()

        # Load & re-validate existing QuestionBank rows against the LATEST exam syllabus
        # so stale/legacy questions from unselected topics can NEVER enter paper assembly.
        existing_bank_rows_raw = (
            db.query(QuestionBank)
            .filter(
                QuestionBank.exam_id == exam.id,
                QuestionBank.question_bank_version == bank_version,
                QuestionBank.is_approved.is_(True),
                QuestionBank.validation_status == "valid",
            )
            .all()
        )
        existing_bank_rows: List[QuestionBank] = []
        legacy_rejected = False
        for cand_row in existing_bank_rows_raw:
            ok_curr, _err_curr, sum_curr = revalidate_exam_question_row(exam, cand_row)
            if ok_curr:
                existing_bank_rows.append(cand_row)
            else:
                cand_row.validation_status = "rejected"
                cand_row.syllabus_topic_verified = False
                cand_row.validation_summary = sum_curr
                legacy_rejected = True
        if legacy_rejected:
            db.flush()
        valid_by_type: Dict[str, List[QuestionBank]] = defaultdict(list)
        seen_fps: Set[str] = set()
        seen_structural: Set[str] = set()
        seen_tokens: List[Set[str]] = []
        code_token_sets: List[Set[str]] = []
        avoid_stems_by_type: Dict[str, List[str]] = defaultdict(list)
        existing_diff_counts: Counter = Counter()

        for row in existing_bank_rows:
            if row.question_type in ("mcq", "output_based", "coding"):
                valid_by_type[row.question_type].append(row)
            existing_diff_counts[row.difficulty or "medium"] += 1
            fp = row.question_fingerprint or compute_question_fingerprint(row.question_text, row.code_snippet)
            seen_fps.add(fp)
            sfp = getattr(row, "structural_fingerprint", None) or compute_structural_signature(
                row.question_type,
                row.question_text,
                row.code_snippet,
                row.reference_solution,
                row.correct_answer,
                [*(row.public_test_cases or []), *(row.hidden_test_cases or [])],
            )
            if sfp:
                seen_structural.add(sfp)
            seen_tokens.append(_meaningful_tokens(row.question_text, row.code_snippet))
            code_token_sets.append(_meaningful_tokens("", row.code_snippet or row.reference_solution) if (row.code_snippet or row.reference_solution) else set())
            stem_preview = row.question_text
            if row.code_snippet:
                stem_preview = f"{row.question_text[:60]} | code: {row.code_snippet.strip()[:65]}"
            avoid_stems_by_type[row.question_type].append(stem_preview)

        reused_cnt = sum(min(len(valid_by_type[qt]), targets[qt]) for qt in targets)
        job.questions_reused = reused_cnt
        job.questions_validated = sum(len(valid_by_type[qt]) for qt in targets)
        db.commit()

        rem_needed = {qt: max(0, targets[qt] - len(valid_by_type[qt])) for qt in targets}
        if only_types:
            allowed_only = set(only_types)
            rem_needed = {qt: (cnt if qt in allowed_only else 0) for qt, cnt in rem_needed.items()}
        if mode == "assemble":
            rem_needed = {qt: 0 for qt in targets}
        total_missing_bank = sum(rem_needed.values())

        # Difficulty targets scaled to bank target (tracking remaining missing difficulties too!)
        diff_sum_exam = int(exam.easy_count or 0) + int(exam.medium_count or 0) + int(exam.hard_count or 0)
        if diff_sum_exam == allowed_total_q and allowed_total_q > 0:
            diff_ratios = {
                "easy": int(exam.easy_count or 0) / allowed_total_q,
                "medium": int(exam.medium_count or 0) / allowed_total_q,
                "hard": int(exam.hard_count or 0) / allowed_total_q,
            }
        else:
            dmode = exam.difficulty if exam.difficulty in ("easy", "medium", "hard") else "mixed"
            diff_ratios = (
                {"easy": 1.0, "medium": 0.0, "hard": 0.0}
                if dmode == "easy"
                else {"easy": 0.0, "medium": 1.0, "hard": 0.0}
                if dmode == "medium"
                else {"easy": 0.0, "medium": 0.0, "hard": 1.0}
                if dmode == "hard"
                else {"easy": 0.2, "medium": 0.5, "hard": 0.3}
            )
        bank_diff_targets = _allocate_counts_largest_remainder(total_bank_required, diff_ratios)
        rem_diff = {d: max(0, bank_diff_targets[d] - int(existing_diff_counts[d])) for d in ("easy", "medium", "hard")}

        provider_chain = get_ordered_provider_chain(
            db,
            preferred_provider=preferred_provider or exam.selected_ai_provider,
            preferred_model=preferred_model or exam.selected_ai_model,
        )

        last_provider_used: Optional[str] = None
        last_error_msg: Optional[str] = None
        prompt_tok_total = 0
        comp_tok_total = 0
        cost_total = 0.0
        generated_new_cnt = 0
        duplicate_q_cnt = 0
        rejected_q_cnt = 0
        failed_q_cnt = 0

        if total_missing_bank > 0:
            if not provider_chain:
                job.status = "partial_failed" if job.questions_validated > 0 else "failed"
                job.error_message = "No enabled AI provider with valid credentials configured in Admin Settings -> AI Providers."
                db.add(
                    ExamGenerationLog(
                        job_id=job.id,
                        exam_id=exam.id,
                        stage="question_bank",
                        status="failed",
                        batch_status="BATCH_FAILED",
                        message=job.error_message,
                    )
                )
                db.commit()
                return job

            provider_idx = 0
            max_batch_cap = 5

            def _pick_round_counts(rem_map: Dict[str, int], *, boost_buffer: bool, batch_cap: int) -> Tuple[Dict[str, int], Dict[str, int], str]:
                non_zero = [qt for qt, cnt in rem_map.items() if cnt > 0]
                if mode == "missing" or len(non_zero) == 1 or boost_buffer:
                    # Target the category with remaining shortfall individually for higher accuracy
                    target_qt = max(non_zero, key=lambda qt: rem_map[qt])
                    needed_qt = rem_map[target_qt]
                    eff_cap = min(batch_cap, 3) if target_qt == "coding" else batch_cap
                    base = {qt: (min(eff_cap, needed_qt) if qt == target_qt else 0) for qt in rem_map}
                    req = dict(base)
                    if boost_buffer and req[target_qt] < eff_cap:
                        req[target_qt] = min(eff_cap, req[target_qt] + 1)
                    return base, req, target_qt

                base = _slice_chunk_counts(rem_map, max_total=batch_cap)
                req = dict(base)
                return base, req, "mixed"

            round_num = 0
            max_rounds = max(8, total_missing_bank * 3 + 4)
            allowed_topics = list(exam.syllabus_topics or [])
            caps = resolve_curriculum_capabilities(allowed_topics)
            coding_hints = [
                "Focus coding problems strictly on arithmetic/numeric stdin->stdout using int(input())/float(input()) and print().",
            ]
            if caps["allow_if"]:
                coding_hints.append("Focus coding problems on simple decision-making using if / if-elif-else with input().")
            if caps["allow_for"] or caps["allow_while"]:
                coding_hints.append(
                    "Focus coding problems on numeric counting/summation using loops (for/while with range()) — solution MUST actually use a loop, never a formula shortcut."
                )
            if caps["allow_strings"]:
                coding_hints.append("Focus coding problems on string parsing and character traversal using input().")
            if caps["allow_functions"]:
                coding_hints.append("Focus coding problems on modular def functions called from top-level input()/print().")
            if caps["allow_lists"]:
                coding_hints.append("Focus coding problems on space-separated list processing and filtering from stdin.")
            if caps["allow_tuples"] or caps["allow_sets"]:
                coding_hints.append(
                    "Focus coding problems on tuples or sets constructed from plain space-separated stdin lines (NO Python brackets in stdin, sorted deterministic stdout)."
                )
            if caps["allow_dicts"]:
                coding_hints.append(
                    "Focus coding problems on dictionaries/frequency maps built from line-by-line 'key value' stdin (never raw dict literals)."
                )
            combined_ref = "\n\n".join(
                part.strip()
                for part in (exam.syllabus_text or "", getattr(exam, "reference_study_material", "") or "")
                if part and part.strip()
            )
            validation_retries_on_provider = 0
            consecutive_zero_saves = 0
            last_retry_feedback = ""

            output_hints = ["Focus output_based snippets strictly on variable tracing and basic expressions from the selected topics."]
            if caps["allow_if"]:
                output_hints.append("Focus output_based snippets on conditional branching (if / elif / else) with numeric variables.")
            if caps["allow_for"] or caps["allow_while"]:
                output_hints.append("Focus output_based snippets on loop counters and range() iterations using allowed loop constructs.")
            if caps["allow_lists"]:
                output_hints.append("Focus output_based snippets on list indexing, slicing, and mutation.")
            if caps["allow_tuples"] or caps["allow_dicts"]:
                output_hints.append("Focus output_based snippets on tuple or dictionary operations.")
            if caps["allow_functions"]:
                output_hints.append("Focus output_based snippets on function scope, default args, and return values.")
            if caps["allow_strings"]:
                output_hints.append("Focus output_based snippets on string formatting and indexing.")

            mcq_hints = [
                f"Mix conceptual MCQs with simple debugging/code-analysis MCQs restricted strictly to: {', '.join(allowed_topics) or 'Python'}.",
            ]
            if caps["allow_for"] or caps["allow_if"] or caps["allow_lists"] or caps["allow_functions"]:
                mcq_hints.append("Focus MCQs on predicting behavior or spotting bugs using only selected topics.")

            focus_hints_by_type = {
                "coding": tuple(coding_hints),
                "output_based": tuple(output_hints),
                "mcq": tuple(mcq_hints),
            }

            while sum(rem_needed.values()) > 0 and round_num < max_rounds and provider_idx < len(provider_chain):
                if prompt_tok_total + comp_tok_total >= token_budget:
                    last_error_msg = f"Stopped generation: configured token budget ({token_budget}) reached."
                    db.add(
                        ExamGenerationLog(
                            job_id=job.id,
                            exam_id=exam.id,
                            stage="question_bank",
                            status="budget_stopped",
                            batch_status="BATCH_FAILED",
                            message=last_error_msg,
                        )
                    )
                    break

                round_num += 1
                boost = validation_retries_on_provider > 0 or consecutive_zero_saves > 0
                batch_counts, req_counts, target_qt_label = _pick_round_counts(
                    rem_needed,
                    boost_buffer=boost,
                    batch_cap=max_batch_cap,
                )
                batch_sz = sum(batch_counts.values())
                req_sz = sum(req_counts.values())
                if batch_sz <= 0 or req_sz <= 0:
                    break

                # Compute difficulty targets prioritized from remaining bank difficulty gaps
                if sum(rem_diff.values()) > 0:
                    diff_slice = _slice_chunk_counts(rem_diff, max_total=req_sz)
                    e_cnt = diff_slice["easy"]
                    m_cnt = diff_slice["medium"]
                    h_cnt = diff_slice["hard"]
                    diff_deficit = req_sz - (e_cnt + m_cnt + h_cnt)
                    if diff_deficit > 0:
                        m_cnt += diff_deficit
                else:
                    diff_alloc = _allocate_counts_largest_remainder(req_sz, diff_ratios)
                    e_cnt, m_cnt, h_cnt = diff_alloc["easy"], diff_alloc["medium"], diff_alloc["hard"]

                prov_cfg = provider_chain[provider_idx]
                prov_name = prov_cfg["provider"]
                prov_model = _resolve_model_for_provider(prov_name, prov_cfg.get("model") or "")

                # Supply relevant existing stems/snippets so the LLM never repeats earlier questions
                if target_qt_label in ("mcq", "output_based", "coding"):
                    prompt_avoid_stems = avoid_stems_by_type[target_qt_label][-25:]
                else:
                    prompt_avoid_stems = [
                        st
                        for qt in ("mcq", "output_based", "coding")
                        for st in avoid_stems_by_type[qt][-8:]
                    ]

                instr_parts = [
                    (exam.instructions or "Generate strictly syllabus-aligned Python questions.").strip()
                ]
                if target_qt_label in focus_hints_by_type:
                    pool_hints = focus_hints_by_type[target_qt_label]
                    instr_parts.append(pool_hints[(round_num - 1) % len(pool_hints)])
                if last_retry_feedback:
                    instr_parts.append(f"TARGETED RECOVERY INSTRUCTION: {last_retry_feedback}")

                sub_req = AIGenerateRequest(
                    course_name=exam.course_name,
                    coding_language=getattr(exam, "coding_language", "python") or "python",
                    completed_topics=allowed_topics or [exam.course_name],
                    syllabus_text=combined_ref[:2500] if combined_ref else None,
                    difficulty=exam.difficulty if exam.difficulty in ("easy", "medium", "hard", "mixed") else "mixed",
                    mcq_count=req_counts["mcq"],
                    multiple_select_count=0,
                    output_count=req_counts["output_based"],
                    debugging_count=0,
                    coding_count=req_counts["coding"],
                    conceptual_count=0,
                    easy_count=e_cnt,
                    medium_count=m_cnt,
                    hard_count=h_cnt,
                    total_marks=max(1.0, float(req_sz * 2)),
                    additional_instructions="\n".join(instr_parts),
                )

                try:
                    # Release any open DB transaction before blocking on external AI HTTP I/O
                    db.commit()
                    t0 = time.monotonic()
                    res = generate_questions_from_syllabus(
                        sub_req,
                        provider_override=prov_name,
                        api_key_override=prov_cfg["api_key"],
                        model_override=prov_model,
                        base_url_override=prov_cfg.get("base_url") or "",
                        avoid_stems=prompt_avoid_stems,
                        seed_hint=f"{exam.id[:6]}-v{bank_version}-r{round_num}-{target_qt_label}",
                        strict=False,
                        allowed_topics=allowed_topics,
                        allowed_types={"mcq", "output_based", "coding"},
                    )
                    dur_ms = int((time.monotonic() - t0) * 1000)
                    usage = res.get("usage") or {}
                    p_tok = int(usage.get("prompt_tokens", 0))
                    c_tok = int(usage.get("completion_tokens", 0))
                    t_tok = p_tok + c_tok
                    cost = _estimate_cost_usd(prov_name, prov_model, p_tok, c_tok)
                    prompt_tok_total += p_tok
                    comp_tok_total += c_tok
                    cost_total += cost
                    last_provider_used = f"{prov_name}:{prov_model}"[:150]
                    record_provider_health(db, prov_name, ok=True, api_key=prov_cfg["api_key"])

                    metrics = res.get("metrics") or {}
                    gen_cnt = int(metrics.get("generated_count", len(res["questions"])))
                    parsed_cnt = int(metrics.get("parsed_count", len(res["questions"])))
                    val_cnt = int(metrics.get("validated_count", len(res["questions"])))
                    rej_cnt = int(metrics.get("rejected_count", 0))
                    dup_in_chunk = 0
                    skipped_excess = 0
                    saved_in_chunk = 0

                    for item in res["questions"]:
                        qt = item["question_type"]
                        if qt not in rem_needed or rem_needed[qt] <= 0:
                            skipped_excess += 1
                            continue
                        sfp = compute_structural_signature(
                            qt,
                            item["question_text"],
                            item.get("code_snippet"),
                            item.get("reference_solution"),
                            item.get("correct_answer"),
                            [*(item.get("public_test_cases") or []), *(item.get("hidden_test_cases") or [])],
                        )
                        is_dup, _dup_layer = classify_duplicate(
                            item["question_text"],
                            item.get("code_snippet"),
                            seen_fps,
                            seen_tokens,
                            structural_signature=sfp,
                            existing_structural=seen_structural,
                            code_token_sets=code_token_sets,
                            reference_solution=item.get("reference_solution"),
                        )
                        if is_dup:
                            dup_in_chunk += 1
                            continue
                        fp = compute_question_fingerprint(item["question_text"], item.get("code_snippet"))
                        q_diff = (item.get("difficulty") or "medium").strip()[:20]
                        raw_course = (item.get("course_name") or exam.course_name or "Python Programming").strip()
                        raw_topic = (item.get("topic") or (allowed_topics[0] if allowed_topics else exam.course_name) or "Python Fundamentals").strip()
                        qb_row = QuestionBank(
                            exam_id=exam.id,
                            exam_generation_job_id=job.id,
                            question_bank_version=bank_version,
                            question_fingerprint=fp[:128] if fp else None,
                            structural_fingerprint=sfp[:128] if sfp else None,
                            generated_by_provider=f"{prov_name}:{prov_model}"[:150],
                            course_name=raw_course[:150],
                            topic=raw_topic[:150],
                            difficulty=q_diff,
                            question_type=qt[:30],
                            question_text=item["question_text"],
                            code_snippet=item.get("code_snippet"),
                            marks=float(item.get("marks") or 2.0),
                            options=list(item.get("options") or []),
                            correct_answer=item.get("correct_answer"),
                            acceptable_answers=list(item.get("acceptable_answers") or []),
                            explanation=item.get("explanation"),
                            starter_code=item.get("starter_code"),
                            reference_solution=item.get("reference_solution"),
                            constraints=item.get("constraints"),
                            input_description=item.get("input_description"),
                            output_description=item.get("output_description"),
                            syllabus_topic_verified=True,
                            validation_status="valid",
                            validation_summary=dict(item.get("validation_summary") or {}),
                            public_test_cases=list(item.get("public_test_cases") or []),
                            hidden_test_cases=list(item.get("hidden_test_cases") or []),
                            is_ai_generated=True,
                            is_approved=True,
                        )
                        db.add(qb_row)
                        db.flush()
                        valid_by_type[qt].append(qb_row)
                        rem_needed[qt] -= 1
                        if q_diff in rem_diff and rem_diff[q_diff] > 0:
                            rem_diff[q_diff] -= 1
                        seen_fps.add(fp)
                        if sfp:
                            seen_structural.add(sfp)
                        seen_tokens.append(_meaningful_tokens(qb_row.question_text, qb_row.code_snippet))
                        code_token_sets.append(
                            _meaningful_tokens("", qb_row.code_snippet or qb_row.reference_solution)
                            if (qb_row.code_snippet or qb_row.reference_solution)
                            else set()
                        )
                        stem_preview = qb_row.question_text
                        if qb_row.code_snippet:
                            stem_preview = f"{qb_row.question_text[:60]} | code: {qb_row.code_snippet.strip()[:65]}"
                        avoid_stems_by_type[qt].append(stem_preview)
                        saved_in_chunk += 1
                        generated_new_cnt += 1

                    duplicate_q_cnt += dup_in_chunk
                    rejected_q_cnt += rej_cnt + skipped_excess
                    if saved_in_chunk > 0:
                        batch_status_code = "BATCH_COMPLETED" if sum(rem_needed.values()) == 0 else "QUESTIONS_SAVED"
                        log_status = "success" if (dup_in_chunk == 0 and rej_cnt == 0) else "partial"
                        msg = (
                            f"[{batch_status_code}] Requested {req_sz}, parsed {parsed_cnt}, validated {val_cnt}, "
                            f"duplicates {dup_in_chunk}, rejected {rej_cnt}, saved {saved_in_chunk} in round {round_num}."
                        )
                    else:
                        batch_status_code = "BATCH_FAILED"
                        log_status = "warning"
                        msg = (
                            f"[API_SUCCESS / PARSE_SUCCESS -> 0 SAVED] Requested {req_sz}, generated {gen_cnt}, "
                            f"validated {val_cnt}, duplicates {dup_in_chunk}, rejected {rej_cnt + skipped_excess}."
                        )

                    db.add(
                        AIGenerationLog(
                            exam_id=exam.id,
                            provider=prov_name[:50],
                            model=prov_model[:150],
                            used_fallback=(provider_idx > 0),
                            status=log_status,
                            question_count=saved_in_chunk,
                            duration_ms=dur_ms,
                            prompt_tokens=p_tok,
                            completion_tokens=c_tok,
                            total_tokens=t_tok,
                            estimated_cost_usd=cost,
                        )
                    )
                    db.add(
                        ExamGenerationLog(
                            job_id=job.id,
                            exam_id=exam.id,
                            provider=prov_name[:50],
                            model=prov_model[:150],
                            stage="question_bank",
                            status=log_status,
                            batch_status=batch_status_code,
                            question_type_target=target_qt_label,
                            requested_count=req_sz,
                            generated_count=gen_cnt,
                            parsed_count=parsed_cnt,
                            validated_count=val_cnt,
                            duplicate_count=dup_in_chunk,
                            rejected_count=rej_cnt + skipped_excess,
                            saved_count=saved_in_chunk,
                            questions_count=saved_in_chunk,
                            prompt_tokens=p_tok,
                            completion_tokens=c_tok,
                            total_tokens=t_tok,
                            estimated_cost_usd=cost,
                            message=msg[:500],
                        )
                    )
                    if saved_in_chunk < batch_sz:
                        failed_q_cnt += batch_sz - saved_in_chunk
                    if saved_in_chunk > 0:
                        validation_retries_on_provider = 0
                        consecutive_zero_saves = 0
                        last_retry_feedback = ""
                    else:
                        consecutive_zero_saves += 1
                        max_batch_cap = max(2, min(4, batch_sz))
                        last_retry_feedback = (
                            f"Previous round saved 0/{req_sz} ({dup_in_chunk} duplicates, {rej_cnt + skipped_excess} wrong type/invalid). "
                            f"Generate ONLY question_type='{target_qt_label if target_qt_label != 'mixed' else 'missing types'}' "
                            "with completely new Python scenarios and code snippets."
                        )
                        if consecutive_zero_saves >= 2:
                            if provider_idx + 1 < len(provider_chain):
                                provider_idx += 1
                                validation_retries_on_provider = 0
                                consecutive_zero_saves = 0
                                last_retry_feedback = ""
                            elif consecutive_zero_saves >= 4:
                                last_error_msg = (
                                    f"{prov_name}: Repeatedly produced duplicate or unusable questions ({msg})."
                                )
                                break

                except BatchParseError as exc:
                    err_msg = str(exc)
                    last_error_msg = f"{prov_name}: Parse failure ({err_msg})"
                    err_usage = getattr(exc, "usage", None) or {}
                    p_tok = int(err_usage.get("prompt_tokens", 0) or 0)
                    c_tok = int(err_usage.get("completion_tokens", 0) or 0)
                    t_tok = p_tok + c_tok
                    cost = _estimate_cost_usd(prov_name, prov_model, p_tok, c_tok) if t_tok > 0 else 0.0
                    prompt_tok_total += p_tok
                    comp_tok_total += c_tok
                    cost_total += cost
                    last_provider_used = f"{prov_name}:{prov_model}"[:150]
                    validation_retries_on_provider += 1
                    will_retry_same_provider = validation_retries_on_provider < 3
                    max_batch_cap = max(1, max_batch_cap // 2)
                    if not will_retry_same_provider:
                        failed_q_cnt += batch_sz
                    db.add(
                        ExamGenerationLog(
                            job_id=job.id,
                            exam_id=exam.id,
                            provider=prov_name,
                            model=prov_model,
                            stage="question_bank",
                            status="failed" if not will_retry_same_provider else "warning",
                            batch_status="BATCH_FAILED",
                            question_type_target=target_qt_label,
                            requested_count=req_sz,
                            generated_count=0,
                            parsed_count=0,
                            validated_count=0,
                            rejected_count=req_sz,
                            saved_count=0,
                            questions_count=0,
                            prompt_tokens=p_tok,
                            completion_tokens=c_tok,
                            total_tokens=t_tok,
                            estimated_cost_usd=cost,
                            message=f"[API_SUCCESS -> PARSE_FAILED] {err_msg}"[:500],
                        )
                    )
                    if will_retry_same_provider:
                        last_retry_feedback = (
                            f"Previous response was malformed JSON ({err_msg[:180]}). "
                            "Output strictly valid JSON object {'questions': [...]} with no markdown fences."
                        )
                    else:
                        provider_idx += 1
                        validation_retries_on_provider = 0
                        consecutive_zero_saves = 0
                        max_batch_cap = 8
                        last_retry_feedback = ""

                except ValueError as exc:
                    err_msg = str(exc)
                    val_metrics = getattr(exc, "metrics", None) or {}
                    g_cnt = int(val_metrics.get("generated_count", 0))
                    p_cnt = int(val_metrics.get("parsed_count", 0))
                    r_cnt = int(val_metrics.get("rejected_count", g_cnt or req_sz))
                    rejected_q_cnt += r_cnt
                    last_error_msg = f"{prov_name}: {err_msg}"
                    validation_retries_on_provider += 1
                    will_retry_same_provider = validation_retries_on_provider < 3
                    max_batch_cap = max(2, max_batch_cap // 2)
                    if not will_retry_same_provider:
                        failed_q_cnt += batch_sz
                    db.add(
                        ExamGenerationLog(
                            job_id=job.id,
                            exam_id=exam.id,
                            provider=prov_name,
                            model=prov_model,
                            stage="question_bank",
                            status="retry" if will_retry_same_provider else "failed",
                            batch_status="BATCH_FAILED",
                            question_type_target=target_qt_label,
                            requested_count=req_sz,
                            generated_count=g_cnt,
                            parsed_count=p_cnt,
                            validated_count=0,
                            rejected_count=r_cnt,
                            saved_count=0,
                            questions_count=0,
                            message=err_msg[:500],
                        )
                    )
                    if will_retry_same_provider:
                        last_retry_feedback = (
                            f"Previous output failed validation ({err_msg[:260]}). "
                            "For coding questions, write a complete top-level Python script reading input() "
                            "and printing exact expected_output via print()."
                        )
                    else:
                        provider_idx += 1
                        validation_retries_on_provider = 0
                        consecutive_zero_saves = 0
                        max_batch_cap = 8
                        last_retry_feedback = ""

                except (AIProviderError, Exception) as exc:  # noqa: BLE001
                    err_msg = getattr(exc, "user_message", None) or str(exc)
                    last_error_msg = f"{prov_name}: {err_msg}"
                    failed_q_cnt += batch_sz
                    record_provider_health(db, prov_name, ok=False, error_message=err_msg, api_key=prov_cfg["api_key"])
                    db.add(
                        ExamGenerationLog(
                            job_id=job.id,
                            exam_id=exam.id,
                            provider=prov_name,
                            model=prov_model,
                            stage="question_bank",
                            status="failed",
                            batch_status="BATCH_FAILED",
                            question_type_target=target_qt_label,
                            requested_count=req_sz,
                            rejected_count=req_sz,
                            questions_count=0,
                            message=err_msg[:500],
                        )
                    )
                    # Switch immediately to next provider on provider/API failure
                    provider_idx += 1
                    validation_retries_on_provider = 0
                    consecutive_zero_saves = 0
                    max_batch_cap = 8
                    last_retry_feedback = ""

                job.questions_generated = generated_new_cnt
                job.questions_validated = sum(len(valid_by_type[qt]) for qt in targets)
                job.duplicate_questions = duplicate_q_cnt
                job.rejected_questions = rejected_q_cnt
                job.failed_questions = failed_q_cnt
                job.prompt_tokens = prompt_tok_total
                job.completion_tokens = comp_tok_total
                job.total_tokens = prompt_tok_total + comp_tok_total
                job.estimated_cost_usd = round(cost_total, 6)
                job.provider_used = last_provider_used
                db.commit()

        # Run strict Question Bank readiness audit before deciding whether to assemble student papers
        readiness = compute_question_bank_readiness(
            db,
            exam,
            num_students=len(eligible_students),
            reserve_ratio=eff_ratio,
        )
        req_per_student = {
            "mcq": int(exam.mcq_count or 0),
            "output_based": int(exam.output_count or 0),
            "coding": int(exam.coding_count or 0),
        }
        can_assemble = readiness["ready_for_papers"] and (
            mode in ("full", "assemble") or (mode == "missing" and assemble_if_ready)
        )

        failed_students: List[Dict[str, str]] = []
        papers_ready_cnt = 0

        if not readiness["ready_for_papers"]:
            shortfalls = {
                qt: f"{len(valid_by_type[qt])}/{req_per_student[qt]}"
                for qt in req_per_student
                if len(valid_by_type[qt]) < req_per_student[qt]
            }
            for stu in eligible_students:
                existing_ready = (
                    db.query(StudentExamPaper)
                    .filter(
                        StudentExamPaper.exam_id == exam.id,
                        StudentExamPaper.student_id == stu.id,
                        StudentExamPaper.is_active.is_(True),
                        StudentExamPaper.status == "ready",
                    )
                    .first()
                )
                if existing_ready:
                    papers_ready_cnt += 1
                else:
                    failed_students.append({
                        "student_id": stu.id,
                        "student_name": stu.full_name,
                        "student_code": stu.student_code,
                        "reason": f"Insufficient valid questions in shared bank ({shortfalls}). {last_error_msg or ''}".strip(),
                    })
            job.papers_generated = papers_ready_cnt
            job.papers_failed = len(failed_students)
            job.failed_student_ids = failed_students
            job.status = "partial_failed" if papers_ready_cnt > 0 or job.questions_validated > 0 else "failed"
            job.error_message = last_error_msg or f"Question bank incomplete: missing {', '.join(readiness['missing_summary']) or shortfalls}"
            job.completed_at = datetime.now(timezone.utc)
            exam.papers_ready = False
            db.commit()
            return job

        if not can_assemble:
            # Bank-only mode completed cleanly without assembling papers yet
            job.status = "completed" if readiness["bank_complete"] else "partial_failed"
            job.error_message = (
                None if readiness["bank_complete"] else f"Question bank incomplete: {', '.join(readiness['missing_summary'])}"
            )
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            return job

        # Assemble varied StudentExamPapers cleanly (preserving existing ready papers on resume!)
        usage_counts: Dict[str, int] = defaultdict(int)
        seen_sigs: Set[Tuple[str, ...]] = set()
        for existing_p in (
            db.query(StudentExamPaper)
            .filter(StudentExamPaper.exam_id == exam.id, StudentExamPaper.is_active.is_(True), StudentExamPaper.status == "ready")
            .all()
        ):
            pqs = db.query(StudentExamPaperQuestion).filter(StudentExamPaperQuestion.paper_id == existing_p.id).all()
            for pq in pqs:
                usage_counts[pq.question_id] += 1
            if pqs:
                seen_sigs.add(tuple(sorted(pq.question_id for pq in pqs)))

        for stu in eligible_students:
            existing_ready = (
                db.query(StudentExamPaper)
                .filter(
                    StudentExamPaper.exam_id == exam.id,
                    StudentExamPaper.student_id == stu.id,
                    StudentExamPaper.is_active.is_(True),
                    StudentExamPaper.status == "ready",
                )
                .first()
            )
            if existing_ready and resume:
                # Ensure ExamQuestionAllocation matches too
                alloc_cnt = (
                    db.query(ExamQuestionAllocation)
                    .filter(ExamQuestionAllocation.exam_id == exam.id, ExamQuestionAllocation.student_id == stu.id)
                    .count()
                )
                if alloc_cnt == existing_ready.question_count and existing_ready.question_count == allowed_total_q:
                    papers_ready_cnt += 1
                    continue

            # Do not modify a paper if the student already started an attempt
            started_attempt = (
                db.query(ExamAttempt)
                .filter(ExamAttempt.exam_id == exam.id, ExamAttempt.student_id == stu.id)
                .first()
            )
            if started_attempt and existing_ready:
                papers_ready_cnt += 1
                continue

            try:
                max_ver = (
                    db.query(StudentExamPaper)
                    .filter(StudentExamPaper.exam_id == exam.id, StudentExamPaper.student_id == stu.id)
                    .count()
                )
                selected = _select_varied_questions_for_student(
                    exam=exam,
                    student_id=stu.id,
                    pool_by_type=valid_by_type,
                    usage_counts=usage_counts,
                    seen_signatures=seen_sigs,
                )
                _persist_student_paper_from_selection(
                    db,
                    exam=exam,
                    student=stu,
                    questions=selected,
                    paper_version=max_ver + 1,
                    provider_used=last_provider_used or "shared_bank",
                )
                for q in selected:
                    usage_counts[q.id] += 1
                seen_sigs.add(tuple(sorted(q.id for q in selected)))
                papers_ready_cnt += 1
            except Exception as exc:  # noqa: BLE001
                failed_students.append({
                    "student_id": stu.id,
                    "student_name": stu.full_name,
                    "student_code": stu.student_code,
                    "reason": str(exc)[:300],
                })

        job.papers_generated = papers_ready_cnt
        job.papers_failed = len(failed_students)
        job.failed_student_ids = failed_students
        job.questions_validated = sum(len(valid_by_type[qt]) for qt in targets)
        job.completed_at = datetime.now(timezone.utc)
        if len(failed_students) == 0 and papers_ready_cnt == len(eligible_students):
            job.status = "completed"
            job.error_message = None
            exam.papers_ready = True
            exam.syllabus_snapshot = list(exam.syllabus_topics or [])
            exam.papers_outdated = False
        else:
            job.status = "partial_failed"
            exam.papers_ready = False

        db.add(
            ExamGenerationLog(
                job_id=job.id,
                exam_id=exam.id,
                provider=(last_provider_used or "shared_bank").split(":")[0],
                stage="paper_assembly",
                status="success" if job.status == "completed" else "partial_failed",
                questions_count=papers_ready_cnt,
                message=f"Generated {papers_ready_cnt}/{len(eligible_students)} varied student papers.",
            )
        )
        if admin_id or admin_email:
            db.add(
                SecurityAuditLog(
                    actor_role="admin",
                    actor_id=admin_id,
                    actor_identifier=admin_email,
                    event_type="papers_pre_generated",
                    exam_id=exam.id,
                    target_type="exam_generation_job",
                    target_id=job.id,
                    details={
                        "status": job.status,
                        "papers_generated": papers_ready_cnt,
                        "papers_failed": len(failed_students),
                        "total_tokens": job.total_tokens,
                    },
                )
            )
        db.commit()
        db.refresh(job)
        return job


def regenerate_single_student_paper(
    db: Session,
    *,
    exam: Exam,
    student: Student,
    reason: str = "Admin manual regeneration",
    admin: Optional[Admin] = None,
) -> StudentExamPaper:
    """Regenerate an individual student's paper before any attempt starts, invalidating the prior paper version."""
    attempt = (
        db.query(ExamAttempt)
        .filter(ExamAttempt.exam_id == exam.id, ExamAttempt.student_id == student.id)
        .first()
    )
    if attempt:
        raise ValueError("Cannot regenerate student paper after the student has already started an examination attempt.")

    bank_version = int(getattr(exam, "question_bank_version", 1) or 1)
    rows_raw = (
        db.query(QuestionBank)
        .filter(
            QuestionBank.exam_id == exam.id,
            QuestionBank.question_bank_version == bank_version,
            QuestionBank.is_approved.is_(True),
            QuestionBank.validation_status == "valid",
        )
        .all()
    )
    pool_by_type: Dict[str, List[QuestionBank]] = defaultdict(list)
    for r in rows_raw:
        ok_curr, _err_curr, sum_curr = revalidate_exam_question_row(exam, r)
        if ok_curr:
            pool_by_type[r.question_type].append(r)
        else:
            r.validation_status = "rejected"
            r.syllabus_topic_verified = False
            r.validation_summary = sum_curr

    usage_counts: Dict[str, int] = defaultdict(int)
    seen_sigs: Set[Tuple[str, ...]] = set()
    for p in (
        db.query(StudentExamPaper)
        .filter(StudentExamPaper.exam_id == exam.id, StudentExamPaper.is_active.is_(True))
        .all()
    ):
        pqs = db.query(StudentExamPaperQuestion).filter(StudentExamPaperQuestion.paper_id == p.id).all()
        for pq in pqs:
            usage_counts[pq.question_id] += 1
        if pqs:
            seen_sigs.add(tuple(sorted(pq.question_id for pq in pqs)))

    prev_count = (
        db.query(StudentExamPaper)
        .filter(StudentExamPaper.exam_id == exam.id, StudentExamPaper.student_id == student.id)
        .count()
    )
    selected = _select_varied_questions_for_student(
        exam=exam,
        student_id=f"{student.id}-v{prev_count + 1}",
        pool_by_type=pool_by_type,
        usage_counts=usage_counts,
        seen_signatures=seen_sigs,
    )
    paper = _persist_student_paper_from_selection(
        db,
        exam=exam,
        student=student,
        questions=selected,
        paper_version=prev_count + 1,
        provider_used="shared_bank_regeneration",
    )
    db.add(
        ExamGenerationLog(
            exam_id=exam.id,
            provider="shared_bank",
            stage="regenerate_paper",
            status="success",
            questions_count=len(selected),
            message=f"Regenerated paper v{paper.paper_version} for {student.student_code}: {reason}",
        )
    )
    if admin:
        db.add(
            SecurityAuditLog(
                actor_role="admin",
                actor_id=admin.id,
                actor_identifier=admin.email,
                event_type="student_paper_regenerated",
                exam_id=exam.id,
                target_type="student_exam_paper",
                target_id=paper.id,
                details={"student_id": student.id, "paper_version": paper.paper_version, "reason": reason},
            )
        )
    db.commit()
    db.refresh(paper)
    return paper
