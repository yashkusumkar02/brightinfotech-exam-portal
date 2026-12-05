"""Automatic evaluation engine for all 6 question types, analytics, AI insights, PDF and Excel reports."""

from collections import defaultdict
from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Dict, List

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.code_execution.sandbox import execute_python_code
from app.models.models import (
    CodingEvaluation,
    CodingSubmission,
    Exam,
    ExamAttempt,
    ExamQuestionAllocation,
    InstituteSettings,
    QuestionBank,
    ResultReport,
    Student,
    StudentAnswer,
)


def _normalize_output(value: str) -> str:
    lines = [line.rstrip() for line in value.replace("\r\n", "\n").strip().splitlines()]
    return "\n".join(lines)


def classify_execution_error(status_str: str, stderr_str: str) -> str | None:
    if status_str == "timeout":
        return "Time Limit Exceeded"
    low = (stderr_str or "").lower()
    if "syntaxerror" in low or "indentationerror" in low or "taberror" in low:
        return "Syntax Error"
    if stderr_str and stderr_str.strip():
        return "Runtime Error"
    return None


def _is_meaningful_coding_submission(code: str | None) -> bool:
    if not code or not code.strip():
        return False
    non_comments = [ln for ln in code.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    return len(non_comments) > 0


def evaluate_public_sample_cases(question: QuestionBank, source_code: str) -> Dict[str, Any]:
    """Run student code only against public sample test cases without submitting or saving final score."""
    public_cases = list(question.public_test_cases or [])
    results: List[Dict[str, Any]] = []
    passed_count = 0
    total_time_ms = 0
    for idx, tc in enumerate(public_cases, start=1):
        stdin_val = str(tc.get("input", ""))
        expected = _normalize_output(str(tc.get("expected_output", "")))
        exec_res = execute_python_code(
            source_code=source_code,
            stdin_input=stdin_val,
            timeout_sec=question.execution_timeout_sec,
            memory_limit_mb=question.memory_limit_mb,
        )
        total_time_ms += exec_res.execution_time_ms
        actual = _normalize_output(exec_res.stdout)
        passed = exec_res.status == "completed" and exec_res.exit_code == 0 and actual == expected
        if passed:
            passed_count += 1
        err_type = classify_execution_error(exec_res.status, exec_res.stderr)
        results.append({
            "case_number": idx,
            "visibility": "public",
            "passed": passed,
            "status": exec_res.status,
            "error_type": err_type or ("Output Mismatch" if not passed else None),
            "execution_time_ms": exec_res.execution_time_ms,
            "weight": float(tc.get("weight", 1.0)),
            "stdin_input": stdin_val,
            "expected_output": expected,
            "actual_output": actual,
            "error": exec_res.stderr if not passed else "",
        })
    return {
        "public_total_tests": len(public_cases),
        "public_passed_tests": passed_count,
        "execution_time_ms": total_time_ms,
        "public_test_results": results,
    }


def _evaluate_conceptual_answer(text_answer: str, q: QuestionBank, max_marks: float) -> tuple[bool, float]:
    """Evaluate a short conceptual response against AI rubric key terms / model answer."""
    ans_lower = text_answer.strip().lower()
    if not ans_lower:
        return False, 0.0

    keywords = [str(k).strip().lower() for k in (q.acceptable_answers or []) if str(k).strip()]
    if not keywords and q.correct_answer:
        keywords = [w for w in q.correct_answer.lower().split() if len(w) > 3][:5]

    if not keywords:
        return True, max_marks

    matched = sum(1 for kw in keywords if kw in ans_lower)
    ratio = matched / len(keywords)
    if ratio >= 0.7:
        return True, round(max_marks, 2)
    if ratio >= 0.35:
        return False, round(max_marks * ratio, 2)
    return False, 0.0


def evaluate_coding_question(
    db: Session,
    attempt: ExamAttempt,
    question: QuestionBank,
    allocation: ExamQuestionAllocation,
    source_code: str,
    student_id: str,
) -> CodingEvaluation:
    """Execute student code against public + hidden test cases and compute weighted score."""
    all_cases: List[Dict[str, Any]] = []
    for tc in question.public_test_cases or []:
        all_cases.append({**tc, "visibility": "public"})
    for tc in question.hidden_test_cases or []:
        all_cases.append({**tc, "visibility": "hidden"})

    sub = CodingSubmission(
        attempt_id=attempt.id,
        question_id=question.id,
        student_id=student_id,
        source_code=source_code,
        stdin_input="",
        is_final_submission=True,
        status="evaluating",
    )
    db.add(sub)
    db.flush()

    total_weight = sum(float(tc.get("weight", 1.0)) for tc in all_cases) or 1.0
    earned_weight = 0.0
    passed_count = 0
    total_time_ms = 0
    test_results: List[Dict[str, Any]] = []
    last_stdout = ""
    last_stderr = ""
    last_exit = 0

    for idx, tc in enumerate(all_cases, start=1):
        stdin_val = str(tc.get("input", ""))
        expected = _normalize_output(str(tc.get("expected_output", "")))
        weight = float(tc.get("weight", 1.0))

        exec_res = execute_python_code(
            source_code=source_code,
            stdin_input=stdin_val,
            timeout_sec=question.execution_timeout_sec,
            memory_limit_mb=question.memory_limit_mb,
        )
        total_time_ms += exec_res.execution_time_ms
        actual = _normalize_output(exec_res.stdout)
        passed = exec_res.status == "completed" and exec_res.exit_code == 0 and actual == expected
        if passed:
            passed_count += 1
            earned_weight += weight

        last_stdout = exec_res.stdout
        last_stderr = exec_res.stderr
        last_exit = exec_res.exit_code

        err_type = classify_execution_error(exec_res.status, exec_res.stderr)
        is_pub = tc.get("visibility") == "public"
        test_results.append({
            "case_number": idx,
            "visibility": tc.get("visibility", "public"),
            "passed": passed,
            "status": exec_res.status,
            "error_type": err_type or ("Output Mismatch" if not passed else None),
            "execution_time_ms": exec_res.execution_time_ms,
            "weight": weight,
            "error": exec_res.stderr if not passed else "",
            "stdin_input": stdin_val if is_pub else "[hidden]",
            "expected_output": expected if is_pub else "[hidden]",
            "actual_output": actual if is_pub else ("[match]" if passed else "[mismatch]"),
        })

    sub.stdout_output = last_stdout
    sub.stderr_output = last_stderr
    sub.exit_code = last_exit
    sub.execution_time_ms = total_time_ms
    sub.status = "completed"

    max_marks = float(allocation.allocated_marks)
    marks_awarded = round((earned_weight / total_weight) * max_marks, 2) if all_cases else 0.0

    existing_eval = (
        db.query(CodingEvaluation)
        .filter(CodingEvaluation.attempt_id == attempt.id, CodingEvaluation.question_id == question.id)
        .first()
    )
    if existing_eval:
        existing_eval.submission_id = sub.id
        existing_eval.total_tests = len(all_cases)
        existing_eval.passed_tests = passed_count
        existing_eval.failed_tests = len(all_cases) - passed_count
        existing_eval.total_weight = total_weight
        existing_eval.earned_weight = earned_weight
        existing_eval.marks_awarded = marks_awarded
        existing_eval.max_marks = max_marks
        existing_eval.execution_time_ms = total_time_ms
        existing_eval.test_results = test_results
        existing_eval.evaluated_at = datetime.now(timezone.utc)
        evaluation = existing_eval
    else:
        evaluation = CodingEvaluation(
            submission_id=sub.id,
            attempt_id=attempt.id,
            question_id=question.id,
            total_tests=len(all_cases),
            passed_tests=passed_count,
            failed_tests=len(all_cases) - passed_count,
            total_weight=total_weight,
            earned_weight=earned_weight,
            marks_awarded=marks_awarded,
            max_marks=max_marks,
            execution_time_ms=total_time_ms,
            test_results=test_results,
        )
        db.add(evaluation)

    ans = (
        db.query(StudentAnswer)
        .filter(StudentAnswer.attempt_id == attempt.id, StudentAnswer.question_id == question.id)
        .first()
    )
    if not ans:
        ans = StudentAnswer(attempt_id=attempt.id, question_id=question.id)
        db.add(ans)
    ans.submitted_code = source_code
    ans.is_correct = passed_count == len(all_cases) and len(all_cases) > 0
    ans.marks_awarded = marks_awarded
    db.commit()
    db.refresh(evaluation)
    return evaluation


def finalize_attempt_evaluation(
    db: Session,
    attempt: ExamAttempt,
    exam: Exam,
    submission_status: str = "submitted",
) -> ResultReport:
    """Evaluate all 6 question types for an attempt and generate ResultReport."""
    now = datetime.now(timezone.utc)
    if attempt.status in ("submitted", "auto_submitted"):
        existing = db.query(ResultReport).filter(ResultReport.attempt_id == attempt.id).first()
        if existing:
            return existing

    allocations = (
        db.query(ExamQuestionAllocation)
        .filter(ExamQuestionAllocation.exam_id == exam.id, ExamQuestionAllocation.student_id == attempt.student_id)
        .order_by(ExamQuestionAllocation.question_order)
        .all()
    )
    question_ids = [a.question_id for a in allocations]
    questions = {q.id: q for q in db.query(QuestionBank).filter(QuestionBank.id.in_(question_ids)).all()} if question_ids else {}
    answers = {
        a.question_id: a
        for a in db.query(StudentAnswer).filter(StudentAnswer.attempt_id == attempt.id).all()
    }

    mcq_score = 0.0
    coding_score = 0.0
    correct_count = 0
    incorrect_count = 0
    unanswered_count = 0
    negative_marks_deducted = 0.0
    unanswered_marks_lost = 0.0
    coding_error_types: Dict[str, int] = defaultdict(int)
    topic_stats: Dict[str, Dict[str, float]] = defaultdict(lambda: {"obtained": 0.0, "total": 0.0, "missed": 0.0})
    diff_stats: Dict[str, Dict[str, float]] = defaultdict(lambda: {"obtained": 0.0, "total": 0.0, "count": 0.0})
    section_stats: Dict[str, Dict[str, float]] = defaultdict(
        lambda: {"obtained": 0.0, "total": 0.0, "questions": 0.0, "correct": 0.0, "incorrect": 0.0, "unanswered": 0.0}
    )

    for alloc in allocations:
        q = questions.get(alloc.question_id)
        if not q:
            continue
        ans = answers.get(q.id)
        max_m = float(alloc.allocated_marks)
        topic_stats[q.topic]["total"] += max_m
        diff_stats[q.difficulty]["total"] += max_m
        diff_stats[q.difficulty]["count"] += 1
        sec = section_stats[q.question_type]
        sec["total"] += max_m
        sec["questions"] += 1

        if q.question_type in ("mcq", "output_based", "debugging"):
            selected = ans.selected_option if ans else None
            if not selected:
                unanswered_count += 1
                unanswered_marks_lost += max_m
                sec["unanswered"] += 1
                topic_stats[q.topic]["missed"] += 1
                if ans:
                    ans.is_correct = False
                    ans.marks_awarded = 0.0
            elif selected.strip() == (q.correct_answer or "").strip():
                correct_count += 1
                mcq_score += max_m
                sec["correct"] += 1
                sec["obtained"] += max_m
                topic_stats[q.topic]["obtained"] += max_m
                diff_stats[q.difficulty]["obtained"] += max_m
                if ans:
                    ans.is_correct = True
                    ans.marks_awarded = max_m
            else:
                incorrect_count += 1
                sec["incorrect"] += 1
                topic_stats[q.topic]["missed"] += 1
                penalty = float(exam.negative_marks_per_wrong) if exam.negative_marking_enabled else 0.0
                negative_marks_deducted += penalty
                awarded = round(-penalty, 2)
                mcq_score += awarded
                sec["obtained"] += awarded
                topic_stats[q.topic]["obtained"] += awarded
                diff_stats[q.difficulty]["obtained"] += awarded
                if ans:
                    ans.is_correct = False
                    ans.marks_awarded = awarded

        elif q.question_type == "multiple_select":
            picked = {s.strip() for s in (ans.selected_options if ans and ans.selected_options else []) if str(s).strip()}
            expected = {s.strip() for s in (q.acceptable_answers or []) if str(s).strip()}
            if not picked:
                unanswered_count += 1
                unanswered_marks_lost += max_m
                sec["unanswered"] += 1
                topic_stats[q.topic]["missed"] += 1
                if ans:
                    ans.is_correct = False
                    ans.marks_awarded = 0.0
            elif picked == expected and expected:
                correct_count += 1
                mcq_score += max_m
                sec["correct"] += 1
                sec["obtained"] += max_m
                topic_stats[q.topic]["obtained"] += max_m
                diff_stats[q.difficulty]["obtained"] += max_m
                if ans:
                    ans.is_correct = True
                    ans.marks_awarded = max_m
            elif expected and picked.issubset(expected):
                # Partial credit when only a subset of correct options is picked with zero wrong choices
                awarded = round(max_m * (len(picked) / len(expected)), 2)
                correct_count += 1
                mcq_score += awarded
                sec["correct"] += 1
                sec["obtained"] += awarded
                topic_stats[q.topic]["obtained"] += awarded
                diff_stats[q.difficulty]["obtained"] += awarded
                if ans:
                    ans.is_correct = False
                    ans.marks_awarded = awarded
            else:
                incorrect_count += 1
                sec["incorrect"] += 1
                topic_stats[q.topic]["missed"] += 1
                penalty = float(exam.negative_marks_per_wrong) if exam.negative_marking_enabled else 0.0
                negative_marks_deducted += penalty
                awarded = round(-penalty, 2)
                mcq_score += awarded
                sec["obtained"] += awarded
                topic_stats[q.topic]["obtained"] += awarded
                diff_stats[q.difficulty]["obtained"] += awarded
                if ans:
                    ans.is_correct = False
                    ans.marks_awarded = awarded

        elif q.question_type == "conceptual":
            txt = (ans.text_answer or "").strip() if ans else ""
            if not txt:
                unanswered_count += 1
                unanswered_marks_lost += max_m
                sec["unanswered"] += 1
                topic_stats[q.topic]["missed"] += 1
                if ans:
                    ans.is_correct = False
                    ans.marks_awarded = 0.0
            else:
                is_ok, awarded = _evaluate_conceptual_answer(txt, q, max_m)
                mcq_score += awarded
                sec["obtained"] += awarded
                topic_stats[q.topic]["obtained"] += awarded
                diff_stats[q.difficulty]["obtained"] += awarded
                if is_ok or awarded > 0:
                    correct_count += 1
                    sec["correct"] += 1
                else:
                    incorrect_count += 1
                    sec["incorrect"] += 1
                    topic_stats[q.topic]["missed"] += 1
                if ans:
                    ans.is_correct = is_ok
                    ans.marks_awarded = awarded

        else:
            # Coding question: re-evaluate if student edited saved code after last Submit Answer
            eval_rec = (
                db.query(CodingEvaluation)
                .filter(CodingEvaluation.attempt_id == attempt.id, CodingEvaluation.question_id == q.id)
                .first()
            )
            has_code = bool(ans and _is_meaningful_coding_submission(ans.submitted_code))
            if has_code:
                prev_sub = (
                    db.query(CodingSubmission).filter(CodingSubmission.id == eval_rec.submission_id).first()
                    if eval_rec
                    else None
                )
                if not eval_rec or (prev_sub and prev_sub.source_code != ans.submitted_code):
                    eval_rec = evaluate_coding_question(db, attempt, q, alloc, ans.submitted_code or "", attempt.student_id)

            if eval_rec:
                awarded = float(eval_rec.marks_awarded)
                coding_score += awarded
                sec["obtained"] += awarded
                topic_stats[q.topic]["obtained"] += awarded
                diff_stats[q.difficulty]["obtained"] += awarded
                if eval_rec.passed_tests > 0:
                    correct_count += 1
                    sec["correct"] += 1
                else:
                    incorrect_count += 1
                    sec["incorrect"] += 1
                    topic_stats[q.topic]["missed"] += 1
                for tr in (eval_rec.test_results or []):
                    if not tr.get("passed") and tr.get("error_type"):
                        coding_error_types[str(tr["error_type"])] += 1
            else:
                unanswered_count += 1
                unanswered_marks_lost += max_m
                sec["unanswered"] += 1
                topic_stats[q.topic]["missed"] += 1

    total_score = round(max(0.0, mcq_score + coding_score), 2)
    max_score = float(exam.total_marks)
    percentage = round((total_score / max_score) * 100.0, 2) if max_score > 0 else 0.0
    attempted_q = correct_count + incorrect_count
    accuracy_pct = round((correct_count / attempted_q) * 100.0, 2) if attempted_q > 0 else 0.0

    passing_cutoff = float(exam.passing_marks) if exam.passing_marks else round((float(exam.passing_percentage) / 100.0) * max_score, 2)
    passed = total_score >= passing_cutoff
    marks_shortfall = round(max(0.0, passing_cutoff - total_score), 2)

    section_labels = {
        "mcq": "MCQ (Single Choice)",
        "output_based": "Output Prediction",
        "coding": "Python Programming",
        "debugging": "Debugging",
        "multiple_select": "Multiple Select",
        "conceptual": "Conceptual",
    }
    section_breakdown = []
    for qt_key, svals in section_stats.items():
        if svals["questions"] <= 0:
            continue
        sec_pct = round((max(0.0, svals["obtained"]) / svals["total"]) * 100.0, 1) if svals["total"] > 0 else 0.0
        section_breakdown.append({
            "section": qt_key,
            "label": section_labels.get(qt_key, qt_key.replace("_", " ").title()),
            "questions": int(svals["questions"]),
            "correct": int(svals["correct"]),
            "incorrect": int(svals["incorrect"]),
            "unanswered": int(svals["unanswered"]),
            "obtained": round(max(0.0, svals["obtained"]), 2),
            "total": round(svals["total"], 2),
            "percentage": sec_pct,
        })

    topic_breakdown = []
    weak_areas = []
    suggestions = []
    for topic, vals in topic_stats.items():
        obtained_t = round(max(0.0, vals["obtained"]), 2)
        total_t = round(vals["total"], 2)
        pct = round((obtained_t / total_t) * 100.0, 1) if total_t > 0 else 0.0
        topic_breakdown.append({
            "topic": topic,
            "obtained": obtained_t,
            "total": total_t,
            "percentage": pct,
        })
        if pct < 60.0 and total_t > 0:
            priority = "Critical" if pct < 40.0 else "Needs Focus"
            tip = f"Review '{topic}' fundamentals and solve practice problems (scored {obtained_t}/{total_t} • {pct}%)."
            weak_areas.append({
                "topic": topic,
                "obtained": obtained_t,
                "total": total_t,
                "percentage": pct,
                "marks_lost": round(max(0.0, total_t - obtained_t), 2),
                "questions_missed": int(vals["missed"]),
                "priority": priority,
                "action_tip": tip,
            })
            suggestions.append(tip)
    weak_areas.sort(key=lambda w: w["percentage"])
    if not suggestions:
        suggestions.append("Strong performance across all evaluated syllabus topics. Keep practicing advanced problems!")

    failure_reasons: List[str] = []
    if not passed:
        failure_reasons.append(
            f"Score {total_score}/{max_score} ({percentage}%) is {marks_shortfall} marks below the passing cutoff of {passing_cutoff} marks ({round(float(exam.passing_percentage or 0), 1)}%)."
        )
        if getattr(attempt, "termination_reason", None):
            failure_reasons.append(str(attempt.termination_reason))
        if unanswered_count > 0 and unanswered_marks_lost > 0:
            failure_reasons.append(
                f"{unanswered_count} question(s) worth {round(unanswered_marks_lost, 2)} marks were left unanswered."
            )
        if negative_marks_deducted > 0:
            failure_reasons.append(
                f"{round(negative_marks_deducted, 2)} marks were deducted by negative marking on incorrect objective answers."
            )
        low_sections = [s for s in section_breakdown if s["percentage"] < 50.0]
        if low_sections:
            sec_txt = ", ".join(f"{s['label']} ({s['obtained']}/{s['total']} • {s['percentage']}%)" for s in low_sections)
            failure_reasons.append(f"Low section score(s): {sec_txt}.")
        if coding_error_types:
            err_txt = ", ".join(f"{k} ({v})" for k, v in sorted(coding_error_types.items(), key=lambda x: -x[1])[:3])
            failure_reasons.append(f"Coding test failures caused by: {err_txt}.")
        if weak_areas:
            weak_txt = ", ".join(f"{w['topic']} ({w['percentage']}%)" for w in weak_areas[:3])
            failure_reasons.append(f"Weakest syllabus topic(s): {weak_txt}.")

    difficulty_breakdown = []
    for diff_key in ("easy", "medium", "hard"):
        if diff_key in diff_stats:
            vals = diff_stats[diff_key]
            pct = round((max(0.0, vals["obtained"]) / vals["total"]) * 100.0, 1) if vals["total"] > 0 else 0.0
            difficulty_breakdown.append({
                "difficulty": diff_key,
                "questions": int(vals["count"]),
                "obtained": round(max(0.0, vals["obtained"]), 2),
                "total": round(vals["total"], 2),
                "percentage": pct,
            })

    started = attempt.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    time_taken = max(0, int((now - started).total_seconds()))

    # Deterministic performance insights computed locally (ZERO AI calls during student exam execution/submission)
    ai_insights: List[str] = list(suggestions)
    ai_insights.append(
        f"Overall score: {total_score}/{max_score} ({percentage}%), passing cutoff: {passing_cutoff} marks, accuracy on attempted questions: {accuracy_pct}%."
    )

    attempt.status = submission_status
    attempt.submitted_at = now
    attempt.total_score = total_score
    attempt.mcq_score = round(mcq_score, 2)
    attempt.coding_score = round(coding_score, 2)
    attempt.max_score = max_score
    attempt.percentage = percentage
    attempt.passed = passed

    report = ResultReport(
        attempt_id=attempt.id,
        exam_id=exam.id,
        student_id=attempt.student_id,
        total_marks=max_score,
        obtained_marks=total_score,
        passing_marks=passing_cutoff,
        percentage=percentage,
        accuracy_percentage=accuracy_pct,
        passed=passed,
        mcq_score=round(mcq_score, 2),
        coding_score=round(coding_score, 2),
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        unanswered_count=unanswered_count,
        topic_breakdown=topic_breakdown,
        difficulty_breakdown=difficulty_breakdown,
        section_breakdown=section_breakdown,
        weak_areas=weak_areas,
        failure_reasons=failure_reasons,
        improvement_suggestions=suggestions,
        ai_insights=ai_insights,
        time_taken_seconds=time_taken,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def build_detailed_result_payload(
    db: Session,
    report: ResultReport,
    exam: Exam | None,
    student: Student | None,
    attempt: ExamAttempt | None = None,
    *,
    exam_reports: List[ResultReport] | None = None,
    include_question_review: bool = True,
) -> Dict[str, Any]:
    """Assemble enterprise-grade diagnostic scorecard data (marks, fail reasons, weak areas, cohort rank, Q-by-Q review)."""
    att = attempt or db.query(ExamAttempt).filter(ExamAttempt.id == report.attempt_id).first()
    max_score = float(report.total_marks or (exam.total_marks if exam else 0.0) or 0.0)
    obtained = float(report.obtained_marks or 0.0)
    passing_pct = float(exam.passing_percentage) if exam else 40.0
    passing_cutoff = float(getattr(report, "passing_marks", 0.0) or 0.0)
    if passing_cutoff <= 0 and exam:
        passing_cutoff = float(exam.passing_marks) if exam.passing_marks else round((passing_pct / 100.0) * max_score, 2)
    marks_shortfall = round(max(0.0, passing_cutoff - obtained), 2)

    # Normalize topic breakdown & weak/strong areas cleanly (compatible with legacy dicts/lists)
    raw_topics = (
        report.topic_breakdown
        if isinstance(report.topic_breakdown, list)
        else [{"topic": k, **v} for k, v in (report.topic_breakdown or {}).items()]
    )
    topic_rows = []
    for td in raw_topics:
        t_obt = round(float(td.get("obtained", td.get("earned", 0.0)) or 0.0), 2)
        t_tot = round(float(td.get("total", td.get("possible", 0.0)) or 0.0), 2)
        t_pct = round(float(td.get("percentage", 0.0) or 0.0), 1)
        topic_rows.append({"topic": str(td.get("topic") or "General"), "obtained": t_obt, "total": t_tot, "percentage": t_pct})

    weak_areas = list(getattr(report, "weak_areas", None) or [])
    if not weak_areas:
        weak_areas = [
            {
                "topic": tr["topic"],
                "obtained": tr["obtained"],
                "total": tr["total"],
                "percentage": tr["percentage"],
                "marks_lost": round(max(0.0, tr["total"] - tr["obtained"]), 2),
                "questions_missed": 0,
                "priority": "Critical" if tr["percentage"] < 40.0 else "Needs Focus",
                "action_tip": f"Review '{tr['topic']}' concepts and practice additional exercises (scored {tr['percentage']}%).",
            }
            for tr in topic_rows
            if tr["percentage"] < 60.0 and tr["total"] > 0
        ]
        weak_areas.sort(key=lambda w: w["percentage"])

    strong_areas = [tr for tr in topic_rows if tr["percentage"] >= 75.0 and tr["total"] > 0]
    strong_areas.sort(key=lambda s: -s["percentage"])

    failure_reasons = list(getattr(report, "failure_reasons", None) or [])
    if not report.passed and not failure_reasons:
        failure_reasons.append(
            f"Score {obtained}/{max_score} ({report.percentage}%) is {marks_shortfall} marks below the passing cutoff of {passing_cutoff} marks ({round(passing_pct, 1)}%)."
        )
        if att and getattr(att, "termination_reason", None):
            failure_reasons.append(str(att.termination_reason))
        if report.unanswered_count > 0:
            failure_reasons.append(f"{report.unanswered_count} question(s) were left unanswered.")
        if weak_areas:
            failure_reasons.append(
                "Weakest syllabus topic(s): " + ", ".join(f"{w['topic']} ({w['percentage']}%)" for w in weak_areas[:3]) + "."
            )

    section_breakdown = list(getattr(report, "section_breakdown", None) or [])
    if not section_breakdown:
        section_breakdown = [
            {"section": "objective", "label": "Objective (MCQ / Output)", "obtained": round(float(report.mcq_score or 0.0), 2), "total": None, "percentage": None},
            {"section": "coding", "label": "Python Programming", "obtained": round(float(report.coding_score or 0.0), 2), "total": None, "percentage": None},
        ]

    # Cohort benchmark & rank
    cohort = exam_reports if exam_reports is not None else (
        db.query(ResultReport).filter(ResultReport.exam_id == report.exam_id).all()
    )
    total_candidates = len(cohort)
    rank = 1
    percentile = 100.0
    cohort_avg = float(report.percentage or 0.0)
    cohort_high = float(report.percentage or 0.0)
    cohort_pass_rate = 100.0 if report.passed else 0.0
    if total_candidates > 0:
        scores_desc = sorted([float(c.obtained_marks or 0.0) for c in cohort], reverse=True)
        rank = scores_desc.index(obtained) + 1 if obtained in scores_desc else 1
        below_or_equal = sum(1 for c in cohort if float(c.obtained_marks or 0.0) <= obtained)
        percentile = round((below_or_equal / total_candidates) * 100.0, 1)
        cohort_avg = round(sum(float(c.percentage or 0.0) for c in cohort) / total_candidates, 1)
        cohort_high = round(max(float(c.percentage or 0.0) for c in cohort), 1)
        cohort_pass_rate = round((sum(1 for c in cohort if c.passed) / total_candidates) * 100.0, 1)

    question_review: List[Dict[str, Any]] = []
    if include_question_review and exam and student:
        allocs = (
            db.query(ExamQuestionAllocation)
            .filter(ExamQuestionAllocation.exam_id == exam.id, ExamQuestionAllocation.student_id == student.id)
            .order_by(ExamQuestionAllocation.question_order)
            .all()
        )
        q_ids = [a.question_id for a in allocs]
        q_map = {q.id: q for q in db.query(QuestionBank).filter(QuestionBank.id.in_(q_ids)).all()} if q_ids else {}
        ans_map = {a.question_id: a for a in db.query(StudentAnswer).filter(StudentAnswer.attempt_id == report.attempt_id).all()}
        ce_map = {c.question_id: c for c in db.query(CodingEvaluation).filter(CodingEvaluation.attempt_id == report.attempt_id).all()}
        for a in allocs:
            q = q_map.get(a.question_id)
            if not q:
                continue
            ans = ans_map.get(q.id)
            ce = ce_map.get(q.id)
            max_m = float(a.allocated_marks)
            awarded_m = float(ce.marks_awarded if (q.question_type == "coding" and ce) else (ans.marks_awarded if ans else 0.0))
            if q.question_type == "coding":
                has_code = bool(ans and _is_meaningful_coding_submission(ans.submitted_code))
                if not ce and not has_code:
                    q_status = "unanswered"
                elif ce and ce.passed_tests == ce.total_tests and ce.total_tests > 0:
                    q_status = "correct"
                elif ce and ce.passed_tests > 0:
                    q_status = "partial"
                else:
                    q_status = "incorrect"
                err_types = sorted({str(tr.get("error_type")) for tr in (ce.test_results or []) if not tr.get("passed") and tr.get("error_type")}) if ce else []
            else:
                has_resp = bool(
                    ans and (
                        (ans.selected_option and str(ans.selected_option).strip())
                        or (ans.selected_options and len(ans.selected_options) > 0)
                        or (ans.text_answer and str(ans.text_answer).strip())
                    )
                )
                if not has_resp:
                    q_status = "unanswered"
                elif ans and ans.is_correct:
                    q_status = "correct"
                elif awarded_m > 0:
                    q_status = "partial"
                else:
                    q_status = "incorrect"
                err_types = []

            question_review.append({
                "question_order": a.question_order,
                "question_id": q.id,
                "question_type": q.question_type,
                "topic": q.topic,
                "difficulty": q.difficulty,
                "question_text": q.question_text,
                "code_snippet": q.code_snippet,
                "max_marks": max_m,
                "marks_awarded": round(awarded_m, 2),
                "status": q_status,
                "selected_option": ans.selected_option if ans else None,
                "correct_answer": q.correct_answer if q.question_type != "coding" else None,
                "explanation": q.explanation,
                "coding_passed_tests": ce.passed_tests if ce else 0,
                "coding_total_tests": ce.total_tests if ce else 0,
                "coding_error_types": err_types,
            })

    batch_names = [link.batch.name for link in student.batch_links if link.batch is not None] if student else []
    proctoring_summary = {
        "warning_count": int(att.warning_count or 0) if att else 0,
        "warning_threshold": int(exam.warning_threshold or 5) if exam else 5,
        "tab_switch_count": int(getattr(att, "tab_switch_count", 0) or 0) if att else 0,
        "max_tab_switches": int(getattr(exam, "max_tab_switches", 2) or 2) if exam else 2,
        "flagged_for_review": bool(att.flagged_for_review) if att else False,
        "submission_status": att.status if att else "submitted",
        "termination_reason": getattr(att, "termination_reason", None) if att else None,
    }

    return {
        "report_id": report.id,
        "attempt_id": report.attempt_id,
        "exam_id": report.exam_id,
        "exam_title": exam.title if exam else "Unknown",
        "course_name": exam.course_name if exam else "Python Programming",
        "results_released": bool(exam.results_released) if exam else False,
        "student_id": report.student_id,
        "student_name": student.full_name if student else "Unknown",
        "student_code": student.student_code if student else "",
        "student_email": student.email if student else "",
        "batch_name": ", ".join(batch_names) if batch_names else "Unassigned",
        "total_marks": max_score,
        "obtained_marks": obtained,
        "passing_marks": round(passing_cutoff, 2),
        "passing_percentage": round(passing_pct, 1),
        "marks_shortfall": marks_shortfall,
        "percentage": report.percentage,
        "accuracy_percentage": report.accuracy_percentage,
        "passed": report.passed,
        "mcq_score": report.mcq_score,
        "coding_score": report.coding_score,
        "correct_count": report.correct_count,
        "incorrect_count": report.incorrect_count,
        "unanswered_count": report.unanswered_count,
        "topic_breakdown": topic_rows,
        "difficulty_breakdown": report.difficulty_breakdown,
        "section_breakdown": section_breakdown,
        "weak_areas": weak_areas,
        "strong_areas": strong_areas,
        "failure_reasons": failure_reasons,
        "improvement_suggestions": report.improvement_suggestions,
        "ai_insights": report.ai_insights,
        "cohort_stats": {
            "rank": rank,
            "total_candidates": total_candidates,
            "percentile": percentile,
            "cohort_average_percentage": cohort_avg,
            "cohort_highest_percentage": cohort_high,
            "cohort_pass_rate": cohort_pass_rate,
        },
        "proctoring_summary": proctoring_summary,
        "question_review": question_review,
        "time_taken_seconds": report.time_taken_seconds,
        "generated_at": report.generated_at,
    }


def build_result_pdf(report: ResultReport, exam: Exam, student: Student, institute_name: str = "BrightInfoTech") -> bytes:
    """Generate a clean branded PDF result report using ReportLab."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"<b>{institute_name} - Official Examination Scorecard</b>", styles["Title"]))
    elements.append(Spacer(1, 10))

    max_score = float(report.total_marks or exam.total_marks or 0.0)
    passing_cutoff = float(getattr(report, "passing_marks", 0.0) or 0.0) or (
        float(exam.passing_marks) if exam.passing_marks else round((float(exam.passing_percentage or 40.0) / 100.0) * max_score, 2)
    )
    shortfall = round(max(0.0, passing_cutoff - float(report.obtained_marks or 0.0)), 2)

    meta_data = [
        ["Candidate Name", student.full_name, "Candidate ID", student.student_code],
        ["Examination", exam.title, "Subject", exam.course_name],
        ["Exam Date", str(exam.exam_date), "Verdict", "PASSED / QUALIFIED" if report.passed else "FAILED / NOT QUALIFIED"],
        ["Marks Obtained", f"{report.obtained_marks} / {report.total_marks} ({report.percentage}%)", "Passing Cutoff", f"{passing_cutoff} ({exam.passing_percentage}%)"],
        ["Accuracy", f"{report.accuracy_percentage}%", "Time Spent", f"{round(report.time_taken_seconds / 60, 1)} min"],
    ]
    meta_table = Table(meta_data, colWidths=[110, 155, 100, 145])
    meta_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2FF")),
            ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#EEF2FF")),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#0F172A")),
            ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("PADDING", (0, 0), (-1, -1), 6),
        ])
    )
    elements.append(meta_table)
    elements.append(Spacer(1, 14))

    failure_reasons = list(getattr(report, "failure_reasons", None) or [])
    if not report.passed and not failure_reasons:
        failure_reasons = [f"Scored {shortfall} marks below the passing cutoff of {passing_cutoff} marks."]
    if failure_reasons:
        elements.append(Paragraph("<b>Why Result Was Not Qualified (Root Cause Analysis)</b>", styles["Heading2"]))
        for rsn in failure_reasons:
            elements.append(Paragraph(f"• {rsn}", styles["Normal"]))
            elements.append(Spacer(1, 3))
        elements.append(Spacer(1, 10))

    weak_areas = list(getattr(report, "weak_areas", None) or [])
    if weak_areas:
        elements.append(Paragraph("<b>Identified Weak Areas (< 60%)</b>", styles["Heading2"]))
        w_rows = [["Topic", "Score", "Score %", "Priority"]]
        for w in weak_areas:
            w_rows.append([str(w.get("topic", "")), f"{w.get('obtained', 0)}/{w.get('total', 0)}", f"{w.get('percentage', 0)}%", str(w.get("priority", "Needs Focus"))])
        w_table = Table(w_rows, colWidths=[220, 100, 90, 100])
        w_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#BE123C")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#FECDD3")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ])
        )
        elements.append(w_table)
        elements.append(Spacer(1, 14))

    section_breakdown = list(getattr(report, "section_breakdown", None) or [])
    if section_breakdown:
        elements.append(Paragraph("<b>Section-Wise Performance</b>", styles["Heading2"]))
        sec_rows = [["Section", "Questions", "Correct", "Obtained / Total", "Score %"]]
        for s in section_breakdown:
            sec_rows.append([
                str(s.get("label", s.get("section", ""))),
                str(s.get("questions", "-")),
                str(s.get("correct", "-")),
                f"{s.get('obtained', 0)} / {s.get('total', '-')}",
                f"{s.get('percentage', '-')}%",
            ])
        s_table = Table(sec_rows, colWidths=[170, 75, 75, 110, 80])
        s_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ])
        )
        elements.append(s_table)
        elements.append(Spacer(1, 14))

    elements.append(Paragraph("<b>Topic-Wise Performance</b>", styles["Heading2"]))
    topic_rows = [["Topic", "Obtained Marks", "Total Marks", "Score %"]]
    for item in report.topic_breakdown or []:
        topic_rows.append([
            str(item.get("topic", "")),
            str(item.get("obtained", 0)),
            str(item.get("total", 0)),
            f"{item.get('percentage', 0)}%",
        ])
    t_table = Table(topic_rows, colWidths=[230, 95, 95, 90])
    t_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("PADDING", (0, 0), (-1, -1), 6),
        ])
    )
    elements.append(t_table)
    elements.append(Spacer(1, 16))

    if report.difficulty_breakdown:
        elements.append(Paragraph("<b>Difficulty-Wise Performance</b>", styles["Heading2"]))
        diff_rows = [["Difficulty", "Questions", "Obtained", "Total", "Score %"]]
        for d in report.difficulty_breakdown:
            diff_rows.append([
                str(d.get("difficulty", "")).title(),
                str(d.get("questions", 0)),
                str(d.get("obtained", 0)),
                str(d.get("total", 0)),
                f"{d.get('percentage', 0)}%",
            ])
        d_table = Table(diff_rows, colWidths=[120, 90, 100, 100, 100])
        d_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ])
        )
        elements.append(d_table)
        elements.append(Spacer(1, 16))

    elements.append(Paragraph("<b>Performance Insights & Recommendations</b>", styles["Heading2"]))
    for tip in (report.ai_insights or report.improvement_suggestions or []):
        elements.append(Paragraph(f"• {tip}", styles["Normal"]))
        elements.append(Spacer(1, 4))

    doc.build(elements)
    return buffer.getvalue()


def build_results_excel(rows: List[Dict[str, Any]]) -> bytes:
    """Export filtered examination results into a formatted Excel (.xlsx) workbook."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Exam Results"

    headers = [
        "Student Code",
        "Student Name",
        "Examination",
        "Obtained Marks",
        "Total Marks",
        "Percentage %",
        "Accuracy %",
        "Result",
        "Objective Score",
        "Coding Score",
        "Correct",
        "Incorrect",
        "Unanswered",
        "Time Taken (min)",
    ]
    ws.append(headers)
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font

    for r in rows:
        ws.append([
            r.get("student_code", ""),
            r.get("student_name", ""),
            r.get("exam_title", ""),
            r.get("obtained_marks", 0),
            r.get("total_marks", 0),
            r.get("percentage", 0),
            r.get("accuracy_percentage", 0),
            "PASS" if r.get("passed") else "FAIL",
            r.get("mcq_score", 0),
            r.get("coding_score", 0),
            r.get("correct_count", 0),
            r.get("incorrect_count", 0),
            r.get("unanswered_count", 0),
            round((r.get("time_taken_seconds", 0) or 0) / 60.0, 1),
        ])

    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 36)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()
