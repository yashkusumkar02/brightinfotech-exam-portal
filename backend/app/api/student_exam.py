"""Student Dashboard, Access Verification, Pre-Generated Paper Retrieval, Sandbox Execution, Monitoring, and Results APIs."""

from datetime import datetime, timedelta, timezone
import secrets
import threading
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.ai.question_generator import sanitize_coding_starter_code
from app.code_execution.sandbox import execute_python_code
from app.core.config import get_settings
from app.core.database import get_db
from app.exam_engine.evaluator import (
    build_detailed_result_payload,
    build_result_pdf,
    classify_execution_error,
    evaluate_coding_question,
    evaluate_public_sample_cases,
    finalize_attempt_evaluation,
)
from app.models.models import (
    CodingSubmission,
    Exam,
    ExamAccessCode,
    ExamAssignment,
    ExamAttempt,
    ExamMonitoringEvent,
    ExamQuestionAllocation,
    InstituteSettings,
    ProctoringEvidence,
    QuestionBank,
    ResultReport,
    SecurityAuditLog,
    Student,
    StudentAnswer,
    StudentExamPaper,
    StudentExamPaperQuestion,
)
from app.schemas.schemas import (
    EvidenceUploadRequest,
    MonitoringEventRequest,
    PublicTestCaseView,
    RunCodeRequest,
    SaveAnswerRequest,
    StartExamRequest,
    StudentQuestionView,
    SubmitCodeRequest,
)
from app.security.auth import (
    create_exam_session_token,
    get_current_student,
    inspect_exam_session_cookie,
    verify_access_code_hash,
    verify_exam_session_token,
)
from app.security.rate_limit import enforce_rate_limit, rate_limiter
from app.services.analytics_access_service import resolve_student_analytics_access
from app.services.exam_lifecycle import compute_attempt_hard_expiry, sync_expired_exams
from app.services.paper_generation_service import revalidate_exam_question_row

IST_TZ = ZoneInfo("Asia/Kolkata")


def _current_ist_now() -> datetime:
    return datetime.now(IST_TZ)


def _compute_ist_window(exam: Exam) -> tuple[datetime, datetime, datetime]:
    window_start = datetime.combine(exam.exam_date, exam.start_time, tzinfo=IST_TZ)
    window_end = datetime.combine(exam.exam_date, exam.end_time, tzinfo=IST_TZ)
    if window_end <= window_start:
        window_end += timedelta(days=1)
    latest_start = window_end - timedelta(minutes=int(exam.duration_minutes or 1))
    return window_start, window_end, latest_start

router = APIRouter(prefix="/student", tags=["Student Examination"])

SUBMISSION_GRACE_SECONDS = 10

_start_locks: Dict[str, threading.Lock] = {}
_start_locks_guard = threading.Lock()


def _get_exam_start_lock(exam_id: str, student_id: str) -> threading.Lock:
    key = f"{exam_id}:{student_id}"
    with _start_locks_guard:
        if key not in _start_locks:
            _start_locks[key] = threading.Lock()
        return _start_locks[key]


def _ensure_aware_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _get_student_attempt_or_404(db: Session, attempt_id: str, student: Student) -> ExamAttempt:
    attempt = (
        db.query(ExamAttempt)
        .filter(ExamAttempt.id == attempt_id, ExamAttempt.student_id == student.id)
        .first()
    )
    if not attempt:
        raise HTTPException(status_code=404, detail="Examination attempt not found.")
    return attempt


def _record_security_audit(
    db: Session,
    *,
    event_type: str,
    actor_role: str = "student",
    actor_id: Optional[str] = None,
    exam_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    db.add(
        SecurityAuditLog(
            event_type=event_type,
            actor_role=actor_role,
            actor_id=actor_id,
            exam_id=exam_id,
            ip_address=ip_address,
            details=details or {},
        )
    )


def _check_session_token(
    db: Session,
    attempt: ExamAttempt,
    student_id: str,
    header_token: Optional[str],
    cookie_token: Optional[str] = None,
) -> None:
    now = datetime.now(timezone.utc)
    attempt.last_activity_at = now
    mismatch = False
    reason = ""
    if header_token:
        if attempt.active_session_token and header_token.strip() != attempt.active_session_token:
            mismatch = True
            reason = "Concurrent or stale session token header detected."
    elif cookie_token:
        claims = inspect_exam_session_cookie(cookie_token)
        if not claims:
            mismatch = True
            reason = "Invalid or tampered signed exam session cookie."
        elif (
            claims.get("sub") == student_id
            and claims.get("attempt_id") == attempt.id
            and attempt.active_session_token
            and claims.get("nonce") != attempt.active_session_token
        ):
            mismatch = True
            reason = "Stale signed exam session cookie from another tab/session."

    if mismatch:
        db.add(
            ExamMonitoringEvent(
                attempt_id=attempt.id,
                student_id=student_id,
                event_type="multiple_session_detected",
                details={"reason": reason},
            )
        )
        attempt.warning_count = (attempt.warning_count or 0) + 1
        attempt.flagged_for_review = True
        _record_security_audit(
            db,
            event_type="multiple_session_detected",
            actor_role="student",
            actor_id=student_id,
            exam_id=attempt.exam_id,
            details={"attempt_id": attempt.id, "reason": reason},
        )


def _build_student_question_views(
    db: Session,
    exam: Exam,
    student_id: str,
    attempt_id: str,
) -> List[StudentQuestionView]:
    allocs = (
        db.query(ExamQuestionAllocation)
        .filter(ExamQuestionAllocation.exam_id == exam.id, ExamQuestionAllocation.student_id == student_id)
        .order_by(ExamQuestionAllocation.question_order)
        .all()
    )
    q_ids = [a.question_id for a in allocs]
    questions: Dict[str, QuestionBank] = {}
    if q_ids:
        approved_rows = (
            db.query(QuestionBank)
            .filter(
                QuestionBank.id.in_(q_ids),
                QuestionBank.exam_id == exam.id,
                QuestionBank.is_approved.is_(True),
                QuestionBank.validation_status == "valid",
                QuestionBank.syllabus_topic_verified.is_(True),
            )
            .all()
        )
        for row in approved_rows:
            ok_curr, _err_curr, _sum_curr = revalidate_exam_question_row(exam, row)
            if ok_curr:
                questions[row.id] = row
    answers = {
        a.question_id: a
        for a in db.query(StudentAnswer).filter(StudentAnswer.attempt_id == attempt_id).all()
    }

    views: List[StudentQuestionView] = []
    for al in allocs:
        q = questions.get(al.question_id)
        if not q:
            continue
        ans = answers.get(q.id)

        ordered_options: List[str] = []
        if q.options:
            if al.option_order and len(al.option_order) == len(q.options):
                ordered_options = [q.options[i] for i in al.option_order]
            else:
                ordered_options = list(q.options)

        public_cases = [
            PublicTestCaseView(
                input=str(tc.get("input", "")),
                expected_output=str(tc.get("expected_output", "")),
                weight=float(tc.get("weight", 1.0)),
                description=tc.get("description"),
            )
            for tc in (q.public_test_cases or [])
        ]

        safe_starter = (
            sanitize_coding_starter_code(q.starter_code, q.reference_solution)
            if q.question_type == "coding"
            else q.starter_code
        )
        initial_code = safe_starter
        if q.question_type == "coding" and ans and ans.submitted_code is not None:
            if (ans.submitted_code or "").strip() != (q.starter_code or "").strip() or (q.starter_code or "").strip() == (safe_starter or "").strip():
                initial_code = ans.submitted_code
        elif ans:
            initial_code = ans.submitted_code

        views.append(
            StudentQuestionView(
                question_id=q.id,
                question_order=al.question_order,
                topic=q.topic,
                difficulty=q.difficulty,
                question_type=q.question_type,
                question_text=q.question_text,
                code_snippet=q.code_snippet,
                marks=float(al.allocated_marks),
                options=ordered_options,
                starter_code=safe_starter,
                constraints=getattr(q, "constraints", None),
                input_description=getattr(q, "input_description", None),
                output_description=getattr(q, "output_description", None),
                public_test_cases=public_cases,
                selected_option=ans.selected_option if ans else None,
                selected_options=list(ans.selected_options or []) if ans else [],
                text_answer=ans.text_answer if ans else None,
                submitted_code=initial_code,
                marked_for_review=ans.marked_for_review if ans else False,
                visited=ans.visited if ans else False,
            )
        )
    return views


@router.get("/dashboard")
def get_student_dashboard(
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    sync_expired_exams(db, now_ist=_current_ist_now())
    assignments = db.query(ExamAssignment).filter(ExamAssignment.student_id == student.id).all()
    exam_ids = [a.exam_id for a in assignments]
    exams = db.query(Exam).filter(Exam.id.in_(exam_ids)).order_by(Exam.exam_date.asc()).all() if exam_ids else []

    upcoming = []
    available = []
    completed = []
    released_results = []

    for e in exams:
        if getattr(e, "is_archived", False) or e.status in ("draft", "cancelled", "archived"):
            continue
        attempts = (
            db.query(ExamAttempt)
            .filter(ExamAttempt.exam_id == e.id, ExamAttempt.student_id == student.id)
            .order_by(ExamAttempt.attempt_number.desc())
            .all()
        )
        latest_attempt = attempts[0] if attempts else None
        total_q = e.mcq_count + e.output_count + e.coding_count
        _, _, latest_start_dt = _compute_ist_window(e) if (e.exam_date and e.start_time and e.end_time) else (None, None, None)
        card = {
            "id": e.id,
            "title": e.title,
            "description": e.description,
            "course_name": e.course_name,
            "syllabus_topics": e.syllabus_topics or [],
            "exam_date": str(e.exam_date),
            "start_time": str(e.start_time),
            "end_time": str(e.end_time),
            "latest_start_time": latest_start_dt.strftime("%H:%M") if latest_start_dt else None,
            "timezone": "Asia/Kolkata",
            "duration_minutes": e.duration_minutes,
            "total_marks": e.total_marks,
            "passing_marks": e.passing_marks,
            "passing_percentage": e.passing_percentage,
            "total_questions": total_q,
            "status": e.status,
            "results_released": e.results_released,
            "attempts_used": len(attempts),
            "max_attempts": e.max_attempts,
            "latest_attempt_id": latest_attempt.id if latest_attempt else None,
            "latest_attempt_status": latest_attempt.status if latest_attempt else "not_started",
            "attempt_status": latest_attempt.status if latest_attempt else "not_started",
            "submitted_at": latest_attempt.submitted_at.isoformat() if (latest_attempt and latest_attempt.submitted_at) else None,
            "student_status": "scheduled",
            "display_status": "Scheduled",
            "evaluation_status": "not_started",
            "can_start": bool(
                e.status in ("published", "scheduled", "active", "live")
                and (
                    (latest_attempt and latest_attempt.status == "in_progress")
                    or len(attempts) < e.max_attempts
                )
            ),
        }

        if latest_attempt and latest_attempt.status in ("submitted", "auto_submitted"):
            rep = db.query(ResultReport).filter(ResultReport.attempt_id == latest_attempt.id).first()
            card["evaluation_status"] = (
                "results_released" if (e.results_released and rep) else ("evaluated" if rep else "pending")
            )
            card["student_status"] = "results_released" if (e.results_released and rep) else "completed"
            card["display_status"] = "Results Released" if (e.results_released and rep) else "Completed"
            card["submission_status"] = (
                "Auto Submitted" if latest_attempt.status == "auto_submitted" else "Submitted"
            )
            if e.results_released and rep:
                card["obtained_marks"] = rep.obtained_marks
                card["percentage"] = rep.percentage
                card["passed"] = rep.passed
                released_results.append({
                    "report_id": rep.id,
                    "attempt_id": rep.attempt_id,
                    "exam_id": e.id,
                    "exam_title": e.title,
                    "obtained_marks": rep.obtained_marks,
                    "total_marks": rep.total_marks,
                    "percentage": rep.percentage,
                    "passed": rep.passed,
                    "generated_at": rep.generated_at,
                })
            completed.append(card)
        elif latest_attempt and latest_attempt.status == "in_progress":
            card["student_status"] = "in_progress"
            card["display_status"] = "In Progress"
            card["evaluation_status"] = "in_progress"
            available.append(card)
        elif e.status == "completed":
            card["attempt_status"] = latest_attempt.status if latest_attempt else "not_attempted"
            card["student_status"] = "revoked" if (latest_attempt and latest_attempt.status == "revoked") else "missed"
            card["display_status"] = "Revoked" if (latest_attempt and latest_attempt.status == "revoked") else "Window Closed"
            card["evaluation_status"] = "not_applicable"
            completed.append(card)
        elif e.status in ("published", "active", "live"):
            card["student_status"] = "scheduled"
            card["display_status"] = "Live" if e.status in ("live", "active") else "Published"
            available.append(card)
        else:
            card["student_status"] = "scheduled"
            card["display_status"] = "Scheduled"
            upcoming.append(card)

    batches = [
        {"id": link.batch.id, "name": link.batch.name}
        for link in student.batch_links
        if link.batch is not None
    ]

    da_access = resolve_student_analytics_access(db, student)

    return {
        "student": {
            "id": student.id,
            "student_code": student.student_code,
            "username": student.username,
            "full_name": student.full_name,
            "email": student.email,
            "batches": batches,
            "data_analytics_access": da_access,
        },
        "data_analytics_access": da_access,
        "upcoming_exams": upcoming,
        "available_exams": available,
        "completed_exams": completed,
        "results": released_results,
    }


def _effective_camera_proctoring(
    db: Session,
    exam: Optional[Exam],
    student_id: str,
    assigned: Optional[ExamAssignment] = None,
) -> bool:
    """Resolve effective per-student camera proctoring requirement."""
    if not exam or not bool(getattr(exam, "require_camera_proctoring", True)):
        return False
    row = assigned or (
        db.query(ExamAssignment)
        .filter(ExamAssignment.exam_id == exam.id, ExamAssignment.student_id == student_id)
        .first()
    )
    if not row:
        return True
    return bool(getattr(row, "camera_proctoring_enabled", True))


@router.get("/exams/{exam_id}/instructions")
def get_exam_instructions(
    exam_id: str,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    sync_expired_exams(db, exam_id=exam_id, now_ist=_current_ist_now())
    assigned = (
        db.query(ExamAssignment)
        .filter(ExamAssignment.exam_id == exam_id, ExamAssignment.student_id == student.id)
        .first()
    )
    if not assigned:
        raise HTTPException(status_code=403, detail="You are not assigned to this examination.")

    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam or getattr(exam, "is_archived", False) or exam.status in ("draft", "cancelled", "archived"):
        raise HTTPException(status_code=404, detail="Examination is not available.")

    active_attempt = (
        db.query(ExamAttempt)
        .filter(
            ExamAttempt.exam_id == exam.id,
            ExamAttempt.student_id == student.id,
            ExamAttempt.status == "in_progress",
        )
        .first()
    )
    total_q = exam.mcq_count + exam.output_count + exam.coding_count
    _, _, latest_start_dt = (
        _compute_ist_window(exam) if (exam.exam_date and exam.start_time and exam.end_time) else (None, None, None)
    )

    cam_required = _effective_camera_proctoring(db, exam, student.id, assigned)
    return {
        "exam_id": exam.id,
        "title": exam.title,
        "description": exam.description,
        "course_name": exam.course_name,
        "coding_language": getattr(exam, "coding_language", "python") or "python",
        "syllabus_topics": exam.syllabus_topics or [],
        "exam_date": str(exam.exam_date),
        "start_time": str(exam.start_time),
        "end_time": str(exam.end_time),
        "latest_start_time": latest_start_dt.strftime("%H:%M") if latest_start_dt else None,
        "timezone": "Asia/Kolkata",
        "duration_minutes": exam.duration_minutes,
        "total_marks": exam.total_marks,
        "passing_marks": exam.passing_marks,
        "passing_percentage": exam.passing_percentage,
        "total_questions": total_q,
        "question_breakdown": {
            "mcq": exam.mcq_count,
            "output_based": exam.output_count,
            "coding": exam.coding_count,
        },
        "allow_navigation": exam.allow_navigation,
        "negative_marking_enabled": exam.negative_marking_enabled,
        "negative_marks_per_wrong": exam.negative_marks_per_wrong,
        "warning_threshold": exam.warning_threshold,
        "max_tab_switches": int(getattr(exam, "max_tab_switches", 2) or 2),
        "require_camera_proctoring": cam_required,
        "require_fullscreen": bool(getattr(exam, "require_fullscreen", True)),
        "monitor_tab_switch": bool(getattr(exam, "monitor_tab_switch", True)),
        "detect_multiple_faces": bool(getattr(exam, "detect_multiple_faces", True)) and cam_required,
        "detect_no_face": bool(getattr(exam, "detect_no_face", True)) and cam_required,
        "require_microphone": bool(getattr(exam, "require_microphone", False)) and cam_required,
        "capture_evidence": bool(getattr(exam, "capture_evidence", False)) and cam_required,
        "proctor_browser_visibility": bool(getattr(exam, "proctor_browser_visibility", True)),
        "proctor_copy_paste_restrict": bool(getattr(exam, "proctor_copy_paste_restrict", True)),
        "proctor_camera_disconnect_alert": bool(getattr(exam, "proctor_camera_disconnect_alert", True)) and cam_required,
        "proctor_auto_submit_timer": bool(getattr(exam, "proctor_auto_submit_timer", True)),
        "instructions": exam.instructions,
        "status": exam.status,
        "has_active_attempt": bool(active_attempt),
        "active_attempt_id": active_attempt.id if active_attempt else None,
    }


def _sync_allocations_from_pregenerated_paper(
    db: Session,
    exam: Exam,
    student: Student,
) -> int:
    """Ensure ExamQuestionAllocation rows exist strictly from an already-generated StudentExamPaper (NO AI calls)."""
    alloc_cnt = (
        db.query(ExamQuestionAllocation)
        .filter(ExamQuestionAllocation.exam_id == exam.id, ExamQuestionAllocation.student_id == student.id)
        .count()
    )
    if alloc_cnt > 0:
        return alloc_cnt

    bank_ver = int(getattr(exam, "question_bank_version", 1) or 1)
    if bool(getattr(exam, "papers_outdated", False)):
        return 0
    paper = (
        db.query(StudentExamPaper)
        .filter(
            StudentExamPaper.exam_id == exam.id,
            StudentExamPaper.student_id == student.id,
            StudentExamPaper.question_bank_version == bank_ver,
            StudentExamPaper.is_active.is_(True),
            StudentExamPaper.status == "ready",
        )
        .first()
    )
    if not paper:
        return 0

    pqs = (
        db.query(StudentExamPaperQuestion)
        .filter(StudentExamPaperQuestion.paper_id == paper.id)
        .order_by(StudentExamPaperQuestion.question_order.asc())
        .all()
    )
    if not pqs:
        return 0
    pq_qids = [pq.question_id for pq in pqs]
    valid_q_map = {
        row.id: row
        for row in db.query(QuestionBank)
        .filter(
            QuestionBank.id.in_(pq_qids),
            QuestionBank.exam_id == exam.id,
            QuestionBank.is_approved.is_(True),
            QuestionBank.validation_status == "valid",
            QuestionBank.syllabus_topic_verified.is_(True),
        )
        .all()
    }
    for pq in pqs:
        row = valid_q_map.get(pq.question_id)
        if not row:
            return 0
        ok_curr, _err_curr, _sum_curr = revalidate_exam_question_row(exam, row)
        if not ok_curr:
            return 0
    for pq in pqs:
        db.add(
            ExamQuestionAllocation(
                exam_id=exam.id,
                student_id=student.id,
                paper_id=paper.id,
                paper_version=paper.paper_version,
                question_id=pq.question_id,
                question_order=pq.question_order,
                option_order=pq.option_order,
                allocated_marks=pq.allocated_marks,
            )
        )
    db.flush()
    return len(pqs)


def _set_exam_session_cookie(
    response: Response,
    attempt: ExamAttempt,
    exam: Exam,
    student: Student,
) -> None:
    signed = create_exam_session_token(
        attempt_id=attempt.id,
        exam_id=exam.id,
        student_id=student.id,
        nonce=attempt.active_session_token or secrets.token_urlsafe(12),
        ttl_minutes=max(15, int(exam.duration_minutes or 60) + 15),
    )
    is_prod = get_settings().APP_ENV.lower() == "production"
    response.set_cookie(
        key="bit_exam_session",
        value=signed,
        httponly=True,
        secure=is_prod,
        samesite="none" if is_prod else "lax",
        max_age=max(900, (int(exam.duration_minutes or 60) + 15) * 60),
    )


@router.post("/exams/{exam_id}/start", dependencies=[Depends(enforce_rate_limit("exam_start", 600))])
def start_or_resume_exam(
    exam_id: str,
    payload: StartExamRequest,
    request: Request,
    response: Response,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    """Verify student eligibility, generate unique AI questions on demand if fresh start, and start timer."""
    if get_settings().APP_ENV != "test":
        rate_limiter.check(f"exam_start_stu:{student.id}:{exam_id}", limit_override=15)
    client_ip = request.client.host if request.client else "unknown"
    assigned = (
        db.query(ExamAssignment)
        .filter(ExamAssignment.exam_id == exam_id, ExamAssignment.student_id == student.id)
        .first()
    )
    if not assigned:
        raise HTTPException(status_code=403, detail="You are not assigned to this examination.")

    sync_expired_exams(db, exam_id=exam_id, now_ist=_current_ist_now())
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Examination not found.")
    if getattr(exam, "is_archived", False) or exam.status == "archived":
        raise HTTPException(status_code=403, detail="This examination is archived and no longer accepting attempts.")
    if exam.status == "cancelled":
        raise HTTPException(status_code=403, detail="This examination has been cancelled by the administrator.")
    if exam.status == "completed":
        raise HTTPException(status_code=403, detail="Examination availability window has already closed.")
    if exam.status not in ("published", "scheduled", "active", "live"):
        raise HTTPException(status_code=403, detail="Examination is not currently open for starting.")

    lock = _get_exam_start_lock(exam.id, student.id)
    with lock:
        now = datetime.now(timezone.utc)

        # Idempotent resume for active in-progress attempt
        active_attempt = (
            db.query(ExamAttempt)
            .filter(
                ExamAttempt.exam_id == exam.id,
                ExamAttempt.student_id == student.id,
                ExamAttempt.status == "in_progress",
            )
            .first()
        )
        if active_attempt:
            exp = compute_attempt_hard_expiry(active_attempt, exam)
            if now > exp + timedelta(seconds=SUBMISSION_GRACE_SECONDS):
                finalize_attempt_evaluation(db, active_attempt, exam, submission_status="auto_submitted")
                raise HTTPException(status_code=400, detail="Your previous attempt expired and was auto-submitted.")

            if not active_attempt.active_session_token:
                active_attempt.active_session_token = secrets.token_urlsafe(24)
            active_attempt.last_activity_at = now
            db.commit()

            _set_exam_session_cookie(response, active_attempt, exam, student)
            questions = _build_student_question_views(db, exam, student.id, active_attempt.id)
            cam_required = _effective_camera_proctoring(db, exam, student.id, assigned) and bool(
                getattr(active_attempt, "camera_proctoring_required", True)
            )
            return {
                "attempt_id": active_attempt.id,
                "exam_id": exam.id,
                "exam_title": exam.title,
                "coding_language": getattr(exam, "coding_language", "python") or "python",
                "allow_navigation": exam.allow_navigation,
                "require_camera_proctoring": cam_required,
                "require_fullscreen": bool(getattr(exam, "require_fullscreen", True)),
                "monitor_tab_switch": bool(getattr(exam, "monitor_tab_switch", True)),
                "detect_multiple_faces": bool(getattr(exam, "detect_multiple_faces", True)) and cam_required,
                "detect_no_face": bool(getattr(exam, "detect_no_face", True)) and cam_required,
                "require_microphone": bool(getattr(exam, "require_microphone", False)) and cam_required,
                "capture_evidence": bool(getattr(exam, "capture_evidence", False)) and cam_required,
                "proctor_browser_visibility": bool(getattr(exam, "proctor_browser_visibility", True)),
                "proctor_copy_paste_restrict": bool(getattr(exam, "proctor_copy_paste_restrict", True)),
                "proctor_camera_disconnect_alert": bool(getattr(exam, "proctor_camera_disconnect_alert", True)) and cam_required,
                "proctor_auto_submit_timer": bool(getattr(exam, "proctor_auto_submit_timer", True)),
                "warning_threshold": exam.warning_threshold,
                "warning_count": active_attempt.warning_count,
                "max_tab_switches": int(getattr(exam, "max_tab_switches", 2) or 2),
                "tab_switch_count": int(getattr(active_attempt, "tab_switch_count", 0) or 0),
                "session_token": active_attempt.active_session_token,
                "started_at": active_attempt.started_at,
                "expires_at": active_attempt.expires_at,
                "server_now": now,
                "remaining_seconds": max(0, int((exp - now).total_seconds())),
                "questions": questions,
            }

        window_end_ist = None
        if exam.status in ("published", "scheduled", "active", "live") and exam.exam_date and exam.start_time and exam.end_time:
            ist_now = _current_ist_now()
            window_start, window_end_ist, _ = _compute_ist_window(exam)
            if ist_now < window_start:
                raise HTTPException(
                    status_code=403,
                    detail=f"Examination window has not started yet (opens {exam.exam_date} at {str(exam.start_time)[:5]} IST).",
                )
            if ist_now > window_end_ist:
                raise HTTPException(
                    status_code=403,
                    detail="Examination availability window has already closed.",
                )

        prior_attempts = (
            db.query(ExamAttempt)
            .filter(ExamAttempt.exam_id == exam.id, ExamAttempt.student_id == student.id)
            .count()
        )
        if prior_attempts >= exam.max_attempts:
            raise HTTPException(status_code=403, detail="Maximum examination attempts already completed.")

        if not payload.camera_consent_given:
            raise HTTPException(
                status_code=400,
                detail="Webcam monitoring consent (video only, no audio) is required before starting.",
            )

        # Verify cryptographic single-use access code BEFORE spending AI tokens
        code_rec = (
            db.query(ExamAccessCode)
            .filter(ExamAccessCode.exam_id == exam.id, ExamAccessCode.student_id == student.id)
            .first()
        )
        if not code_rec:
            raise HTTPException(status_code=403, detail="No access code issued for your account. Contact Admin.")
        if not getattr(code_rec, "is_active", True) or getattr(code_rec, "revoked_at", None) is not None:
            _record_security_audit(
                db,
                event_type="code_verify_revoked",
                actor_id=student.id,
                exam_id=exam.id,
                ip_address=client_ip,
            )
            db.commit()
            raise HTTPException(status_code=403, detail="Your examination access code has been revoked by the Administrator.")
        if code_rec.is_used:
            raise HTTPException(status_code=403, detail="This access code has already been used.")
        if code_rec.locked_until and now < _ensure_aware_utc(code_rec.locked_until):
            raise HTTPException(
                status_code=429,
                detail="Too many failed access code attempts. Code verification is temporarily locked for 15 minutes.",
            )
        if now > _ensure_aware_utc(code_rec.expires_at):
            raise HTTPException(status_code=403, detail="This access code has expired.")
        if not verify_access_code_hash(payload.access_code, code_rec.code_hash, exam.id, student.id):
            code_rec.failed_attempts = int(code_rec.failed_attempts or 0) + 1
            if code_rec.failed_attempts >= 5:
                code_rec.locked_until = now + timedelta(minutes=15)
                _record_security_audit(
                    db,
                    event_type="code_verify_locked",
                    actor_id=student.id,
                    exam_id=exam.id,
                    ip_address=client_ip,
                    details={"failed_attempts": code_rec.failed_attempts},
                )
                db.commit()
                raise HTTPException(
                    status_code=429,
                    detail="Too many failed access code attempts. Access code locked for 15 minutes.",
                )
            _record_security_audit(
                db,
                event_type="code_verify_failed",
                actor_id=student.id,
                exam_id=exam.id,
                ip_address=client_ip,
                details={"failed_attempts": code_rec.failed_attempts},
            )
            db.commit()
            raise HTTPException(status_code=403, detail="Invalid examination access code.")

        code_rec.failed_attempts = 0
        code_rec.locked_until = None

        # STRICT RULE: Retrieve pre-generated student paper from DB ONLY — ZERO AI calls at student exam start
        alloc_count = _sync_allocations_from_pregenerated_paper(db, exam, student)
        if alloc_count == 0:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Your personalized question paper has not been prepared by the administrator yet. Your access code was NOT consumed.",
            )

        # Start individual student timer strictly capped by the scheduled IST end_time.
        start_now = datetime.now(timezone.utc)
        code_rec.is_used = True
        code_rec.used_at = start_now

        duration_secs = max(0, int(exam.duration_minutes * 60))
        if window_end_ist is not None:
            ist_remaining = max(0, int((window_end_ist - _current_ist_now()).total_seconds()))
            capped_secs = min(duration_secs, ist_remaining)
            expires_at = start_now + timedelta(seconds=capped_secs)
            remaining_secs = capped_secs
        else:
            expires_at = start_now + timedelta(seconds=duration_secs)
            remaining_secs = duration_secs
        session_token = secrets.token_urlsafe(24)
        cam_required = _effective_camera_proctoring(db, exam, student.id, assigned)
        attempt = ExamAttempt(
            exam_id=exam.id,
            student_id=student.id,
            attempt_number=prior_attempts + 1,
            status="in_progress",
            started_at=start_now,
            expires_at=expires_at,
            camera_consent_given=cam_required,
            camera_proctoring_required=cam_required,
            active_session_token=session_token,
            max_score=exam.total_marks,
            camera_status="active" if cam_required else "not_applicable",
            face_status="pending" if cam_required else "not_applicable",
            lighting_status="pending" if cam_required else "not_applicable",
            fullscreen_active=bool(getattr(exam, "require_fullscreen", True)),
            last_activity_at=start_now,
        )
        db.add(attempt)
        _record_security_audit(
            db,
            event_type="exam_started",
            actor_id=student.id,
            exam_id=exam.id,
            ip_address=client_ip,
            details={"attempt_number": prior_attempts + 1, "camera_proctoring_required": cam_required},
        )
        db.commit()
        db.refresh(attempt)

        _set_exam_session_cookie(response, attempt, exam, student)
        questions = _build_student_question_views(db, exam, student.id, attempt.id)
        return {
            "attempt_id": attempt.id,
            "exam_id": exam.id,
            "exam_title": exam.title,
            "coding_language": getattr(exam, "coding_language", "python") or "python",
            "allow_navigation": exam.allow_navigation,
            "require_camera_proctoring": cam_required,
            "require_fullscreen": bool(getattr(exam, "require_fullscreen", True)),
            "monitor_tab_switch": bool(getattr(exam, "monitor_tab_switch", True)),
            "detect_multiple_faces": bool(getattr(exam, "detect_multiple_faces", True)) and cam_required,
            "detect_no_face": bool(getattr(exam, "detect_no_face", True)) and cam_required,
            "require_microphone": bool(getattr(exam, "require_microphone", False)) and cam_required,
            "capture_evidence": bool(getattr(exam, "capture_evidence", False)) and cam_required,
            "proctor_browser_visibility": bool(getattr(exam, "proctor_browser_visibility", True)),
            "proctor_copy_paste_restrict": bool(getattr(exam, "proctor_copy_paste_restrict", True)),
            "proctor_camera_disconnect_alert": bool(getattr(exam, "proctor_camera_disconnect_alert", True)) and cam_required,
            "proctor_auto_submit_timer": bool(getattr(exam, "proctor_auto_submit_timer", True)),
            "warning_threshold": exam.warning_threshold,
            "warning_count": attempt.warning_count,
            "max_tab_switches": int(getattr(exam, "max_tab_switches", 2) or 2),
            "tab_switch_count": int(getattr(attempt, "tab_switch_count", 0) or 0),
            "session_token": attempt.active_session_token,
            "started_at": attempt.started_at,
            "expires_at": attempt.expires_at,
            "server_now": start_now,
            "remaining_seconds": remaining_secs,
            "questions": questions,
        }


@router.get("/attempts/{attempt_id}/paper")
def get_active_attempt_paper(
    attempt_id: str,
    response: Response,
    x_exam_session_token: Optional[str] = Header(default=None),
    bit_exam_session: Optional[str] = Cookie(default=None),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    """Restore an active exam session on browser refresh without regenerating questions or resetting timer."""
    attempt = _get_student_attempt_or_404(db, attempt_id, student)
    exam = db.query(Exam).filter(Exam.id == attempt.exam_id).first()
    now = datetime.now(timezone.utc)
    exp = compute_attempt_hard_expiry(attempt, exam)

    if attempt.status == "in_progress" and now > exp + timedelta(seconds=SUBMISSION_GRACE_SECONDS):
        finalize_attempt_evaluation(db, attempt, exam, submission_status="auto_submitted")
        raise HTTPException(status_code=400, detail="Examination time expired and was auto-submitted.")
    if attempt.status != "in_progress":
        raise HTTPException(status_code=400, detail=f"Attempt is already {attempt.status}.")

    _check_session_token(db, attempt, student.id, x_exam_session_token, bit_exam_session)
    db.commit()
    _set_exam_session_cookie(response, attempt, exam, student)

    questions = _build_student_question_views(db, exam, student.id, attempt.id)
    cam_required = _effective_camera_proctoring(db, exam, student.id) and bool(
        getattr(attempt, "camera_proctoring_required", True)
    )
    return {
        "attempt_id": attempt.id,
        "exam_id": exam.id,
        "exam_title": exam.title,
        "coding_language": getattr(exam, "coding_language", "python") or "python",
        "allow_navigation": exam.allow_navigation,
        "require_camera_proctoring": cam_required,
        "require_fullscreen": bool(getattr(exam, "require_fullscreen", True)),
        "monitor_tab_switch": bool(getattr(exam, "monitor_tab_switch", True)),
        "detect_multiple_faces": bool(getattr(exam, "detect_multiple_faces", True)) and cam_required,
        "detect_no_face": bool(getattr(exam, "detect_no_face", True)) and cam_required,
        "require_microphone": bool(getattr(exam, "require_microphone", False)) and cam_required,
        "capture_evidence": bool(getattr(exam, "capture_evidence", False)) and cam_required,
        "proctor_browser_visibility": bool(getattr(exam, "proctor_browser_visibility", True)),
        "proctor_copy_paste_restrict": bool(getattr(exam, "proctor_copy_paste_restrict", True)),
        "proctor_camera_disconnect_alert": bool(getattr(exam, "proctor_camera_disconnect_alert", True)) and cam_required,
        "proctor_auto_submit_timer": bool(getattr(exam, "proctor_auto_submit_timer", True)),
        "warning_threshold": exam.warning_threshold,
        "warning_count": attempt.warning_count,
        "max_tab_switches": int(getattr(exam, "max_tab_switches", 2) or 2),
        "tab_switch_count": int(getattr(attempt, "tab_switch_count", 0) or 0),
        "session_token": attempt.active_session_token,
        "started_at": attempt.started_at,
        "expires_at": attempt.expires_at,
        "server_now": now,
        "remaining_seconds": max(0, int((exp - now).total_seconds())),
        "questions": questions,
    }


@router.post("/attempts/{attempt_id}/answers")
def save_student_answer(
    attempt_id: str,
    payload: SaveAnswerRequest,
    x_exam_session_token: Optional[str] = Header(default=None),
    bit_exam_session: Optional[str] = Cookie(default=None),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    attempt = _get_student_attempt_or_404(db, attempt_id, student)
    exam = db.query(Exam).filter(Exam.id == attempt.exam_id).first()
    now = datetime.now(timezone.utc)
    exp = compute_attempt_hard_expiry(attempt, exam)

    if attempt.status != "in_progress":
        raise HTTPException(status_code=400, detail="Examination already submitted.")
    if now > exp + timedelta(seconds=SUBMISSION_GRACE_SECONDS):
        finalize_attempt_evaluation(db, attempt, exam, submission_status="auto_submitted")
        raise HTTPException(status_code=400, detail="Time expired. Answers are locked and exam was auto-submitted.")

    alloc = (
        db.query(ExamQuestionAllocation)
        .filter(
            ExamQuestionAllocation.exam_id == exam.id,
            ExamQuestionAllocation.student_id == student.id,
            ExamQuestionAllocation.question_id == payload.question_id,
        )
        .first()
    )
    if not alloc:
        raise HTTPException(status_code=403, detail="Question is not part of your allocated examination paper.")
    q_chk = (
        db.query(QuestionBank)
        .filter(
            QuestionBank.id == payload.question_id,
            QuestionBank.exam_id == exam.id,
            QuestionBank.is_approved.is_(True),
            QuestionBank.validation_status == "valid",
            QuestionBank.syllabus_topic_verified.is_(True),
        )
        .first()
    )
    if not q_chk or not revalidate_exam_question_row(exam, q_chk)[0]:
        raise HTTPException(status_code=403, detail="Question is not approved or failed syllabus validation for this examination.")

    _check_session_token(db, attempt, student.id, x_exam_session_token, bit_exam_session)

    ans = (
        db.query(StudentAnswer)
        .filter(StudentAnswer.attempt_id == attempt.id, StudentAnswer.question_id == payload.question_id)
        .first()
    )
    if not ans:
        ans = StudentAnswer(attempt_id=attempt.id, question_id=payload.question_id)
        db.add(ans)

    if payload.selected_option is not None:
        ans.selected_option = payload.selected_option
    if payload.selected_options is not None:
        ans.selected_options = payload.selected_options
    if payload.text_answer is not None:
        ans.text_answer = payload.text_answer
    if payload.submitted_code is not None:
        ans.submitted_code = payload.submitted_code
    if payload.marked_for_review is not None:
        ans.marked_for_review = payload.marked_for_review
    ans.visited = payload.visited
    ans.updated_at = now
    db.commit()

    return {"saved": True, "saved_at": now, "warning_count": attempt.warning_count}


@router.post("/attempts/{attempt_id}/run-code", dependencies=[Depends(enforce_rate_limit("run_code", 240))])
def run_student_code(
    attempt_id: str,
    payload: RunCodeRequest,
    x_exam_session_token: Optional[str] = Header(default=None),
    bit_exam_session: Optional[str] = Cookie(default=None),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    attempt = _get_student_attempt_or_404(db, attempt_id, student)
    if attempt.status != "in_progress":
        raise HTTPException(status_code=400, detail="Examination is not in progress.")
    exam_run = db.query(Exam).filter(Exam.id == attempt.exam_id).first()
    now = datetime.now(timezone.utc)
    if now > compute_attempt_hard_expiry(attempt, exam_run) + timedelta(seconds=SUBMISSION_GRACE_SECONDS):
        raise HTTPException(status_code=400, detail="Examination time expired.")

    alloc = (
        db.query(ExamQuestionAllocation)
        .filter(
            ExamQuestionAllocation.exam_id == attempt.exam_id,
            ExamQuestionAllocation.student_id == student.id,
            ExamQuestionAllocation.question_id == payload.question_id,
        )
        .first()
    )
    if not alloc:
        raise HTTPException(status_code=403, detail="Question is not part of your allocated examination paper.")
    q = (
        db.query(QuestionBank)
        .filter(
            QuestionBank.id == payload.question_id,
            QuestionBank.exam_id == attempt.exam_id,
            QuestionBank.is_approved.is_(True),
            QuestionBank.validation_status == "valid",
            QuestionBank.syllabus_topic_verified.is_(True),
        )
        .first()
    )
    if not q or q.question_type != "coding" or not revalidate_exam_question_row(exam_run, q)[0]:
        raise HTTPException(status_code=403, detail="Coding question is not approved for your examination paper.")

    _check_session_token(db, attempt, student.id, x_exam_session_token, bit_exam_session)

    res = execute_python_code(
        source_code=payload.source_code,
        stdin_input=payload.stdin_input,
        timeout_sec=q.execution_timeout_sec,
        memory_limit_mb=q.memory_limit_mb,
    )
    sub = CodingSubmission(
        attempt_id=attempt.id,
        question_id=q.id,
        student_id=student.id,
        source_code=payload.source_code,
        stdin_input=payload.stdin_input,
        is_final_submission=False,
        stdout_output=res.stdout,
        stderr_output=res.stderr,
        exit_code=res.exit_code,
        execution_time_ms=res.execution_time_ms,
        status=res.status,
    )
    db.add(sub)
    db.commit()

    sample_eval = evaluate_public_sample_cases(q, payload.source_code)
    err_type = classify_execution_error(res.status, res.stderr)
    return {
        "stdout": res.stdout,
        "stderr": res.stderr,
        "exit_code": res.exit_code,
        "execution_time_ms": res.execution_time_ms,
        "status": res.status,
        "error_type": err_type,
        "sample_test_evaluation": sample_eval,
    }


@router.post("/attempts/{attempt_id}/submit-code", dependencies=[Depends(enforce_rate_limit("submit_code", 240))])
def submit_coding_answer(
    attempt_id: str,
    payload: SubmitCodeRequest,
    x_exam_session_token: Optional[str] = Header(default=None),
    bit_exam_session: Optional[str] = Cookie(default=None),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    attempt = _get_student_attempt_or_404(db, attempt_id, student)
    if attempt.status != "in_progress":
        raise HTTPException(status_code=400, detail="Examination is not in progress.")
    exam_sub = db.query(Exam).filter(Exam.id == attempt.exam_id).first()
    now = datetime.now(timezone.utc)
    if now > compute_attempt_hard_expiry(attempt, exam_sub) + timedelta(seconds=SUBMISSION_GRACE_SECONDS):
        raise HTTPException(status_code=400, detail="Examination time expired.")

    alloc = (
        db.query(ExamQuestionAllocation)
        .filter(
            ExamQuestionAllocation.exam_id == attempt.exam_id,
            ExamQuestionAllocation.student_id == student.id,
            ExamQuestionAllocation.question_id == payload.question_id,
        )
        .first()
    )
    if not alloc:
        raise HTTPException(status_code=403, detail="Question not assigned.")

    q = (
        db.query(QuestionBank)
        .filter(
            QuestionBank.id == payload.question_id,
            QuestionBank.exam_id == attempt.exam_id,
            QuestionBank.is_approved.is_(True),
            QuestionBank.validation_status == "valid",
            QuestionBank.syllabus_topic_verified.is_(True),
        )
        .first()
    )
    if not q or q.question_type != "coding" or not revalidate_exam_question_row(exam_sub, q)[0]:
        raise HTTPException(status_code=403, detail="Coding question is not approved for your examination paper.")

    _check_session_token(db, attempt, student.id, x_exam_session_token, bit_exam_session)

    evaluation = evaluate_coding_question(db, attempt, q, alloc, payload.source_code, student.id)
    all_results = list(evaluation.test_results or [])
    public_only_results = [tr for tr in all_results if tr.get("visibility") == "public"]
    hidden_total = sum(1 for tr in all_results if tr.get("visibility") != "public")
    public_passed = sum(1 for tr in public_only_results if tr.get("passed"))
    return {
        "question_id": q.id,
        "total_tests": evaluation.total_tests,
        "passed_tests": evaluation.passed_tests,
        "failed_tests": evaluation.failed_tests,
        "public_total_tests": len(public_only_results),
        "public_passed_tests": public_passed,
        "hidden_total_tests": hidden_total,
        "hidden_evaluated": hidden_total > 0,
        "execution_time_ms": evaluation.execution_time_ms,
        "public_test_results": public_only_results,
    }


@router.post("/attempts/{attempt_id}/monitoring")
def record_monitoring_event(
    attempt_id: str,
    payload: MonitoringEventRequest,
    response: Response,
    x_exam_session_token: Optional[str] = Header(default=None),
    bit_exam_session: Optional[str] = Cookie(default=None),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    attempt = _get_student_attempt_or_404(db, attempt_id, student)
    if attempt.status != "in_progress":
        return {"recorded": False, "exam_terminated": attempt.status in ("submitted", "auto_submitted")}

    exam = db.query(Exam).filter(Exam.id == attempt.exam_id).first()
    _check_session_token(db, attempt, student.id, x_exam_session_token, bit_exam_session)

    now = datetime.now(timezone.utc)
    attempt.last_activity_at = now
    et = payload.event_type

    req_cam = bool(getattr(attempt, "camera_proctoring_required", True)) and _effective_camera_proctoring(
        db, exam, student.id
    )
    camera_only_events = {
        "camera_started",
        "camera_restored",
        "camera_stopped",
        "camera_denied",
        "camera_obstructed",
        "face_detected",
        "face_restored",
        "face_missing",
        "prolonged_face_absence",
        "face_off_center",
        "multiple_faces",
        "lighting_ok",
        "low_light",
        "excessive_darkness",
        "overexposure",
        "scene_change",
    }
    if not req_cam and et in camera_only_events:
        attempt.camera_status = "not_applicable"
        attempt.face_status = "not_applicable"
        attempt.lighting_status = "not_applicable"
        db.commit()
        return {
            "recorded": False,
            "reason": "camera_proctoring_disabled_for_student",
            "warning_count": int(attempt.warning_count or 0),
            "warning_threshold": exam.warning_threshold if exam else 5,
            "tab_switch_count": int(getattr(attempt, "tab_switch_count", 0) or 0),
            "max_tab_switches": max(1, int(getattr(exam, "max_tab_switches", 2) or 2)) if exam else 2,
            "is_final_warning": False,
            "exam_terminated": False,
            "auto_submitted": False,
            "warning_level": 0,
            "threshold_exceeded": False,
            "camera_status": "not_applicable",
            "face_status": "not_applicable",
            "lighting_status": "not_applicable",
            "fullscreen_active": attempt.fullscreen_active,
            "flagged_for_review": attempt.flagged_for_review,
        }

    ev = ExamMonitoringEvent(
        attempt_id=attempt.id,
        exam_id=attempt.exam_id,
        student_id=student.id,
        event_type=payload.event_type,
        details=payload.details,
        confidence_score=float(payload.confidence_score) if payload.confidence_score is not None else 1.0,
        duration_seconds=payload.duration_seconds,
    )
    db.add(ev)

    # Update live camera/face/lighting/fullscreen telemetry
    if et in ("camera_started", "camera_restored", "face_detected", "face_restored", "lighting_ok"):
        attempt.camera_status = "active"
    elif et == "camera_obstructed":
        attempt.camera_status = "obstructed"
    elif et in ("camera_stopped", "camera_denied"):
        attempt.camera_status = "stopped" if et == "camera_stopped" else "denied"

    if et in ("face_detected", "face_restored"):
        attempt.face_status = "single_face"
    elif et in ("face_missing", "prolonged_face_absence"):
        attempt.face_status = "no_face"
    elif et == "multiple_faces":
        attempt.face_status = "multiple_faces"

    if et == "lighting_ok":
        attempt.lighting_status = "ok"
    elif et in ("low_light", "excessive_darkness"):
        attempt.lighting_status = "dark" if et == "excessive_darkness" else "low_light"
    elif et == "overexposure":
        attempt.lighting_status = "overexposed"

    if et == "fullscreen_entered":
        attempt.fullscreen_active = True
    elif et == "fullscreen_exit":
        attempt.fullscreen_active = False

    monitor_tab = bool(getattr(exam, "monitor_tab_switch", True)) if exam else True
    browser_vis = bool(getattr(exam, "proctor_browser_visibility", True)) if exam else True
    copy_paste_restrict = bool(getattr(exam, "proctor_copy_paste_restrict", True)) if exam else True
    cam_disconnect_alert = bool(getattr(exam, "proctor_camera_disconnect_alert", True)) if exam else True
    detect_multi = bool(getattr(exam, "detect_multiple_faces", True)) if exam else True
    detect_no = bool(getattr(exam, "detect_no_face", True)) if exam else True
    req_fullscreen = bool(getattr(exam, "require_fullscreen", True)) if exam else True
    req_mic = bool(getattr(exam, "require_microphone", False)) if exam else False

    warning_events = {
        "print_attempt",
        "screenshot_shortcut_attempt",
        "page_navigation",
        "context_menu",
        "multiple_session_detected",
    }
    if req_fullscreen:
        warning_events.add("fullscreen_exit")
    if copy_paste_restrict:
        warning_events.update({"copy_attempt", "paste_attempt", "cut_attempt"})
    if req_cam:
        if cam_disconnect_alert:
            warning_events.update({"camera_stopped", "camera_denied", "camera_obstructed", "excessive_darkness", "scene_change"})
        else:
            warning_events.update({"camera_obstructed", "excessive_darkness", "scene_change"})
    if detect_no and req_cam:
        warning_events.update({"face_missing", "prolonged_face_absence", "face_off_center"})
    if detect_multi and req_cam:
        warning_events.add("multiple_faces")
    if monitor_tab or browser_vis:
        warning_events.update({"tab_switch", "visibility_hidden", "window_blur"})
    if req_mic and req_cam:
        warning_events.add("microphone_denied")

    threshold = exam.warning_threshold if exam else 5
    max_tab_switches = max(1, int(getattr(exam, "max_tab_switches", 2) or 2)) if exam else 2
    review_flag_threshold = min(3, threshold)
    if et in warning_events:
        attempt.warning_count = (attempt.warning_count or 0) + 1
        if attempt.warning_count >= review_flag_threshold or et in (
            "multiple_faces",
            "multiple_session_detected",
            "prolonged_face_absence",
        ):
            attempt.flagged_for_review = True

    tab_switch_violation = monitor_tab and et in ("tab_switch", "visibility_hidden")
    is_final_warning = False
    exam_terminated = False
    auto_submitted = False
    termination_reason = getattr(attempt, "termination_reason", None)
    submission_receipt = None

    if tab_switch_violation:
        attempt.tab_switch_count = int(getattr(attempt, "tab_switch_count", 0) or 0) + 1
        if attempt.tab_switch_count == max_tab_switches - 1:
            is_final_warning = True
        elif attempt.tab_switch_count >= max_tab_switches:
            attempt.flagged_for_review = True
            termination_reason = (
                f"Exceeded maximum allowed tab switches ({attempt.tab_switch_count}/{max_tab_switches}). "
                "Your examination has ended and was automatically submitted."
            )
            attempt.termination_reason = termination_reason
            db.add(
                ExamMonitoringEvent(
                    attempt_id=attempt.id,
                    exam_id=attempt.exam_id,
                    student_id=student.id,
                    event_type="tab_switch_auto_submit",
                    details={"tab_switch_count": attempt.tab_switch_count, "max_tab_switches": max_tab_switches},
                    duration_seconds=0,
                )
            )
            _record_security_audit(
                db,
                event_type="tab_switch_auto_submit",
                actor_role="student",
                actor_id=student.id,
                exam_id=attempt.exam_id,
                details={
                    "attempt_id": attempt.id,
                    "tab_switch_count": attempt.tab_switch_count,
                    "max_tab_switches": max_tab_switches,
                    "reason": termination_reason,
                },
            )
            report = finalize_attempt_evaluation(db, attempt, exam, submission_status="auto_submitted")
            response.delete_cookie("bit_exam_session")
            exam_terminated = True
            auto_submitted = True
            submission_receipt = {
                "attempt_id": attempt.id,
                "exam_id": exam.id if exam else attempt.exam_id,
                "exam_title": exam.title if exam else "Examination",
                "course_name": exam.course_name if exam else "Python Programming",
                "student_name": student.full_name,
                "student_code": student.student_code,
                "status": attempt.status,
                "display_status": "Completed",
                "evaluation_status": "results_released" if (exam and exam.results_released) else "evaluated",
                "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else datetime.now(timezone.utc).isoformat(),
                "already_submitted": False,
                "results_released": bool(exam and exam.results_released),
                "termination_reason": termination_reason,
                "tab_switch_count": attempt.tab_switch_count,
                "max_tab_switches": max_tab_switches,
                "summary": {
                    "obtained_marks": report.obtained_marks,
                    "total_marks": report.total_marks,
                    "percentage": report.percentage,
                    "passed": report.passed,
                } if (exam and exam.results_released) else None,
            }

    if not exam_terminated:
        db.commit()

    w_count = int(attempt.warning_count or 0)
    t_count = int(getattr(attempt, "tab_switch_count", 0) or 0)
    return {
        "recorded": True,
        "warning_count": w_count,
        "warning_threshold": threshold,
        "tab_switch_count": t_count,
        "max_tab_switches": max_tab_switches,
        "is_final_warning": is_final_warning,
        "exam_terminated": exam_terminated,
        "auto_submitted": auto_submitted,
        "termination_reason": termination_reason,
        "submission_receipt": submission_receipt,
        "warning_level": 3 if (exam_terminated or is_final_warning or w_count >= review_flag_threshold) else (2 if w_count == 2 else (1 if w_count == 1 else 0)),
        "threshold_exceeded": w_count >= threshold or exam_terminated,
        "camera_status": attempt.camera_status,
        "face_status": attempt.face_status,
        "lighting_status": attempt.lighting_status,
        "fullscreen_active": attempt.fullscreen_active,
        "flagged_for_review": attempt.flagged_for_review,
    }


@router.post("/attempts/{attempt_id}/evidence")
def upload_proctoring_evidence(
    attempt_id: str,
    payload: EvidenceUploadRequest,
    x_exam_session_token: Optional[str] = Header(default=None),
    bit_exam_session: Optional[str] = Cookie(default=None),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    """Store an optional consented proctoring evidence snapshot ONLY when explicitly configured on the exam."""
    attempt = _get_student_attempt_or_404(db, attempt_id, student)
    if attempt.status != "in_progress":
        raise HTTPException(status_code=400, detail="Cannot capture evidence for an inactive attempt.")

    exam = db.query(Exam).filter(Exam.id == attempt.exam_id).first()
    if not exam or not bool(getattr(exam, "capture_evidence", False)):
        raise HTTPException(status_code=403, detail="Evidence capture is disabled for this examination.")
    if not bool(attempt.camera_consent_given):
        raise HTTPException(status_code=403, detail="Camera proctoring consent was not granted.")

    _check_session_token(db, attempt, student.id, x_exam_session_token, bit_exam_session)

    data_url = payload.image_data_url.strip()
    if not data_url.startswith("data:image/"):
        raise HTTPException(status_code=400, detail="Evidence must be a valid base64 data:image/* payload.")

    retention_days = max(1, min(365, int(getattr(exam, "evidence_retention_days", 30) or 30)))
    now = datetime.now(timezone.utc)
    evidence = ProctoringEvidence(
        attempt_id=attempt.id,
        exam_id=exam.id,
        student_id=student.id,
        event_type=payload.event_type,
        image_data_url=data_url,
        captured_at=now,
        expires_at=now + timedelta(days=retention_days),
    )
    db.add(evidence)
    db.commit()
    db.refresh(evidence)
    return {
        "id": evidence.id,
        "event_type": evidence.event_type,
        "captured_at": evidence.captured_at,
        "expires_at": evidence.expires_at,
    }


@router.post("/attempts/{attempt_id}/submit")
def submit_exam_attempt(
    attempt_id: str,
    response: Response,
    auto_submitted: bool = False,
    x_exam_session_token: Optional[str] = Header(default=None),
    bit_exam_session: Optional[str] = Cookie(default=None),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    attempt = _get_student_attempt_or_404(db, attempt_id, student)
    exam = db.query(Exam).filter(Exam.id == attempt.exam_id).first()
    now = datetime.now(timezone.utc)
    exp = compute_attempt_hard_expiry(attempt, exam)

    if attempt.status in ("submitted", "auto_submitted"):
        existing_rep = db.query(ResultReport).filter(ResultReport.attempt_id == attempt.id).first()
        response.delete_cookie("bit_exam_session")
        return {
            "attempt_id": attempt.id,
            "exam_id": exam.id,
            "exam_title": exam.title,
            "course_name": exam.course_name,
            "student_name": student.full_name,
            "student_code": student.student_code,
            "status": attempt.status,
            "display_status": "Completed",
            "evaluation_status": "results_released" if (exam.results_released and existing_rep) else ("evaluated" if existing_rep else "pending"),
            "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
            "already_submitted": True,
            "results_released": exam.results_released,
            "termination_reason": getattr(attempt, "termination_reason", None),
            "tab_switch_count": int(getattr(attempt, "tab_switch_count", 0) or 0),
            "max_tab_switches": int(getattr(exam, "max_tab_switches", 2) or 2),
            "summary": {
                "obtained_marks": existing_rep.obtained_marks,
                "total_marks": existing_rep.total_marks,
                "percentage": existing_rep.percentage,
                "passed": existing_rep.passed,
            } if exam.results_released and existing_rep else None,
        }

    _check_session_token(db, attempt, student.id, x_exam_session_token, bit_exam_session)

    if not auto_submitted and now > exp + timedelta(seconds=SUBMISSION_GRACE_SECONDS):
        finalize_attempt_evaluation(db, attempt, exam, submission_status="auto_submitted")
        response.delete_cookie("bit_exam_session")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Late submission rejected. Your exam was automatically submitted when the timer expired.",
        )

    sub_status = "auto_submitted" if auto_submitted else "submitted"
    report = finalize_attempt_evaluation(db, attempt, exam, submission_status=sub_status)
    response.delete_cookie("bit_exam_session")

    return {
        "attempt_id": attempt.id,
        "exam_id": exam.id,
        "exam_title": exam.title,
        "course_name": exam.course_name,
        "student_name": student.full_name,
        "student_code": student.student_code,
        "status": attempt.status,
        "display_status": "Completed",
        "evaluation_status": "results_released" if exam.results_released else "evaluated",
        "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else datetime.now(timezone.utc).isoformat(),
        "already_submitted": False,
        "results_released": exam.results_released,
        "termination_reason": getattr(attempt, "termination_reason", None),
        "tab_switch_count": int(getattr(attempt, "tab_switch_count", 0) or 0),
        "max_tab_switches": int(getattr(exam, "max_tab_switches", 2) or 2),
        "summary": {
            "obtained_marks": report.obtained_marks,
            "total_marks": report.total_marks,
            "percentage": report.percentage,
            "passed": report.passed,
        } if exam.results_released else None,
    }


@router.get("/attempts/{attempt_id}/submission")
def get_attempt_submission_receipt(
    attempt_id: str,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    """Fetch persisted submission confirmation details for an already-submitted attempt."""
    attempt = _get_student_attempt_or_404(db, attempt_id, student)
    if attempt.status not in ("submitted", "auto_submitted"):
        raise HTTPException(status_code=400, detail="Examination attempt has not been submitted yet.")
    exam = db.query(Exam).filter(Exam.id == attempt.exam_id).first()
    rep = db.query(ResultReport).filter(ResultReport.attempt_id == attempt.id).first()
    return {
        "attempt_id": attempt.id,
        "exam_id": exam.id if exam else attempt.exam_id,
        "exam_title": exam.title if exam else "Examination",
        "course_name": exam.course_name if exam else "Python Programming",
        "student_name": student.full_name,
        "student_code": student.student_code,
        "status": attempt.status,
        "display_status": "Completed",
        "evaluation_status": "results_released" if (exam and exam.results_released and rep) else ("evaluated" if rep else "pending"),
        "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
        "results_released": bool(exam and exam.results_released),
        "termination_reason": getattr(attempt, "termination_reason", None),
        "tab_switch_count": int(getattr(attempt, "tab_switch_count", 0) or 0),
        "max_tab_switches": int(getattr(exam, "max_tab_switches", 2) or 2) if exam else 2,
        "summary": {
            "obtained_marks": rep.obtained_marks,
            "total_marks": rep.total_marks,
            "percentage": rep.percentage,
            "passed": rep.passed,
        } if (exam and exam.results_released and rep) else None,
    }


@router.get("/results/{attempt_id}")
def get_student_result_detail(
    attempt_id: str,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    attempt = _get_student_attempt_or_404(db, attempt_id, student)
    exam = db.query(Exam).filter(Exam.id == attempt.exam_id).first()
    if not exam or not exam.results_released:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Results for this examination have not been released by the Admin yet.",
        )
    report = db.query(ResultReport).filter(ResultReport.attempt_id == attempt.id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Result report not generated yet.")
    return build_detailed_result_payload(
        db,
        report,
        exam,
        student,
        attempt=attempt,
        include_question_review=True,
    )


@router.get("/results/{attempt_id}/pdf")
def download_student_result_pdf(
    attempt_id: str,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    attempt = _get_student_attempt_or_404(db, attempt_id, student)
    exam = db.query(Exam).filter(Exam.id == attempt.exam_id).first()
    if not exam or not exam.results_released:
        raise HTTPException(status_code=403, detail="Results are not released yet.")
    report = db.query(ResultReport).filter(ResultReport.attempt_id == attempt.id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Result report not found.")
    inst = db.query(InstituteSettings).first()
    pdf_bytes = build_result_pdf(report, exam, student, institute_name=inst.institute_name if inst else "BrightInfoTech")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="BrightInfoTech_Result_{student.student_code}.pdf"'},
    )
