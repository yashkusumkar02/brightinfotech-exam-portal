"""Automatic idempotent exam reminder dispatcher (24h before, 1h before, and start notification)."""

from datetime import datetime, timedelta, timezone
from typing import Dict, List

from sqlalchemy.orm import Session

from app.email.mailer import send_exam_invitation
from app.models.models import Exam, ExamAccessCode, ExamAssignment, ExamReminder, InstituteSettings, Student
from app.security.auth import generate_access_code, hash_access_code


def send_exam_reminders_for_exam(
    db: Session,
    exam: Exam,
    reminder_type: str,
) -> Dict[str, int]:
    """Send non-duplicate reminders of `reminder_type` ('24h', '1h', 'start') to assigned students."""
    inst = db.query(InstituteSettings).first()
    institute_name = inst.institute_name if inst else "BrightInfoTech"
    assignments = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).all()

    sent_count = 0
    skipped_duplicate = 0
    failed_count = 0

    for asgn in assignments:
        already = (
            db.query(ExamReminder)
            .filter(
                ExamReminder.exam_id == exam.id,
                ExamReminder.student_id == asgn.student_id,
                ExamReminder.reminder_type == reminder_type,
            )
            .first()
        )
        if already:
            skipped_duplicate += 1
            continue

        student = db.query(Student).filter(Student.id == asgn.student_id, Student.is_active.is_(True)).first()
        if not student:
            continue

        # Generate a valid code if student doesn't have an unused one yet (never reuse/read hashes)
        code_rec = (
            db.query(ExamAccessCode)
            .filter(ExamAccessCode.exam_id == exam.id, ExamAccessCode.student_id == student.id)
            .first()
        )
        code_display = "Use your previously issued access code"
        if not code_rec:
            raw_code = generate_access_code()
            exp = datetime.combine(exam.exam_date, exam.end_time).replace(tzinfo=timezone.utc) + timedelta(hours=24)
            db.add(
                ExamAccessCode(
                    exam_id=exam.id,
                    student_id=student.id,
                    code_hash=hash_access_code(raw_code, exam.id, student.id),
                    expires_at=exp,
                )
            )
            db.flush()
            code_display = raw_code

        status, _err = send_exam_invitation(
            db,
            exam,
            student,
            code_display,
            institute_name=institute_name,
            invitation_type=f"reminder_{reminder_type}",
            force_resend=True,
        )
        db.add(ExamReminder(exam_id=exam.id, student_id=student.id, reminder_type=reminder_type))
        db.commit()

        if status == "sent":
            sent_count += 1
        elif status == "failed":
            failed_count += 1

    return {
        "sent": sent_count,
        "skipped_duplicate": skipped_duplicate,
        "failed": failed_count,
    }


def dispatch_due_exam_reminders(db: Session, now: datetime | None = None) -> List[Dict]:
    """Scan scheduled/live exams and dispatch due 24h, 1h, or start reminders idempotently."""
    current = now or datetime.now(timezone.utc)
    exams = db.query(Exam).filter(Exam.status.in_(["scheduled", "live"])).all()
    results: List[Dict] = []

    for exam in exams:
        start_dt = datetime.combine(exam.exam_date, exam.start_time).replace(tzinfo=timezone.utc)
        delta_minutes = (start_dt - current).total_seconds() / 60.0

        if exam.remind_24h and (23 * 60 <= delta_minutes <= 25 * 60):
            stats = send_exam_reminders_for_exam(db, exam, "24h")
            results.append({"exam_id": exam.id, "type": "24h", **stats})

        if exam.remind_1h and (0 < delta_minutes <= 65):
            stats = send_exam_reminders_for_exam(db, exam, "1h")
            results.append({"exam_id": exam.id, "type": "1h", **stats})

        if exam.remind_on_start and (exam.status == "live" or (-15 <= delta_minutes <= 5)):
            stats = send_exam_reminders_for_exam(db, exam, "start")
            results.append({"exam_id": exam.id, "type": "start", **stats})

    return results
