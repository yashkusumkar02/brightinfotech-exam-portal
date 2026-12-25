"""Shared IST examination schedule window and automatic closure lifecycle service."""

from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.exam_engine.evaluator import finalize_attempt_evaluation
from app.models.models import Exam, ExamAttempt, SecurityAuditLog

IST_TZ = ZoneInfo("Asia/Kolkata")
SUBMISSION_GRACE_SECONDS = 10


def current_ist_now() -> datetime:
    """Return current timezone-aware IST datetime."""
    return datetime.now(IST_TZ)


def ensure_aware_utc(dt: datetime) -> datetime:
    """Normalize a naive or tz-aware datetime to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_ist_window(exam: Exam) -> tuple[datetime, datetime, datetime]:
    """Compute IST window start, hard window end, and full-duration reference time."""
    window_start = datetime.combine(exam.exam_date, exam.start_time, tzinfo=IST_TZ)
    window_end = datetime.combine(exam.exam_date, exam.end_time, tzinfo=IST_TZ)
    if window_end <= window_start:
        window_end += timedelta(days=1)
    latest_start = window_end - timedelta(minutes=int(exam.duration_minutes or 1))
    return window_start, window_end, latest_start


def compute_attempt_hard_expiry(attempt: ExamAttempt, exam: Optional[Exam]) -> datetime:
    """Return the effective UTC expiry capped by the examination's hard IST end_time."""
    attempt_exp_utc = ensure_aware_utc(attempt.expires_at)
    if exam and exam.exam_date and exam.start_time and exam.end_time:
        _, window_end_ist, _ = compute_ist_window(exam)
        window_end_utc = window_end_ist.astimezone(timezone.utc)
        return min(attempt_exp_utc, window_end_utc)
    return attempt_exp_utc


def sync_expired_exams(
    db: Session,
    *,
    exam_id: Optional[str] = None,
    now_ist: Optional[datetime] = None,
) -> int:
    """Automatically close expired exams as 'completed' and auto-submit lingering open attempts.

    Safe and idempotent: runs cleanly on reads/starts and in background ticks.
    """
    ist_now = now_ist or current_ist_now()
    query = db.query(Exam).filter(
        Exam.is_archived.is_(False),
        Exam.status.in_(("published", "scheduled", "active", "live")),
    )
    if exam_id:
        query = query.filter(Exam.id == exam_id)

    candidates = query.all()
    if not candidates:
        return 0

    closed_count = 0
    for exam in candidates:
        if not (exam.exam_date and exam.start_time and exam.end_time):
            continue
        _, window_end_ist, _ = compute_ist_window(exam)
        # Allow SUBMISSION_GRACE_SECONDS for in-flight browser auto-submits when open attempts exist,
        # OR close immediately once window_end has passed if no attempts are active.
        in_progress_attempts = (
            db.query(ExamAttempt)
            .filter(ExamAttempt.exam_id == exam.id, ExamAttempt.status == "in_progress")
            .all()
        )
        if ist_now <= window_end_ist:
            continue
        if in_progress_attempts and ist_now <= window_end_ist + timedelta(seconds=SUBMISSION_GRACE_SECONDS):
            # Give active clients up to 10s grace to flush their final auto-submit payload cleanly
            continue

        auto_submitted_cnt = 0
        for att in in_progress_attempts:
            finalize_attempt_evaluation(db, att, exam, submission_status="auto_submitted")
            auto_submitted_cnt += 1

        previous_status = exam.status
        exam.status = "completed"
        db.add(
            SecurityAuditLog(
                event_type="exam_auto_completed",
                actor_role="system",
                exam_id=exam.id,
                target_type="exam",
                target_id=exam.id,
                details={
                    "previous_status": previous_status,
                    "closed_at_ist": ist_now.isoformat(),
                    "scheduled_end_ist": window_end_ist.isoformat(),
                    "auto_submitted_attempts": auto_submitted_cnt,
                },
            )
        )
        closed_count += 1

    if closed_count > 0:
        db.commit()

    return closed_count
