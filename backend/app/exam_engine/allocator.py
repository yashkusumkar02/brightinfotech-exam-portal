"""Deterministic, unique per-student examination paper allocation engine."""

from collections import defaultdict
import hashlib
import random
from typing import Any, Dict, List, Tuple

from sqlalchemy.orm import Session

from app.models.models import Exam, ExamAssignment, ExamQuestionAllocation, QuestionBank


def _deterministic_rng(exam_id: str, student_id: str) -> random.Random:
    seed_hex = hashlib.sha256(f"{exam_id}:{student_id}".encode("utf-8")).hexdigest()
    return random.Random(int(seed_hex, 16))


def _filter_candidate_pool(
    db: Session,
    exam: Exam,
    qtype: str,
) -> List[QuestionBank]:
    query = db.query(QuestionBank).filter(
        QuestionBank.is_approved.is_(True),
        QuestionBank.question_type == qtype,
        QuestionBank.course_name == exam.course_name,
    )
    if exam.difficulty != "mixed":
        query = query.filter(QuestionBank.difficulty == exam.difficulty)
    candidates = query.all()
    if exam.syllabus_topics:
        allowed = {t.strip().lower() for t in exam.syllabus_topics if t.strip()}
        topic_filtered = [q for q in candidates if q.topic.strip().lower() in allowed]
        if topic_filtered:
            candidates = topic_filtered
    return candidates


def allocate_exam_papers(db: Session, exam: Exam, force_reallocate: bool = False) -> Dict[str, Any]:
    """Allocate unique, balanced, deterministic question papers for every assigned student.

    Returns an allocation report including warnings if the Question Bank has insufficient
    unique questions to avoid overlap across students.
    """
    assignments = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).order_by(ExamAssignment.student_id).all()
    if not assignments:
        raise ValueError("No students are assigned to this examination yet.")

    if exam.status in ("live", "completed") and not force_reallocate:
        raise ValueError("Cannot re-allocate papers once an examination is live or completed.")

    type_requirements: List[Tuple[str, int]] = [
        ("mcq", exam.mcq_count),
        ("output_based", exam.output_count),
        ("debugging", exam.debugging_count),
        ("coding", exam.coding_count),
    ]
    total_required = sum(cnt for _, cnt in type_requirements)
    if total_required == 0:
        raise ValueError("Exam must request at least 1 question across MCQ, Output, Debugging, or Coding.")

    pools: Dict[str, List[QuestionBank]] = {}
    shortfalls: List[Dict[str, Any]] = []
    for qtype, needed in type_requirements:
        if needed <= 0:
            pools[qtype] = []
            continue
        pool = _filter_candidate_pool(db, exam, qtype)
        pools[qtype] = pool
        if len(pool) < needed:
            shortfalls.append({
                "question_type": qtype,
                "required": needed,
                "available": len(pool),
                "shortfall": needed - len(pool),
            })

    if shortfalls:
        return {
            "success": False,
            "error": "Insufficient approved questions in Question Bank for the requested syllabus/difficulty.",
            "shortfalls": shortfalls,
            "allocated_students": 0,
        }

    # Check if existing allocations already exist when not forcing
    existing_count = db.query(ExamQuestionAllocation).filter(ExamQuestionAllocation.exam_id == exam.id).count()
    if existing_count > 0 and force_reallocate:
        db.query(ExamQuestionAllocation).filter(ExamQuestionAllocation.exam_id == exam.id).delete()
        db.flush()

    # Track usage frequency across students to maximize paper uniqueness
    global_usage: Dict[str, int] = defaultdict(int)
    seen_paper_signatures: set[Tuple[str, ...]] = set()
    uniqueness_warnings: List[str] = []

    for qtype, needed in type_requirements:
        if needed > 0 and len(pools[qtype]) < needed * min(len(assignments), 2) and len(assignments) > 1:
            if len(pools[qtype]) == needed:
                uniqueness_warnings.append(
                    f"Only {len(pools[qtype])} '{qtype}' questions available for {needed} required; "
                    "students will receive the same set in different orders unless more questions are added."
                )

    allocated_students = 0
    for assignment in assignments:
        student_id = assignment.student_id
        already = (
            db.query(ExamQuestionAllocation)
            .filter(ExamQuestionAllocation.exam_id == exam.id, ExamQuestionAllocation.student_id == student_id)
            .count()
        )
        if already > 0 and not force_reallocate:
            allocated_students += 1
            continue

        rng = _deterministic_rng(exam.id, student_id)
        chosen_questions: List[QuestionBank] = []

        for qtype, needed in type_requirements:
            if needed <= 0:
                continue
            pool = list(pools[qtype])
            # Sort deterministically with tie-breaker by least-used + topic diversity
            rng.shuffle(pool)
            pool.sort(key=lambda q: global_usage[q.id])

            # Pick balanced across topics
            picked: List[QuestionBank] = []
            topics_used: Dict[str, int] = defaultdict(int)
            remaining = list(pool)
            while len(picked) < needed and remaining:
                remaining.sort(key=lambda q: (global_usage[q.id], topics_used[q.topic.lower()]))
                choice = remaining.pop(0)
                picked.append(choice)
                topics_used[choice.topic.lower()] += 1
                global_usage[choice.id] += 1
            chosen_questions.extend(picked)

        signature = tuple(sorted(q.id for q in chosen_questions))
        if signature in seen_paper_signatures and len(assignments) > 1:
            uniqueness_warnings.append(
                f"Duplicate question combination unavoidable for student {student_id} due to Question Bank size."
            )
        seen_paper_signatures.add(signature)

        if exam.randomize_questions:
            rng.shuffle(chosen_questions)

        # Normalize allocated marks so every student's total marks exactly equals exam.total_marks
        raw_sum = sum(q.marks for q in chosen_questions) or 1.0
        scale = exam.total_marks / raw_sum

        running_marks = 0.0
        for idx, q in enumerate(chosen_questions, start=1):
            if idx < len(chosen_questions):
                q_marks = round(q.marks * scale, 2)
                running_marks += q_marks
            else:
                q_marks = round(exam.total_marks - running_marks, 2)

            option_order = list(range(len(q.options)))
            if exam.randomize_options and len(option_order) > 1:
                rng.shuffle(option_order)

            alloc = ExamQuestionAllocation(
                exam_id=exam.id,
                student_id=student_id,
                question_id=q.id,
                question_order=idx,
                option_order=option_order,
                allocated_marks=q_marks,
            )
            db.add(alloc)
        allocated_students += 1

    db.commit()
    return {
        "success": True,
        "allocated_students": allocated_students,
        "unique_paper_combinations": len(seen_paper_signatures),
        "warnings": list(dict.fromkeys(uniqueness_warnings)),
    }
