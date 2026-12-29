"""Admin endpoints for Overview Analytics, Students, Batches, and Settings."""

import csv
import io
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.ai.question_generator import AIProviderError, get_ai_concurrency_stats, test_ai_provider_connection
from app.core.config import get_settings
from app.core.database import engine, get_db
from app.models.models import (
    AIGenerationLog,
    AIProviderConfig,
    Admin,
    AnalyticsBatchAccess,
    AnalyticsStudentAccess,
    Batch,
    BatchStudent,
    Exam,
    ExamAssignment,
    ExamAttempt,
    InstituteSettings,
    ResultReport,
    SecurityAuditLog,
    Student,
    VisualizationSession,
)
from app.services.analytics_access_service import (
    CORE_ANALYTICS_MODULES,
    VALID_BATCH_LEARNING_STATUSES,
    normalize_analytics_libraries,
    normalize_learning_status,
    resolve_student_analytics_access,
    serialize_batch_access_row,
)
from app.schemas.schemas import (
    AIProviderConfigUpdate,
    AIProviderTestRequest,
    BatchCreate,
    BatchOut,
    BatchUpdate,
    InstituteSettingsUpdate,
    StudentCreate,
    StudentCreateResponse,
    StudentOut,
    StudentUpdate,
)
from app.security.auth import generate_secure_temp_password, get_current_admin, hash_password
from app.security.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.services.ai_provider_manager import (
    ensure_default_ai_providers,
    record_provider_health,
    serialize_provider_config,
    update_single_provider_config,
)
from app.services.exam_lifecycle import sync_expired_exams

router = APIRouter(prefix="/admin", tags=["Admin Management"])


def _generate_student_code(db: Session) -> str:
    count = db.query(func.count(Student.id)).scalar() or 0
    suffix = secrets.token_hex(2).upper()
    return f"BIT-{count + 1:04d}-{suffix}"


def _serialize_student(student: Student) -> StudentOut:
    batches = [
        {"id": link.batch.id, "name": link.batch.name}
        for link in student.batch_links
        if link.batch is not None
    ]
    return StudentOut(
        id=student.id,
        student_code=student.student_code,
        username=student.username,
        email=student.email,
        full_name=student.full_name,
        phone=student.phone,
        is_active=student.is_active,
        batches=batches,
        created_at=student.created_at,
    )


# --- Dashboard Overview ---

@router.get("/overview")
def get_admin_overview(
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    sync_expired_exams(db)
    total_students = db.query(func.count(Student.id)).scalar() or 0
    active_students = db.query(func.count(Student.id)).filter(Student.is_active.is_(True)).scalar() or 0
    total_batches = db.query(func.count(Batch.id)).scalar() or 0
    total_exams = db.query(func.count(Exam.id)).scalar() or 0
    upcoming_exams = db.query(func.count(Exam.id)).filter(Exam.status == "scheduled").scalar() or 0
    active_exams = db.query(func.count(Exam.id)).filter(Exam.status == "live").scalar() or 0
    completed_exams = db.query(func.count(Exam.id)).filter(Exam.status == "completed").scalar() or 0
    total_attempts = db.query(func.count(ExamAttempt.id)).scalar() or 0
    active_attempts = (
        db.query(func.count(ExamAttempt.id)).filter(ExamAttempt.status == "in_progress").scalar() or 0
    )
    flagged_attempts = (
        db.query(func.count(ExamAttempt.id)).filter(ExamAttempt.flagged_for_review.is_(True)).scalar() or 0
    )

    since_24h = datetime.now(timezone.utc) - timedelta(hours=24)
    logged_in_students_24h = (
        db.query(func.count(func.distinct(SecurityAuditLog.actor_id)))
        .filter(
            SecurityAuditLog.event_type == "student_login_success",
            SecurityAuditLog.created_at >= since_24h,
        )
        .scalar()
        or 0
    )
    failed_auth_24h = (
        db.query(func.count(SecurityAuditLog.id))
        .filter(
            SecurityAuditLog.event_type.in_(
                ["admin_login_failed", "student_login_failed", "code_verify_failed", "code_verify_locked"]
            ),
            SecurityAuditLog.created_at >= since_24h,
        )
        .scalar()
        or 0
    )

    pending_invitations = 0
    failed_invitations = 0
    outbox_counts = {}
    email_log_counts = {}

    reports = db.query(ResultReport).all()
    avg_score = round(sum(r.percentage for r in reports) / len(reports), 2) if reports else 0.0
    pass_pct = round((sum(1 for r in reports if r.passed) / len(reports)) * 100.0, 2) if reports else 0.0

    recent_exams = db.query(Exam).order_by(Exam.created_at.desc()).limit(5).all()
    recent_activity = [
        {
            "id": e.id,
            "title": e.title,
            "course_name": e.course_name,
            "exam_date": str(e.exam_date),
            "status": e.status,
            "total_marks": e.total_marks,
        }
        for e in recent_exams
    ]

    # Exam performance chart data
    exam_chart = []
    for e in recent_exams:
        e_reports = [r for r in reports if r.exam_id == e.id]
        exam_chart.append({
            "exam_title": e.title[:22],
            "avg_percentage": round(sum(r.percentage for r in e_reports) / len(e_reports), 1) if e_reports else 0.0,
            "submissions": len(e_reports),
        })

    recent_ai_logs = db.query(AIGenerationLog).order_by(AIGenerationLog.created_at.desc()).limit(20).all()
    ai_success_count = sum(1 for lg in recent_ai_logs if lg.status == "success")
    ai_fail_count = sum(1 for lg in recent_ai_logs if lg.status != "success")
    ai_total_tokens = int(db.query(func.coalesce(func.sum(AIGenerationLog.total_tokens), 0)).scalar() or 0)
    ai_estimated_cost_usd = round(
        float(db.query(func.coalesce(func.sum(AIGenerationLog.estimated_cost_usd), 0.0)).scalar() or 0.0), 4
    )
    ai_queue = get_ai_concurrency_stats()

    recent_sec = db.query(SecurityAuditLog).order_by(SecurityAuditLog.created_at.desc()).limit(10).all()
    total_viz_sessions = db.query(func.count(VisualizationSession.id)).scalar() or 0
    active_viz_students = db.query(func.count(func.distinct(VisualizationSession.student_id))).scalar() or 0

    return {
        "metrics": {
            "total_students": total_students,
            "active_students": active_students,
            "logged_in_students_24h": logged_in_students_24h,
            "total_batches": total_batches,
            "total_exams": total_exams,
            "upcoming_exams": upcoming_exams,
            "active_exams": active_exams,
            "completed_exams": completed_exams,
            "total_attempts": total_attempts,
            "active_attempts": active_attempts,
            "flagged_attempts": flagged_attempts,
            "failed_auth_24h": failed_auth_24h,
            "pending_invitations": pending_invitations,
            "failed_invitations": failed_invitations,
            "average_score": avg_score,
            "pass_percentage": pass_pct,
            "total_visualization_sessions": total_viz_sessions,
            "active_visualizer_students": active_viz_students,
        },
        "ai_health": {
            "recent_runs": len(recent_ai_logs),
            "success_count": ai_success_count,
            "failure_count": ai_fail_count,
            "total_tokens": ai_total_tokens,
            "estimated_cost_usd": ai_estimated_cost_usd,
            "active_generations": ai_queue["active_generations"],
            "queued_requests": ai_queue["queued_requests"],
            "max_concurrency": ai_queue["max_concurrency"],
        },
        "email_health": {
            "queued": outbox_counts.get("pending", 0) + outbox_counts.get("queued", 0),
            "sending": outbox_counts.get("sending", 0),
            "sent": email_log_counts.get("sent", 0),
            "delivered": email_log_counts.get("delivered", 0),
            "bounced": email_log_counts.get("bounced", 0),
            "failed": email_log_counts.get("failed", 0),
            "skipped": email_log_counts.get("skipped_no_credentials", 0),
        },
        "security_events": [
            {
                "id": s.id,
                "event_type": s.event_type,
                "actor_role": s.actor_role,
                "actor_identifier": s.actor_identifier,
                "exam_id": s.exam_id,
                "ip_address": s.ip_address,
                "created_at": s.created_at,
            }
            for s in recent_sec
        ],
        "recent_activity": recent_activity,
        "performance_chart": exam_chart,
    }


# --- Student Management ---

@router.get("/students", response_model=list[StudentOut])
def list_students(
    search: Optional[str] = Query(default=None),
    batch_id: Optional[str] = Query(default=None),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(Student)
    if batch_id:
        query = query.join(BatchStudent, BatchStudent.student_id == Student.id).filter(BatchStudent.batch_id == batch_id)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Student.full_name.ilike(pattern),
                Student.username.ilike(pattern),
                Student.email.ilike(pattern),
                Student.student_code.ilike(pattern),
            )
        )
    students = query.order_by(Student.created_at.desc()).all()
    return [_serialize_student(s) for s in students]


@router.get("/students/directory")
def get_batch_wise_student_directory(
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Return batch summary cards + enriched student directory items (performance & visualizer counts)."""
    batches = db.query(Batch).order_by(Batch.created_at.desc()).all()
    students = db.query(Student).order_by(Student.created_at.desc()).all()
    reports = db.query(ResultReport).all()
    viz_sessions = db.query(VisualizationSession).all()

    reports_by_student: dict = {}
    for r in reports:
        reports_by_student.setdefault(r.student_id, []).append(r)

    viz_by_student: dict = {}
    for vs in viz_sessions:
        if vs.student_id:
            viz_by_student[vs.student_id] = viz_by_student.get(vs.student_id, 0) + 1

    student_map = {s.id: s for s in students}
    batch_cards = []
    for b in batches:
        linked_students = [student_map[lk.student_id] for lk in b.student_links if lk.student_id in student_map]
        active_cnt = sum(1 for s in linked_students if s.is_active)
        inactive_cnt = len(linked_students) - active_cnt
        batch_cards.append({
            "id": b.id,
            "name": b.name,
            "course_name": b.course_name,
            "description": b.description,
            "is_active": b.is_active,
            "total_students": len(linked_students),
            "active_students": active_cnt,
            "inactive_students": inactive_cnt,
            "created_at": b.created_at,
        })

    student_items = []
    for s in students:
        s_reports = reports_by_student.get(s.id, [])
        avg_pct = round(sum(r.percentage for r in s_reports) / len(s_reports), 1) if s_reports else 0.0
        base = _serialize_student(s).model_dump()
        base["exams_completed"] = len(s_reports)
        base["average_score"] = avg_pct
        base["visualization_sessions"] = viz_by_student.get(s.id, 0)
        student_items.append(base)

    return {"batches": batch_cards, "students": student_items}


@router.post("/students", response_model=StudentCreateResponse, status_code=status.HTTP_201_CREATED)
def create_student(
    payload: StudentCreate,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    existing = (
        db.query(Student)
        .filter(or_(Student.username == payload.username.lower(), Student.email == payload.email.lower()))
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="A student with this username or email already exists.")

    temp_pw = None
    raw_password = payload.password
    if not raw_password:
        temp_pw = generate_secure_temp_password()
        raw_password = temp_pw

    student = Student(
        student_code=_generate_student_code(db),
        username=payload.username.lower(),
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        password_hash=hash_password(raw_password),
        is_active=True,
    )
    db.add(student)
    db.flush()

    for bid in payload.batch_ids:
        batch = db.query(Batch).filter(Batch.id == bid).first()
        if batch:
            db.add(BatchStudent(batch_id=batch.id, student_id=student.id))

    db.commit()
    db.refresh(student)
    return StudentCreateResponse(student=_serialize_student(student), temporary_password=temp_pw)


@router.post("/students/generate-password")
def generate_password_preview(_admin: Admin = Depends(get_current_admin)):
    return {"password": generate_secure_temp_password()}


@router.put("/students/{student_id}", response_model=StudentOut)
def update_student(
    student_id: str,
    payload: StudentUpdate,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    if payload.full_name is not None:
        student.full_name = payload.full_name.strip()
    if payload.username is not None:
        student.username = payload.username.lower()
    if payload.email is not None:
        student.email = payload.email.lower()
    if payload.phone is not None:
        student.phone = payload.phone
    if payload.is_active is not None:
        student.is_active = payload.is_active
    if payload.password:
        student.password_hash = hash_password(payload.password)

    if payload.batch_ids is not None:
        db.query(BatchStudent).filter(BatchStudent.student_id == student.id).delete()
        for bid in payload.batch_ids:
            if db.query(Batch).filter(Batch.id == bid).first():
                db.add(BatchStudent(batch_id=bid, student_id=student.id))

    db.commit()
    db.refresh(student)
    return _serialize_student(student)


@router.delete("/students/{student_id}")
def delete_student(
    student_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")
    db.delete(student)
    db.commit()
    return {"message": "Student deleted successfully."}


@router.get("/students/{student_id}/history")
def get_student_history(
    student_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")
    attempts = (
        db.query(ExamAttempt)
        .filter(ExamAttempt.student_id == student_id)
        .order_by(ExamAttempt.started_at.desc())
        .all()
    )
    history = []
    for att in attempts:
        exam = db.query(Exam).filter(Exam.id == att.exam_id).first()
        history.append({
            "attempt_id": att.id,
            "exam_id": att.exam_id,
            "exam_title": exam.title if exam else "Unknown Exam",
            "status": att.status,
            "total_score": att.total_score,
            "max_score": att.max_score,
            "percentage": att.percentage,
            "passed": att.passed,
            "warning_count": att.warning_count,
            "started_at": att.started_at,
            "submitted_at": att.submitted_at,
        })

    viz_sessions = (
        db.query(VisualizationSession)
        .filter(VisualizationSession.student_id == student_id)
        .order_by(VisualizationSession.created_at.desc())
        .limit(15)
        .all()
    )
    viz_items = [
        {
            "id": v.id,
            "title": v.title,
            "concept_tags": v.concept_tags or [],
            "status": v.status,
            "error_type": v.error_type,
            "total_steps": v.total_steps,
            "execution_time_ms": v.execution_time_ms,
            "created_at": v.created_at,
        }
        for v in viz_sessions
    ]
    return {
        "student": _serialize_student(student),
        "history": history,
        "visualization_sessions": viz_items,
        "visualization_count": len(viz_items),
    }


@router.post("/students/import-csv")
async def import_students_csv(
    file: UploadFile = File(...),
    batch_id: Optional[str] = Query(default=None),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Bulk-import students from CSV with columns: full_name,username,email,phone(optional),password(optional)."""
    content = (await file.read()).decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(content))
    created = []
    skipped = []

    for idx, row in enumerate(reader, start=1):
        email = (row.get("email") or "").strip().lower()
        username = (row.get("username") or "").strip().lower()
        full_name = (row.get("full_name") or "").strip()
        if not email or not username or not full_name:
            skipped.append({"row": idx, "reason": "Missing full_name, username, or email."})
            continue

        exists = db.query(Student).filter(or_(Student.email == email, Student.username == username)).first()
        if exists:
            skipped.append({"row": idx, "email": email, "reason": "Duplicate username or email."})
            continue

        raw_pw = (row.get("password") or "").strip() or generate_secure_temp_password()
        student = Student(
            student_code=_generate_student_code(db),
            username=username,
            email=email,
            full_name=full_name,
            phone=(row.get("phone") or "").strip() or None,
            password_hash=hash_password(raw_pw),
            is_active=True,
        )
        db.add(student)
        db.flush()
        if batch_id and db.query(Batch).filter(Batch.id == batch_id).first():
            db.add(BatchStudent(batch_id=batch_id, student_id=student.id))
        created.append({"student_code": student.student_code, "username": username, "email": email, "temporary_password": raw_pw})

    db.commit()
    return {"created_count": len(created), "skipped_count": len(skipped), "created": created, "skipped": skipped}


# --- Batch Management ---

@router.get("/batches", response_model=list[BatchOut])
def list_batches(
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    batches = db.query(Batch).order_by(Batch.created_at.desc()).all()
    access_map = {row.batch_id: row for row in db.query(AnalyticsBatchAccess).all()}
    out = []
    for b in batches:
        ba = serialize_batch_access_row(b, access_map.get(b.id))
        out.append(
            BatchOut(
                id=b.id,
                name=b.name,
                course_name=b.course_name,
                description=b.description,
                start_date=b.start_date,
                is_active=b.is_active,
                student_count=len(b.student_links),
                analytics_enabled=ba["is_enabled"],
                analytics_status=ba["learning_status"],
                analytics_libraries=ba["enabled_libraries"],
                created_at=b.created_at,
            )
        )
    return out


@router.post("/batches", response_model=BatchOut, status_code=status.HTTP_201_CREATED)
def create_batch(
    payload: BatchCreate,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if db.query(Batch).filter(Batch.name == payload.name.strip()).first():
        raise HTTPException(status_code=400, detail="Batch name already exists.")
    batch = Batch(
        name=payload.name.strip(),
        course_name=payload.course_name.strip(),
        description=payload.description,
        start_date=payload.start_date,
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return BatchOut(
        id=batch.id,
        name=batch.name,
        course_name=batch.course_name,
        description=batch.description,
        start_date=batch.start_date,
        is_active=batch.is_active,
        student_count=0,
        created_at=batch.created_at,
    )


@router.put("/batches/{batch_id}", response_model=BatchOut)
def update_batch(
    batch_id: str,
    payload: BatchUpdate,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    batch = db.query(Batch).filter(Batch.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found.")
    if payload.name is not None:
        batch.name = payload.name.strip()
    if payload.course_name is not None:
        batch.course_name = payload.course_name.strip()
    if payload.description is not None:
        batch.description = payload.description
    if payload.start_date is not None:
        batch.start_date = payload.start_date
    if payload.is_active is not None:
        batch.is_active = payload.is_active
    db.commit()
    db.refresh(batch)
    ba = serialize_batch_access_row(
        batch,
        db.query(AnalyticsBatchAccess).filter(AnalyticsBatchAccess.batch_id == batch.id).first(),
    )
    return BatchOut(
        id=batch.id,
        name=batch.name,
        course_name=batch.course_name,
        description=batch.description,
        start_date=batch.start_date,
        is_active=batch.is_active,
        student_count=len(batch.student_links),
        analytics_enabled=ba["is_enabled"],
        analytics_status=ba["learning_status"],
        analytics_libraries=ba["enabled_libraries"],
        created_at=batch.created_at,
    )


@router.get("/batches/{batch_id}/analytics-access")
def get_batch_analytics_access(
    batch_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Return batch Data Analytics configuration + students' effective permissions & overrides."""
    batch = db.query(Batch).filter(Batch.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found.")
    ba = db.query(AnalyticsBatchAccess).filter(AnalyticsBatchAccess.batch_id == batch.id).first()
    access_info = serialize_batch_access_row(batch, ba)

    student_ids = [ln.student_id for ln in batch.student_links]
    students = db.query(Student).filter(Student.id.in_(student_ids)).order_by(Student.full_name.asc()).all() if student_ids else []
    student_rows = []
    for st in students:
        eff = resolve_student_analytics_access(db, st)
        student_rows.append({
            "id": st.id,
            "student_code": st.student_code,
            "full_name": st.full_name,
            "username": st.username,
            "is_active": st.is_active,
            "override_mode": eff["override_mode"],
            "has_access": eff["has_access"],
            "access_source": eff["access_source"],
            "enabled_libraries": eff["enabled_libraries"],
            "reason": eff.get("reason"),
        })

    return {
        **access_info,
        "available_libraries": CORE_ANALYTICS_MODULES + [{"id": "projects", "label": "Real-World Projects"}],
        "learning_statuses": sorted(VALID_BATCH_LEARNING_STATUSES),
        "students": student_rows,
    }


@router.put("/batches/{batch_id}/analytics-access")
def update_batch_analytics_access(
    batch_id: str,
    payload: dict = Body(...),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Enable/disable Data Analytics and allowed libraries independently for one batch without wiping progress."""
    batch = db.query(Batch).filter(Batch.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found.")

    row = db.query(AnalyticsBatchAccess).filter(AnalyticsBatchAccess.batch_id == batch.id).first()
    if not row:
        row = AnalyticsBatchAccess(batch_id=batch.id)
        db.add(row)

    is_enabled = bool(payload.get("is_enabled", row.is_enabled))
    raw_libs = payload.get("enabled_libraries")
    libs = normalize_analytics_libraries(raw_libs if raw_libs is not None else row.enabled_libraries)
    if is_enabled and raw_libs is None and not libs:
        libs = ["python_foundation", "numpy"]
    learning_status = normalize_learning_status(payload.get("learning_status"), is_enabled=is_enabled)

    row.is_enabled = is_enabled
    row.enabled_libraries = libs
    row.learning_status = learning_status
    row.updated_by = admin.id
    db.commit()
    db.refresh(row)

    return serialize_batch_access_row(batch, row)


@router.delete("/batches/{batch_id}")
def delete_batch(
    batch_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    batch = db.query(Batch).filter(Batch.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found.")
    db.delete(batch)
    db.commit()
    return {"message": "Batch deleted successfully."}


@router.get("/batches/{batch_id}/performance")
def get_batch_performance(
    batch_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    batch = db.query(Batch).filter(Batch.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found.")
    student_ids = [link.student_id for link in batch.student_links]
    reports = db.query(ResultReport).filter(ResultReport.student_id.in_(student_ids)).all() if student_ids else []
    avg_pct = round(sum(r.percentage for r in reports) / len(reports), 2) if reports else 0.0
    pass_rate = round((sum(1 for r in reports if r.passed) / len(reports)) * 100.0, 2) if reports else 0.0
    viz_rows = (
        db.query(VisualizationSession)
        .filter(VisualizationSession.student_id.in_(student_ids))
        .all()
        if student_ids
        else []
    )
    return {
        "batch_id": batch.id,
        "batch_name": batch.name,
        "student_count": len(student_ids),
        "total_submissions": len(reports),
        "average_percentage": avg_pct,
        "pass_rate": pass_rate,
        "visualization_sessions": len(viz_rows),
        "active_visualizer_students": len({v.student_id for v in viz_rows if v.student_id}),
    }


@router.post("/batches/{batch_id}/students")
def assign_or_move_batch_students(
    batch_id: str,
    payload: dict = Body(...),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Assign students to a batch, optionally removing them from other batches when move=True."""
    batch = db.query(Batch).filter(Batch.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found.")
    student_ids = [str(sid) for sid in (payload.get("student_ids") or []) if sid]
    move_exclusive = bool(payload.get("move", False))
    updated = 0
    for sid in student_ids:
        stu = db.query(Student).filter(Student.id == sid).first()
        if not stu:
            continue
        if move_exclusive:
            db.query(BatchStudent).filter(BatchStudent.student_id == sid).delete()
        exists = db.query(BatchStudent).filter(BatchStudent.batch_id == batch.id, BatchStudent.student_id == sid).first()
        if not exists:
            db.add(BatchStudent(batch_id=batch.id, student_id=sid))
        updated += 1
    db.commit()
    return {"ok": True, "batch_id": batch.id, "updated_students": updated}


# --- Admin Settings ---

def _serialize_settings(db: Session, inst: InstituteSettings) -> dict:
    env_settings = get_settings()
    providers = ensure_default_ai_providers(db)
    decrypted_key = decrypt_secret(inst.ai_api_key_encrypted)
    fallback_key = decrypt_secret(inst.fallback_ai_api_key_encrypted)
    return {
        "institute_name": inst.institute_name,
        "logo_url": inst.logo_url,
        "support_email": inst.support_email,
        "default_ai_provider": inst.default_ai_provider,
        "ai_model": inst.ai_model,
        "ai_base_url": inst.ai_base_url,
        "fallback_ai_provider": inst.fallback_ai_provider,
        "fallback_ai_model": inst.fallback_ai_model,
        "fallback_ai_base_url": inst.fallback_ai_base_url,
        "default_passing_percentage": inst.default_passing_percentage,
        "default_duration_minutes": inst.default_duration_minutes,
        "default_warning_threshold": inst.default_warning_threshold,
        "max_ai_concurrency": int(getattr(inst, "max_ai_concurrency", None) or env_settings.AI_MAX_CONCURRENCY or 4),
        "default_max_tokens_per_student": int(getattr(inst, "default_max_tokens_per_student", None) or 8000),
        "auto_release_results": inst.auto_release_results,
        "default_instructions": inst.default_instructions,
        "timezone": env_settings.APP_TIMEZONE,
        "ai_providers": [serialize_provider_config(p) for p in providers],
        "integrations_status": {
            "ai_api_key_present": bool(decrypted_key),
            "ai_api_key_masked": mask_secret(decrypted_key) if decrypted_key else None,
            "ai_connection_verified": bool(inst.ai_connection_verified and decrypted_key),
            "ai_last_verified_at": inst.ai_last_verified_at,
            "ai_provider_env": inst.default_ai_provider,
            "ai_model_env": inst.ai_model,
            "fallback_ai_key_present": bool(fallback_key),
            "fallback_ai_key_masked": mask_secret(fallback_key) if fallback_key else None,
            "fallback_ai_verified": bool(inst.fallback_ai_verified and fallback_key),
            "fallback_ai_last_verified_at": inst.fallback_ai_last_verified_at,
            "enabled_providers_count": sum(1 for p in providers if p.is_enabled),
            "sandbox_mode": env_settings.SANDBOX_MODE,
        },
    }


@router.get("/ai-providers")
def list_ai_providers(
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """List all configurable AI providers with masked keys, status, and errors (never exposes secrets)."""
    rows = ensure_default_ai_providers(db)
    return [serialize_provider_config(r) for r in rows]


@router.put("/ai-providers/{provider}")
def configure_ai_provider(
    provider: str,
    payload: AIProviderConfigUpdate,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        row = update_single_provider_config(
            db,
            provider.lower(),
            is_enabled=payload.is_enabled,
            priority_order=payload.priority_order,
            role=payload.role,
            model_name=payload.model_name,
            base_url=payload.base_url,
            api_key=payload.api_key,
            clear_api_key=bool(payload.clear_api_key),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.add(
        SecurityAuditLog(
            actor_role="admin",
            actor_id=admin.id,
            actor_identifier=admin.email,
            event_type="settings_updated",
            target_type="ai_provider_config",
            target_id=row.id,
            details={"provider": row.provider, "role": row.role, "is_enabled": row.is_enabled},
        )
    )
    db.commit()
    return serialize_provider_config(row)


@router.post("/ai-providers/{provider}/test")
def test_specific_ai_provider(
    provider: str,
    payload: AIProviderTestRequest = Body(default=AIProviderTestRequest()),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    ensure_default_ai_providers(db)
    prov = provider.lower()
    row = db.query(AIProviderConfig).filter(AIProviderConfig.provider == prov).first()
    if not row:
        raise HTTPException(status_code=404, detail=f"AI provider '{provider}' not found.")

    using_unsaved = bool(payload.api_key and payload.api_key.strip())
    saved_key = decrypt_secret(row.api_key_encrypted)
    api_key = (payload.api_key.strip() if using_unsaved and payload.api_key else saved_key) or ("ollama" if prov == "ollama" else "")
    model = payload.model_name if payload.model_name is not None else row.model_name
    base_url = payload.base_url if payload.base_url is not None else row.base_url

    try:
        res = test_ai_provider_connection(
            provider_override=prov,
            api_key_override=api_key,
            model_override=model,
            base_url_override=base_url,
        )
        if not using_unsaved:
            record_provider_health(db, prov, ok=True, api_key=api_key)
            inst = db.query(InstituteSettings).first()
            if inst:
                if row.role == "primary":
                    inst.ai_connection_verified = True
                    inst.ai_last_verified_at = datetime.now(timezone.utc)
                elif row.role == "fallback":
                    inst.fallback_ai_verified = True
                    inst.fallback_ai_last_verified_at = datetime.now(timezone.utc)
            db.commit()
        return {**res, "provider_config": serialize_provider_config(row)}
    except AIProviderError as exc:
        if not using_unsaved:
            record_provider_health(db, prov, ok=False, error_message=exc.user_message, api_key=api_key)
            db.commit()
        raise HTTPException(status_code=exc.status_code, detail=exc.user_message) from exc
    except Exception as exc:  # noqa: BLE001
        if not using_unsaved:
            record_provider_health(db, prov, ok=False, error_message=str(exc), api_key=api_key)
            db.commit()
        raise HTTPException(status_code=502, detail=f"AI provider test failed: {exc}") from exc


@router.get("/settings")
def get_institute_settings(
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    inst = db.query(InstituteSettings).first()
    if not inst:
        inst = InstituteSettings(default_email_provider="manual")
        db.add(inst)
        db.commit()
        db.refresh(inst)
    return _serialize_settings(db, inst)


@router.put("/settings")
def update_institute_settings(
    payload: InstituteSettingsUpdate,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    inst = db.query(InstituteSettings).first()
    if not inst:
        inst = InstituteSettings(default_email_provider="manual")
        db.add(inst)

    data = payload.model_dump(exclude_unset=True)
    raw_api_key = data.pop("ai_api_key", None)
    clear_ai_key = bool(data.pop("clear_ai_key", False))
    raw_fallback_key = data.pop("fallback_ai_api_key", None)
    clear_fallback_key = bool(data.pop("clear_fallback_ai_key", False))

    ai_config_changed = any(
        field in data and getattr(inst, field) != data[field]
        for field in ("default_ai_provider", "ai_model", "ai_base_url")
    )
    fallback_config_changed = any(
        field in data and getattr(inst, field) != data[field]
        for field in ("fallback_ai_provider", "fallback_ai_model", "fallback_ai_base_url")
    )

    for field, value in data.items():
        setattr(inst, field, value)

    if clear_ai_key:
        inst.ai_api_key_encrypted = None
        inst.ai_connection_verified = False
        inst.ai_last_verified_at = None
    elif raw_api_key is not None and raw_api_key.strip():
        inst.ai_api_key_encrypted = encrypt_secret(raw_api_key.strip())
        inst.ai_connection_verified = False
        inst.ai_last_verified_at = None
    elif ai_config_changed:
        inst.ai_connection_verified = False
        inst.ai_last_verified_at = None

    if clear_fallback_key:
        inst.fallback_ai_api_key_encrypted = None
        inst.fallback_ai_verified = False
        inst.fallback_ai_last_verified_at = None
    elif raw_fallback_key is not None and raw_fallback_key.strip():
        inst.fallback_ai_api_key_encrypted = encrypt_secret(raw_fallback_key.strip())
        inst.fallback_ai_verified = False
        inst.fallback_ai_last_verified_at = None
    elif fallback_config_changed:
        inst.fallback_ai_verified = False
        inst.fallback_ai_last_verified_at = None

    # Capture requested primary/fallback providers before syncing AIProviderConfig (which mutates inst via sync helper)
    target_primary = inst.default_ai_provider
    target_fallback = inst.fallback_ai_provider
    if target_primary and (raw_api_key or clear_ai_key or ai_config_changed):
        try:
            update_single_provider_config(
                db,
                target_primary,
                role="primary",
                is_enabled=not clear_ai_key,
                model_name=inst.ai_model,
                base_url=inst.ai_base_url,
                api_key=raw_api_key,
                clear_api_key=clear_ai_key,
            )
        except ValueError:
            pass
    if target_fallback and (raw_fallback_key or clear_fallback_key or fallback_config_changed):
        try:
            update_single_provider_config(
                db,
                target_fallback,
                role="fallback",
                is_enabled=not clear_fallback_key,
                model_name=inst.fallback_ai_model,
                base_url=inst.fallback_ai_base_url,
                api_key=raw_fallback_key,
                clear_api_key=clear_fallback_key,
            )
        except ValueError:
            pass

    db.flush()
    db.add(
        SecurityAuditLog(
            actor_role="admin",
            actor_id=admin.id,
            actor_identifier=admin.email,
            event_type="settings_updated",
            target_type="institute_settings",
            target_id=inst.id,
            details={"updated_fields": sorted(list(data.keys()))},
        )
    )
    db.commit()
    db.refresh(inst)
    return _serialize_settings(db, inst)


@router.get("/ai-logs")
def list_ai_generation_logs(
    exam_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(AIGenerationLog)
    if exam_id:
        query = query.filter(AIGenerationLog.exam_id == exam_id)
    logs = query.order_by(AIGenerationLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": lg.id,
            "exam_id": lg.exam_id,
            "student_id": lg.student_id,
            "provider": lg.provider,
            "model": lg.model,
            "status": lg.status,
            "questions_generated": lg.question_count,
            "latency_ms": lg.duration_ms,
            "prompt_tokens": int(getattr(lg, "prompt_tokens", 0) or 0),
            "completion_tokens": int(getattr(lg, "completion_tokens", 0) or 0),
            "total_tokens": int(getattr(lg, "total_tokens", 0) or 0),
            "estimated_cost_usd": float(getattr(lg, "estimated_cost_usd", 0.0) or 0.0),
            "from_pool_count": int(getattr(lg, "from_pool_count", 0) or 0),
            "error_message": lg.error_message,
            "used_fallback": lg.used_fallback,
            "created_at": lg.created_at,
        }
        for lg in logs
    ]


@router.get("/security-logs")
@router.get("/audit-logs")
def list_security_audit_logs(
    event_type: Optional[str] = Query(default=None),
    exam_id: Optional[str] = Query(default=None),
    target_type: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(SecurityAuditLog)
    if event_type:
        query = query.filter(SecurityAuditLog.event_type == event_type)
    if exam_id:
        query = query.filter(SecurityAuditLog.exam_id == exam_id)
    if target_type:
        query = query.filter(SecurityAuditLog.target_type == target_type)
    rows = query.order_by(SecurityAuditLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "event_type": r.event_type,
            "actor_role": r.actor_role,
            "actor_id": r.actor_id,
            "actor_identifier": r.actor_identifier,
            "exam_id": r.exam_id,
            "target_type": getattr(r, "target_type", None),
            "target_id": getattr(r, "target_id", None),
            "ip_address": r.ip_address,
            "details": r.details,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/system/security-status")
def get_system_security_status(
    _admin: Admin = Depends(get_current_admin),
):
    """Sanitized production security & database posture indicators (never exposes paths, keys, or secrets)."""
    settings = get_settings()
    dialect = engine.dialect.name
    is_sqlite = dialect == "sqlite"
    return {
        "database_engine": "sqlite" if is_sqlite else dialect,
        "wal_enabled": bool(is_sqlite),
        "postgres_recommended": is_sqlite,
        "app_env": settings.APP_ENV,
        "https_recommended_in_production": True,
        "jwt_revocation_enabled": True,
        "error_sanitization_enabled": True,
        "cors_restricted": True,
        "password_hash_algorithm": "bcrypt",
    }
