"""Admin Exam Management, Shared Question Bank Pre-Generation, Paper Assembly, Monitoring, and Analytics APIs."""

from datetime import datetime, timedelta, timezone
import threading
from typing import Any, Dict, List, Literal, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai.curriculum import validate_question_curriculum_and_difficulty
from app.ai.question_generator import (
    AIProviderError,
    _resolve_model_for_provider,
    _validate_coding_io_format,
    compute_question_fingerprint,
    generate_questions_from_syllabus,
    sanitize_coding_starter_code,
    validate_coding_reference_solution,
)
from app.ai.syllabus_parser import extract_syllabus_document_text
from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.exam_engine.evaluator import build_detailed_result_payload, build_result_pdf, build_results_excel
from app.models.models import (
    AIGenerationLog,
    Admin,
    Batch,
    BatchStudent,
    Exam,
    ExamAccessCode,
    ExamAssignment,
    ExamAttempt,
    ExamGenerationJob,
    ExamGenerationLog,
    ExamMonitoringEvent,
    ExamQuestionAllocation,
    InstituteSettings,
    ProctoringEvidence,
    QuestionBank,
    ResultReport,
    SecurityAuditLog,
    Student,
    StudentExamPaper,
    StudentExamPaperQuestion,
)
from app.schemas.schemas import (
    AIGenerateRequest,
    ExamAssignmentsPutRequest,
    ExamBankQuestionUpdate,
    ExamBankReorderRequest,
    ExamCreate,
    ExamOut,
    ExamProctoringStudentsPutRequest,
    ExamUpdate,
    GeneratePapersRequest,
    MonitoringEventReviewRequest,
    PermanentDeleteExamRequest,
    RegenerateStudentPaperRequest,
)
from app.security.auth import generate_access_code, get_current_admin, hash_access_code
from app.services.ai_provider_manager import get_ordered_provider_chain
from app.services.code_distribution import (
    build_student_codes_excel,
    build_student_instructions_pdf,
    ensure_exam_access_codes,
    get_exam_access_codes_summary,
    sanitize_exam_filename,
)
from app.services.paper_generation_service import (
    compute_question_bank_readiness,
    compute_shared_bank_targets,
    evaluate_exam_syllabus_compliance,
    generate_and_prepare_exam_papers,
    regenerate_single_student_paper,
    revalidate_exam_question_row,
)
from app.services.proctoring_analyzer import (
    build_exam_report_excel,
    build_exam_summary_pdf,
    build_full_exam_report,
    build_individual_student_report_pdf,
)
from app.services.exam_lifecycle import sync_expired_exams

IST_TZ = ZoneInfo("Asia/Kolkata")
router = APIRouter(prefix="/admin", tags=["Admin Exams & Results"])


class InvitationDispatchRequest(BaseModel):
    student_ids: Optional[List[str]] = None
    send_email: bool = False
    force_resend: bool = False
    async_queue: bool = False


class RegenerateCodeRequest(BaseModel):
    send_email: bool = False


class AllocateRequest(BaseModel):
    force_reallocate: bool = False


class ReminderDispatchRequest(BaseModel):
    reminder_type: Literal["24h", "1h", "start"] = "1h"


def _exam_total_questions(exam_like: Any) -> int:
    return (
        int(getattr(exam_like, "mcq_count", 0) or 0)
        + int(getattr(exam_like, "output_count", 0) or 0)
        + int(getattr(exam_like, "coding_count", 0) or 0)
    )


def _compute_latest_start_time_str(exam_date, start_time, end_time, duration_minutes: int) -> Optional[str]:
    if not exam_date or not start_time or not end_time or not duration_minutes:
        return None
    start_dt = datetime.combine(exam_date, start_time, tzinfo=IST_TZ)
    end_dt = datetime.combine(exam_date, end_time, tzinfo=IST_TZ)
    latest_dt = end_dt - timedelta(minutes=int(duration_minutes))
    if latest_dt < start_dt:
        return None
    return latest_dt.strftime("%H:%M")


def _validate_exam_configuration(
    *,
    total_marks: float,
    passing_marks: float,
    mcq_count: int,
    multiple_select_count: int,
    output_count: int,
    debugging_count: int,
    coding_count: int,
    conceptual_count: int,
    easy_count: int,
    medium_count: int,
    hard_count: int,
    syllabus_topics: List[str],
    syllabus_text: Optional[str],
    exam_date,
    start_time,
    end_time,
    duration_minutes: int,
) -> None:
    if passing_marks > total_marks:
        raise HTTPException(status_code=400, detail="Passing marks cannot exceed total marks.")
    if multiple_select_count > 0 or debugging_count > 0 or conceptual_count > 0:
        raise HTTPException(
            status_code=400,
            detail="Only MCQ, Output Prediction, and Programming / Coding question types are allowed.",
        )
    total_q = mcq_count + output_count + coding_count
    if total_q <= 0:
        raise HTTPException(
            status_code=400,
            detail="Configure at least 1 question across MCQ, Output Prediction, and Programming.",
        )
    diff_sum = easy_count + medium_count + hard_count
    if diff_sum > 0 and diff_sum != total_q:
        raise HTTPException(
            status_code=400,
            detail=f"Difficulty distribution (Easy+Medium+Hard = {diff_sum}) must equal total question count ({total_q}).",
        )
    cleaned_topics = [t.strip() for t in (syllabus_topics or []) if t and t.strip()]
    if not cleaned_topics and not (syllabus_text and syllabus_text.strip()):
        raise HTTPException(
            status_code=400,
            detail="Provide at least one syllabus topic or upload syllabus reference content.",
        )
    if end_time <= start_time:
        raise HTTPException(
            status_code=400,
            detail="Exam availability end time must be after start time.",
        )
    start_dt = datetime.combine(exam_date, start_time, tzinfo=IST_TZ)
    end_dt = datetime.combine(exam_date, end_time, tzinfo=IST_TZ)
    window_minutes = int((end_dt - start_dt).total_seconds() // 60)
    if duration_minutes > window_minutes:
        raise HTTPException(
            status_code=400,
            detail=f"Exam duration ({duration_minutes} minutes) exceeds the availability window ({window_minutes} minutes between {str(start_time)[:5]} and {str(end_time)[:5]} IST).",
        )


def _serialize_exam(db: Session, exam: Exam) -> ExamOut:
    assignments = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).all()
    assigned_sids = [a.student_id for a in assignments]
    proc_enabled_sids = [a.student_id for a in assignments if getattr(a, "camera_proctoring_enabled", True)]
    proc_disabled_sids = [a.student_id for a in assignments if not getattr(a, "camera_proctoring_enabled", True)]
    assigned_cnt = len(assigned_sids)
    allocated_cnt = (
        db.query(ExamQuestionAllocation.student_id)
        .filter(ExamQuestionAllocation.exam_id == exam.id)
        .distinct()
        .count()
    )
    attempt_cnt = db.query(ExamAttempt).filter(ExamAttempt.exam_id == exam.id).count()
    batch_ids_list = list(getattr(exam, "batch_ids", None) or ([] if not exam.batch_id else [exam.batch_id]))
    if exam.batch_id and exam.batch_id not in batch_ids_list:
        batch_ids_list.insert(0, exam.batch_id)

    batch_names = []
    if batch_ids_list:
        batches = db.query(Batch).filter(Batch.id.in_(batch_ids_list)).all()
        batch_names = [b.name for b in batches]
    batch_name = ", ".join(batch_names) if batch_names else None

    return ExamOut(
        id=exam.id,
        title=exam.title,
        description=exam.description,
        course_name=exam.course_name,
        coding_language=getattr(exam, "coding_language", "python") or "python",
        batch_id=exam.batch_id,
        batch_ids=batch_ids_list,
        batch_name=batch_name,
        assigned_student_ids=assigned_sids,
        proctoring_enabled_student_ids=proc_enabled_sids,
        proctoring_disabled_student_ids=proc_disabled_sids,
        syllabus_topics=exam.syllabus_topics or [],
        syllabus_snapshot=list(getattr(exam, "syllabus_snapshot", None) or exam.syllabus_topics or []),
        papers_outdated=bool(getattr(exam, "papers_outdated", False)),
        has_syllabus_document=bool(exam.syllabus_text and exam.syllabus_text.strip()),
        exam_date=exam.exam_date,
        start_time=exam.start_time,
        end_time=exam.end_time,
        duration_minutes=exam.duration_minutes,
        total_marks=exam.total_marks,
        passing_marks=exam.passing_marks,
        passing_percentage=exam.passing_percentage,
        mcq_count=exam.mcq_count,
        multiple_select_count=exam.multiple_select_count,
        output_count=exam.output_count,
        debugging_count=exam.debugging_count,
        coding_count=exam.coding_count,
        conceptual_count=exam.conceptual_count,
        easy_count=exam.easy_count,
        medium_count=exam.medium_count,
        hard_count=exam.hard_count,
        difficulty=exam.difficulty,
        negative_marking_enabled=exam.negative_marking_enabled,
        negative_marks_per_wrong=exam.negative_marks_per_wrong,
        randomize_questions=exam.randomize_questions,
        randomize_options=exam.randomize_options,
        allow_navigation=exam.allow_navigation,
        max_attempts=exam.max_attempts,
        warning_threshold=exam.warning_threshold,
        max_tab_switches=int(getattr(exam, "max_tab_switches", 2) or 2),
        remind_24h=exam.remind_24h,
        remind_1h=exam.remind_1h,
        remind_on_start=exam.remind_on_start,
        require_camera_proctoring=exam.require_camera_proctoring,
        require_fullscreen=exam.require_fullscreen,
        monitor_tab_switch=bool(getattr(exam, "monitor_tab_switch", True)),
        detect_multiple_faces=bool(getattr(exam, "detect_multiple_faces", True)),
        detect_no_face=bool(getattr(exam, "detect_no_face", True)),
        require_microphone=bool(getattr(exam, "require_microphone", False)),
        capture_evidence=bool(getattr(exam, "capture_evidence", False)),
        proctor_browser_visibility=bool(getattr(exam, "proctor_browser_visibility", True)),
        proctor_copy_paste_restrict=bool(getattr(exam, "proctor_copy_paste_restrict", True)),
        proctor_camera_disconnect_alert=bool(getattr(exam, "proctor_camera_disconnect_alert", True)),
        proctor_auto_submit_timer=bool(getattr(exam, "proctor_auto_submit_timer", True)),
        evidence_retention_days=int(getattr(exam, "evidence_retention_days", 30) or 30),
        allow_question_pool_reuse=exam.allow_question_pool_reuse,
        max_tokens_budget=exam.max_tokens_budget,
        max_tokens_per_student=exam.max_tokens_per_student,
        question_bank_version=int(getattr(exam, "question_bank_version", 1) or 1),
        papers_ready=bool(getattr(exam, "papers_ready", False)),
        selected_ai_provider=getattr(exam, "selected_ai_provider", None),
        selected_ai_model=getattr(exam, "selected_ai_model", None),
        paper_reserve_ratio=float(getattr(exam, "paper_reserve_ratio", 1.5) or 1.5),
        reference_study_material=getattr(exam, "reference_study_material", None),
        latest_start_time=_compute_latest_start_time_str(
            exam.exam_date, exam.start_time, exam.end_time, exam.duration_minutes
        ),
        results_released=exam.results_released,
        instructions=exam.instructions,
        status=exam.status,
        is_archived=bool(getattr(exam, "is_archived", False)),
        archived_at=getattr(exam, "archived_at", None),
        archived_by=getattr(exam, "archived_by", None),
        pre_archive_status=getattr(exam, "pre_archive_status", None),
        assigned_student_count=assigned_cnt,
        allocated_student_count=allocated_cnt,
        attempt_count=attempt_cnt,
        created_at=exam.created_at,
    )


def _sync_exam_assignments(
    db: Session,
    exam: Exam,
    batch_id: str | None,
    batch_ids: List[str] | None,
    explicit_student_ids: List[str],
    *,
    excluded_student_ids: List[str] | None = None,
    proctoring_student_ids: List[str] | None = None,
    assign_all: bool = False,
    default_camera_proctoring: bool | None = None,
) -> int:
    """Strictly assign ONLY selected students/batches while preserving per-student camera proctoring toggles."""
    existing_rows = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).all()
    existing_cam_map = {a.student_id: bool(getattr(a, "camera_proctoring_enabled", True)) for a in existing_rows}

    target_ids = set(explicit_student_ids or [])
    if assign_all:
        for (sid,) in db.query(Student.id).filter(Student.is_active.is_(True)).all():
            target_ids.add(sid)

    all_batch_ids = set(batch_ids or [])
    if batch_id:
        all_batch_ids.add(batch_id)

    if all_batch_ids:
        links = db.query(BatchStudent).filter(BatchStudent.batch_id.in_(list(all_batch_ids))).all()
        for link in links:
            target_ids.add(link.student_id)

    excluded = set(excluded_student_ids or [])
    target_ids -= excluded

    exam_cam_default = (
        bool(default_camera_proctoring)
        if default_camera_proctoring is not None
        else bool(getattr(exam, "require_camera_proctoring", True))
    )
    proc_set = set(proctoring_student_ids) if proctoring_student_ids is not None else None

    db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).delete()
    count = 0
    for sid in target_ids:
        student = db.query(Student).filter(Student.id == sid, Student.is_active.is_(True)).first()
        if student:
            cam_enabled = (
                (sid in proc_set)
                if proc_set is not None
                else existing_cam_map.get(sid, exam_cam_default)
            )
            db.add(ExamAssignment(exam_id=exam.id, student_id=sid, camera_proctoring_enabled=cam_enabled))
            count += 1
    return count


def _issue_codes_and_send_for_exam(
    db: Session,
    exam: Exam,
    *,
    student_ids: Optional[List[str]] = None,
    force_regenerate: bool = False,
    actor_id: Optional[str] = None,
    actor_email: Optional[str] = None,
    **_unused_kwargs,
) -> Dict[str, Any]:
    """Generate unique single-use access codes for assigned students (Excel distribution only; no email sending)."""
    code_summary = ensure_exam_access_codes(
        db,
        exam,
        student_ids=student_ids,
        force_regenerate=force_regenerate,
        actor_id=actor_id,
        actor_email=actor_email,
    )
    if code_summary["total_eligible"] == 0:
        raise HTTPException(status_code=400, detail="No assigned students found for access code generation.")

    dispatched = []
    for row in code_summary["results"]:
        sid = row["student_id"]
        raw_code = row["access_code"]
        student = db.query(Student).filter(Student.id == sid).first()
        if not student:
            continue

        dispatched.append({
            "student_id": student.id,
            "student_name": student.full_name,
            "email": student.email,
            "access_code": "(already used)" if row["status"] == "used" else raw_code,
            "email_status": "excel_ready",
            "error": None,
        })

    return {
        "exam_id": exam.id,
        "total_dispatched": len(dispatched),
        "newly_generated": code_summary["newly_generated"],
        "reused_existing": code_summary["reused_existing"],
        "dispatches": dispatched,
        "results": dispatched,
    }


# --- Syllabus Document Parser ---

@router.post("/exams/parse-syllabus-doc")
async def parse_syllabus_document(
    file: UploadFile = File(...),
    _admin: Admin = Depends(get_current_admin),
):
    raw_bytes = await file.read()
    try:
        extracted = extract_syllabus_document_text(file.filename or "syllabus.txt", raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "filename": file.filename,
        "extracted_length": len(extracted),
        "syllabus_text": extracted,
    }


# --- Exam CRUD ---

@router.get("/exams", response_model=List[ExamOut])
def list_exams(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    include_archived: bool = Query(default=False),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    sync_expired_exams(db)
    query = db.query(Exam)
    if not include_archived:
        query = query.filter(Exam.is_archived.is_(False), Exam.status != "archived")
    if status_filter:
        query = query.filter(Exam.status == status_filter)
    exams = query.order_by(Exam.exam_date.desc(), Exam.created_at.desc()).all()
    return [_serialize_exam(db, e) for e in exams]


@router.get("/exams/archived")
def list_archived_exams(
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Return archived exams with full historical participation metrics for Admin Console."""
    archived_exams = (
        db.query(Exam)
        .filter((Exam.is_archived.is_(True)) | (Exam.status == "archived"))
        .order_by(Exam.archived_at.desc(), Exam.created_at.desc())
        .all()
    )
    items = []
    for ex in archived_exams:
        assigned_cnt = db.query(ExamAssignment).filter(ExamAssignment.exam_id == ex.id).count()
        attempted_cnt = (
            db.query(ExamAttempt.student_id)
            .filter(ExamAttempt.exam_id == ex.id)
            .distinct()
            .count()
        )
        completed_cnt = (
            db.query(ExamAttempt.student_id)
            .filter(ExamAttempt.exam_id == ex.id, ExamAttempt.status.in_(["submitted", "auto_submitted"]))
            .distinct()
            .count()
        )
        arch_admin = db.query(Admin).filter(Admin.id == ex.archived_by).first() if ex.archived_by else None
        items.append({
            "exam_id": ex.id,
            "exam_name": ex.title,
            "course_name": ex.course_name,
            "exam_date": str(ex.exam_date),
            "created_at": ex.created_at,
            "archived_at": ex.archived_at,
            "archived_by": ex.archived_by,
            "archived_by_email": arch_admin.email if arch_admin else None,
            "assigned_students": assigned_cnt,
            "attempted_students": attempted_cnt,
            "completed_students": completed_cnt,
            "status": ex.status,
            "pre_archive_status": ex.pre_archive_status or "draft",
        })
    return items


@router.post("/exams", response_model=ExamOut, status_code=status.HTTP_201_CREATED)
def create_exam(
    payload: ExamCreate,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    merged_batch_ids = list(dict.fromkeys([*(payload.batch_ids or []), *([payload.batch_id] if payload.batch_id else [])]))
    for bid in merged_batch_ids:
        batch = db.query(Batch).filter(Batch.id == bid).first()
        if not batch:
            raise HTTPException(status_code=404, detail="Selected batch not found.")

    passing_marks = (
        round(payload.passing_marks, 2)
        if payload.passing_marks is not None
        else round(payload.total_marks * (payload.passing_percentage / 100.0), 2)
    )
    passing_pct = round((passing_marks / payload.total_marks) * 100.0, 2) if payload.total_marks > 0 else payload.passing_percentage

    cleaned_topics = [t.strip() for t in payload.syllabus_topics if t and t.strip()]
    _validate_exam_configuration(
        total_marks=payload.total_marks,
        passing_marks=passing_marks,
        mcq_count=payload.mcq_count,
        multiple_select_count=payload.multiple_select_count,
        output_count=payload.output_count,
        debugging_count=payload.debugging_count,
        coding_count=payload.coding_count,
        conceptual_count=payload.conceptual_count,
        easy_count=payload.easy_count,
        medium_count=payload.medium_count,
        hard_count=payload.hard_count,
        syllabus_topics=cleaned_topics,
        syllabus_text=payload.syllabus_text,
        exam_date=payload.exam_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        duration_minutes=payload.duration_minutes,
    )

    primary_batch_id = payload.batch_id or (merged_batch_ids[0] if merged_batch_ids else None)
    exam = Exam(
        title=payload.title.strip(),
        description=payload.description,
        course_name=payload.course_name.strip(),
        coding_language=(payload.coding_language or "python").strip().lower()[:40],
        batch_id=primary_batch_id,
        batch_ids=merged_batch_ids,
        syllabus_topics=cleaned_topics,
        syllabus_snapshot=list(cleaned_topics),
        papers_outdated=False,
        syllabus_text=payload.syllabus_text.strip() if payload.syllabus_text else None,
        exam_date=payload.exam_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        duration_minutes=payload.duration_minutes,
        total_marks=payload.total_marks,
        passing_marks=passing_marks,
        passing_percentage=passing_pct,
        mcq_count=payload.mcq_count,
        multiple_select_count=payload.multiple_select_count,
        output_count=payload.output_count,
        debugging_count=payload.debugging_count,
        coding_count=payload.coding_count,
        conceptual_count=payload.conceptual_count,
        easy_count=payload.easy_count,
        medium_count=payload.medium_count,
        hard_count=payload.hard_count,
        difficulty=payload.difficulty,
        negative_marking_enabled=payload.negative_marking_enabled,
        negative_marks_per_wrong=payload.negative_marks_per_wrong,
        randomize_questions=payload.randomize_questions,
        randomize_options=payload.randomize_options,
        allow_navigation=payload.allow_navigation,
        max_attempts=payload.max_attempts,
        warning_threshold=payload.warning_threshold,
        max_tab_switches=payload.max_tab_switches,
        remind_24h=payload.remind_24h,
        remind_1h=payload.remind_1h,
        remind_on_start=payload.remind_on_start,
        require_camera_proctoring=payload.require_camera_proctoring,
        require_fullscreen=payload.require_fullscreen,
        monitor_tab_switch=payload.monitor_tab_switch,
        detect_multiple_faces=payload.detect_multiple_faces,
        detect_no_face=payload.detect_no_face,
        require_microphone=payload.require_microphone,
        capture_evidence=payload.capture_evidence,
        proctor_browser_visibility=payload.proctor_browser_visibility,
        proctor_copy_paste_restrict=payload.proctor_copy_paste_restrict,
        proctor_camera_disconnect_alert=payload.proctor_camera_disconnect_alert,
        proctor_auto_submit_timer=payload.proctor_auto_submit_timer,
        evidence_retention_days=payload.evidence_retention_days,
        allow_question_pool_reuse=payload.allow_question_pool_reuse,
        max_tokens_budget=payload.max_tokens_budget if payload.max_tokens_budget is not None else 200000,
        max_tokens_per_student=payload.max_tokens_per_student if payload.max_tokens_per_student is not None else 12000,
        selected_ai_provider=payload.selected_ai_provider,
        selected_ai_model=payload.selected_ai_model,
        paper_reserve_ratio=payload.paper_reserve_ratio,
        reference_study_material=payload.reference_study_material,
        papers_ready=False,
        results_released=payload.results_released,
        instructions=payload.instructions,
        status="draft",
        is_archived=False,
        created_by=admin.id,
    )
    db.add(exam)
    db.flush()
    assigned_cnt = _sync_exam_assignments(
        db,
        exam,
        primary_batch_id,
        merged_batch_ids,
        payload.student_ids,
        excluded_student_ids=payload.excluded_student_ids,
        proctoring_student_ids=payload.proctoring_student_ids,
    )
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="exam_created",
        exam_id=exam.id,
        target_type="exam",
        target_id=exam.id,
        details={"title": exam.title, "assigned_count": assigned_cnt, "batch_ids": merged_batch_ids},
    ))
    if assigned_cnt > 0:
        db.add(SecurityAuditLog(
            actor_role="admin",
            actor_id=admin.id,
            actor_identifier=admin.email,
            event_type="students_assigned",
            exam_id=exam.id,
            target_type="exam",
            target_id=exam.id,
            details={"assigned_count": assigned_cnt, "batch_ids": merged_batch_ids},
        ))
    db.commit()
    db.refresh(exam)
    return _serialize_exam(db, exam)


@router.get("/exams/{exam_id}", response_model=ExamOut)
def get_exam(
    exam_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    sync_expired_exams(db, exam_id=exam_id)
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    return _serialize_exam(db, exam)


@router.put("/exams/{exam_id}", response_model=ExamOut)
def update_exam(
    exam_id: str,
    payload: ExamUpdate,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")

    prev_topics = list(exam.syllabus_topics or [])
    prev_lang = getattr(exam, "coding_language", "python") or "python"
    data = payload.model_dump(exclude_unset=True)
    if exam.status in ("live", "active", "completed"):
        allowed_live_fields = {"results_released", "status", "end_time", "exam_date", "start_time"}
        disallowed = set(data.keys()) - allowed_live_fields
        if disallowed:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot modify {sorted(disallowed)} once exam is {exam.status}.",
            )

    student_ids = data.pop("student_ids", None)
    excluded_student_ids = data.pop("excluded_student_ids", None)
    proctoring_student_ids = data.pop("proctoring_student_ids", None)
    batch_ids_in = data.pop("batch_ids", None)
    for field, val in data.items():
        if field == "syllabus_topics" and val is not None:
            val = [t.strip() for t in val if t and t.strip()]
        elif field == "coding_language" and val is not None:
            val = str(val).strip().lower()[:40]
        setattr(exam, field, val)
    if batch_ids_in is not None:
        exam.batch_ids = batch_ids_in
        exam.batch_id = data.get("batch_id") or (batch_ids_in[0] if batch_ids_in else None)
    elif "batch_id" in data:
        exam.batch_ids = [data["batch_id"]] if data["batch_id"] else []

    if "passing_marks" not in data and ("passing_percentage" in data or "total_marks" in data):
        exam.passing_marks = round(exam.total_marks * (exam.passing_percentage / 100.0), 2)
    elif "passing_marks" in data and exam.total_marks > 0:
        exam.passing_percentage = round((exam.passing_marks / exam.total_marks) * 100.0, 2)

    _validate_exam_configuration(
        total_marks=exam.total_marks,
        passing_marks=exam.passing_marks,
        mcq_count=exam.mcq_count,
        multiple_select_count=exam.multiple_select_count,
        output_count=exam.output_count,
        debugging_count=exam.debugging_count,
        coding_count=exam.coding_count,
        conceptual_count=exam.conceptual_count,
        easy_count=exam.easy_count,
        medium_count=exam.medium_count,
        hard_count=exam.hard_count,
        syllabus_topics=exam.syllabus_topics or [],
        syllabus_text=exam.syllabus_text,
        exam_date=exam.exam_date,
        start_time=exam.start_time,
        end_time=exam.end_time,
        duration_minutes=exam.duration_minutes,
    )
    syllabus_or_paper_changed = (
        ("syllabus_topics" in data and list(exam.syllabus_topics or []) != prev_topics)
        or ("coding_language" in data and (getattr(exam, "coding_language", "python") or "python") != prev_lang)
        or any(
            k in data
            for k in ("mcq_count", "output_count", "coding_count", "syllabus_text", "difficulty", "total_marks")
        )
    )
    if syllabus_or_paper_changed:
        exam.papers_ready = False
        exam.papers_outdated = True
        has_started_attempts = db.query(ExamAttempt).filter(ExamAttempt.exam_id == exam.id).count() > 0
        if not has_started_attempts:
            for p in (
                db.query(StudentExamPaper)
                .filter(StudentExamPaper.exam_id == exam.id, StudentExamPaper.is_active.is_(True))
                .all()
            ):
                p.is_active = False
                if p.status == "ready":
                    p.status = "outdated"
        db.flush()
        evaluate_exam_syllabus_compliance(db, exam, persist=True)

    if student_ids is not None or excluded_student_ids is not None or proctoring_student_ids is not None or "batch_id" in data or batch_ids_in is not None:
        assigned_cnt = _sync_exam_assignments(
            db,
            exam,
            exam.batch_id,
            exam.batch_ids or [],
            student_ids if student_ids is not None else [a.student_id for a in db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).all()],
            excluded_student_ids=excluded_student_ids,
            proctoring_student_ids=proctoring_student_ids,
        )
        db.add(SecurityAuditLog(
            actor_role="admin",
            actor_id=admin.id,
            actor_identifier=admin.email,
            event_type="students_assigned",
            exam_id=exam.id,
            target_type="exam",
            target_id=exam.id,
            details={"assigned_count": assigned_cnt},
        ))

    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="exam_updated",
        exam_id=exam.id,
        target_type="exam",
        target_id=exam.id,
        details={"updated_fields": sorted(list(data.keys()))},
    ))
    db.commit()
    db.refresh(exam)
    return _serialize_exam(db, exam)


@router.post("/exams/{exam_id}/allocate")
def allocate_papers_endpoint(
    exam_id: str,
    _payload: AllocateRequest = AllocateRequest(),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """On-demand AI mode: no questions are pre-generated during publish."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    assigned_cnt = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).count()
    allocated_cnt = (
        db.query(ExamQuestionAllocation.student_id)
        .filter(ExamQuestionAllocation.exam_id == exam.id)
        .distinct()
        .count()
    )
    return {
        "success": True,
        "mode": "on_demand",
        "total_students": assigned_cnt,
        "allocated_students": allocated_cnt,
        "message": "On-demand AI mode is active. Personalized questions are generated when each student clicks Start Exam.",
    }


def _archive_exam_record(db: Session, exam: Exam, admin: Admin) -> Exam:
    now_utc = datetime.now(timezone.utc)
    if not exam.is_archived:
        exam.pre_archive_status = exam.status
        exam.is_archived = True
        exam.status = "archived"
        exam.archived_at = now_utc
        exam.archived_by = admin.id
        db.add(SecurityAuditLog(
            actor_role="admin",
            actor_id=admin.id,
            actor_identifier=admin.email,
            event_type="exam_archived",
            exam_id=exam.id,
            target_type="exam",
            target_id=exam.id,
            details={"title": exam.title, "pre_archive_status": exam.pre_archive_status},
        ))
        db.commit()
        db.refresh(exam)
    return exam


@router.post("/exams/{exam_id}/archive", response_model=ExamOut)
@router.delete("/exams/{exam_id}", response_model=ExamOut)
def archive_exam(
    exam_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Soft-delete / archive an exam without deleting assignments, access codes, attempts, answers, or reports."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    return _serialize_exam(db, _archive_exam_record(db, exam, admin))


@router.post("/exams/{exam_id}/restore", response_model=ExamOut)
def restore_archived_exam(
    exam_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Restore an archived exam preserving existing assignments and visibility rules."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    if not exam.is_archived and exam.status != "archived":
        raise HTTPException(status_code=400, detail="Exam is not archived.")
    restored_status = exam.pre_archive_status or "draft"
    if restored_status == "archived":
        restored_status = "draft"
    exam.is_archived = False
    exam.status = restored_status
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="exam_restored",
        exam_id=exam.id,
        target_type="exam",
        target_id=exam.id,
        details={"title": exam.title, "restored_status": restored_status},
    ))
    db.commit()
    db.refresh(exam)
    return _serialize_exam(db, exam)


@router.delete("/exams/{exam_id}/permanent")
def permanently_delete_archived_exam(
    exam_id: str,
    payload: PermanentDeleteExamRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Strongly confirmed permanent deletion (only allowed for already-archived exams)."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    if not exam.is_archived and exam.status != "archived":
        raise HTTPException(status_code=400, detail="Only archived exams can be permanently deleted.")
    if payload.confirm_title.strip() != exam.title.strip() or payload.confirm_phrase.strip() != "DELETE PERMANENTLY":
        raise HTTPException(status_code=400, detail="Confirmation title or phrase did not match.")

    title_copy = exam.title
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="exam_deleted_permanently",
        exam_id=exam.id,
        target_type="exam",
        target_id=exam.id,
        details={"title": title_copy},
    ))
    db.delete(exam)
    db.commit()
    return {"deleted": True, "exam_id": exam_id, "title": title_copy}


@router.post("/exams/{exam_id}/status")
def transition_exam_status(
    exam_id: str,
    new_status: str = Query(..., pattern="^(draft|published|scheduled|active|live|completed|cancelled|archived)$"),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Publish or transition exam lifecycle ONLY after every assigned student has a ready pre-generated paper."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")

    if new_status == "archived":
        archived = _archive_exam_record(db, exam, admin)
        return {"exam_id": archived.id, "status": archived.status, "is_archived": True}

    ready_papers_cnt = 0
    if new_status in ("published", "scheduled", "active", "live"):
        if exam.is_archived:
            raise HTTPException(status_code=400, detail="Restore archived exam before publishing.")
        assignments = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).all()
        if not assignments:
            raise HTTPException(status_code=400, detail="Assign at least one student or batch before publishing.")
        total_q = _exam_total_questions(exam)
        if total_q <= 0:
            raise HTTPException(status_code=400, detail="Configure at least 1 question before publishing.")

        assigned_sids = [a.student_id for a in assignments]
        active_students = (
            db.query(Student)
            .filter(Student.id.in_(assigned_sids), Student.is_active.is_(True))
            .all()
        )
        bank_ver = int(getattr(exam, "question_bank_version", 1) or 1)
        ready_papers = {
            p.student_id: p
            for p in db.query(StudentExamPaper)
            .filter(
                StudentExamPaper.exam_id == exam.id,
                StudentExamPaper.question_bank_version == bank_ver,
                StudentExamPaper.is_active.is_(True),
                StudentExamPaper.status == "ready",
            )
            .all()
        }
        missing_students = [
            f"{s.full_name} ({s.student_code})"
            for s in active_students
            if s.id not in ready_papers or ready_papers[s.id].question_count != total_q
        ]
        if missing_students:
            sample = ", ".join(missing_students[:5])
            more = f" (+{len(missing_students) - 5} more)" if len(missing_students) > 5 else ""
            raise HTTPException(
                status_code=400,
                detail=f"Cannot publish examination until all assigned students have pre-generated question papers. Missing/incomplete papers for {len(missing_students)} student(s): {sample}{more}. Click 'Generate Question Papers' first.",
            )
        compliance = evaluate_exam_syllabus_compliance(db, exam, persist=True)
        if compliance["publish_blocked"]:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot publish examination: {compliance['publish_block_reason']}",
            )
        ready_papers_cnt = len(ready_papers)
        exam.papers_ready = True

    exam.status = new_status
    if new_status == "cancelled":
        now_utc = datetime.now(timezone.utc)
        codes = db.query(ExamAccessCode).filter(ExamAccessCode.exam_id == exam.id, ExamAccessCode.is_active.is_(True)).all()
        for c in codes:
            c.is_active = False
            c.revoked_at = now_utc
        db.add(SecurityAuditLog(
            actor_role="admin",
            actor_id=admin.id,
            actor_identifier=admin.email,
            event_type="exam_cancelled",
            exam_id=exam.id,
            target_type="exam",
            target_id=exam.id,
            details={"revoked_codes": len(codes)},
        ))
    elif new_status in ("published", "scheduled", "active", "live"):
        db.add(SecurityAuditLog(
            actor_role="admin",
            actor_id=admin.id,
            actor_identifier=admin.email,
            event_type="exam_published",
            exam_id=exam.id,
            target_type="exam",
            target_id=exam.id,
            details={"status": new_status, "ready_papers": ready_papers_cnt},
        ))

    db.commit()
    db.refresh(exam)

    code_generation_summary = None
    if new_status in ("published", "scheduled", "active", "live"):
        code_generation_summary = ensure_exam_access_codes(
            db,
            exam,
            force_regenerate=False,
            actor_id=admin.id,
            actor_email=admin.email,
        )

    return {
        "exam_id": exam.id,
        "status": exam.status,
        "papers_ready": bool(exam.papers_ready),
        "pre_generated_papers": ready_papers_cnt,
        "code_summary": code_generation_summary,
    }


# --- Pre-Generation Job, Shared Question Bank, Student Papers & Progress (Modules 1, 2, 6, 7, 11) ---

def _serialize_generation_job(job: ExamGenerationJob, exam: Exam) -> Dict[str, Any]:
    return {
        "job_id": job.id,
        "exam_id": exam.id,
        "exam_title": exam.title,
        "status": job.status,
        "question_bank_version": job.question_bank_version,
        "provider_selected": job.provider_selected,
        "model_selected": job.model_selected,
        "provider_used": job.provider_used,
        "total_required_bank_questions": job.total_required_bank_questions,
        "questions_generated": job.questions_generated,
        "questions_validated": job.questions_validated,
        "questions_reused": job.questions_reused,
        "duplicate_questions": int(getattr(job, "duplicate_questions", 0) or 0),
        "rejected_questions": int(getattr(job, "rejected_questions", 0) or 0),
        "failed_questions": job.failed_questions,
        "assigned_students_total": job.assigned_students_total,
        "papers_generated": job.papers_generated,
        "papers_failed": job.papers_failed,
        "failed_students": job.failed_student_ids or [],
        "prompt_tokens": job.prompt_tokens,
        "completion_tokens": job.completion_tokens,
        "total_tokens": job.total_tokens,
        "estimated_cost_usd": job.estimated_cost_usd,
        "token_budget": job.token_budget,
        "papers_ready": bool(exam.papers_ready),
        "error_message": job.error_message,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
        "updated_at": job.updated_at,
    }


def _run_generation_job_thread(
    exam_id: str,
    job_id: str,
    preferred_provider: Optional[str],
    preferred_model: Optional[str],
    reserve_ratio: float,
    resume: bool,
    mode: str,
    only_types: Optional[List[str]],
    assemble_if_ready: bool,
    admin_id: str,
    admin_email: str,
) -> None:
    db = SessionLocal()
    try:
        generate_and_prepare_exam_papers(
            db,
            exam_id,
            preferred_provider=preferred_provider,
            preferred_model=preferred_model,
            reserve_ratio=reserve_ratio,
            resume=resume,
            mode=mode,
            only_types=only_types,
            assemble_if_ready=assemble_if_ready,
            admin_id=admin_id,
            admin_email=admin_email,
            existing_job_id=job_id,
        )
    except Exception as exc:  # noqa: BLE001
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass
        job = db.query(ExamGenerationJob).filter(ExamGenerationJob.id == job_id).first()
        if job:
            job.status = "failed"
            job.error_message = str(exc)[:500]
            job.completed_at = datetime.now(timezone.utc)
            db.add(
                ExamGenerationLog(
                    job_id=job.id,
                    exam_id=exam_id,
                    stage="question_bank",
                    status="failed",
                    batch_status="BATCH_FAILED",
                    message=f"Generation worker failed: {str(exc)[:420]}",
                )
            )
            db.commit()
    finally:
        db.close()


def _execute_generation_request(
    db: Session,
    exam: Exam,
    payload: GeneratePapersRequest,
    admin: Admin,
    *,
    mode_override: Optional[str] = None,
    only_types_override: Optional[List[str]] = None,
    assemble_override: Optional[bool] = None,
):
    if exam.is_archived or exam.status == "archived":
        raise HTTPException(status_code=400, detail="Restore archived exam before generating papers.")
    assigned_cnt = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).count()
    if assigned_cnt == 0:
        raise HTTPException(status_code=400, detail="Assign at least one student or batch before generating question papers.")

    if payload.provider:
        exam.selected_ai_provider = payload.provider
    if payload.model is not None:
        exam.selected_ai_model = payload.model
    if payload.reserve_ratio:
        exam.paper_reserve_ratio = payload.reserve_ratio
    db.commit()

    eff_mode = mode_override or payload.mode
    eff_only_types = only_types_override if only_types_override is not None else payload.only_types
    eff_assemble = assemble_override if assemble_override is not None else payload.assemble_if_ready

    if payload.background:
        targets = compute_shared_bank_targets(exam, assigned_cnt, reserve_ratio=payload.reserve_ratio)
        job = ExamGenerationJob(
            exam_id=exam.id,
            status="running",
            question_bank_version=int(getattr(exam, "question_bank_version", 1) or 1),
            provider_selected=payload.provider or exam.selected_ai_provider,
            model_selected=payload.model or exam.selected_ai_model,
            total_required_bank_questions=sum(targets.values()),
            assigned_students_total=assigned_cnt,
            token_budget=int(getattr(exam, "max_tokens_budget", None) or 200000),
            started_at=datetime.now(timezone.utc),
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        t = threading.Thread(
            target=_run_generation_job_thread,
            args=(
                exam.id,
                job.id,
                payload.provider,
                payload.model,
                payload.reserve_ratio,
                payload.resume,
                eff_mode,
                eff_only_types,
                eff_assemble,
                admin.id,
                admin.email,
            ),
            daemon=True,
        )
        t.start()
        out = _serialize_generation_job(job, exam)
        out["readiness"] = compute_question_bank_readiness(db, exam, num_students=assigned_cnt, reserve_ratio=payload.reserve_ratio)
        return out

    try:
        job = generate_and_prepare_exam_papers(
            db,
            exam.id,
            preferred_provider=payload.provider,
            preferred_model=payload.model,
            reserve_ratio=payload.reserve_ratio,
            resume=payload.resume,
            mode=eff_mode,
            only_types=eff_only_types,
            assemble_if_ready=eff_assemble,
            admin_id=admin.id,
            admin_email=admin.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.refresh(exam)
    out = _serialize_generation_job(job, exam)
    out["readiness"] = compute_question_bank_readiness(db, exam, num_students=assigned_cnt, reserve_ratio=payload.reserve_ratio)
    return out


@router.post("/exams/{exam_id}/generate-papers")
def trigger_exam_paper_generation(
    exam_id: str,
    payload: GeneratePapersRequest = Body(default=GeneratePapersRequest()),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Pre-generate shared QuestionBank and individual varied StudentExamPapers before publishing."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    return _execute_generation_request(db, exam, payload, admin)


@router.post("/exams/{exam_id}/generate-bank")
def generate_exam_question_bank_only(
    exam_id: str,
    payload: GeneratePapersRequest = Body(default=GeneratePapersRequest(mode="bank", assemble_if_ready=False)),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Generate shared Question Bank only without assembling student papers yet."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    return _execute_generation_request(db, exam, payload, admin, mode_override="bank", assemble_override=False)


@router.post("/exams/{exam_id}/generate-missing")
def generate_missing_exam_questions(
    exam_id: str,
    payload: GeneratePapersRequest = Body(default=GeneratePapersRequest(mode="missing")),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Regenerate ONLY missing question types/difficulties while preserving all validated bank items."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    return _execute_generation_request(db, exam, payload, admin, mode_override="missing")


@router.post("/exams/{exam_id}/retry-failed-categories")
def retry_failed_question_categories(
    exam_id: str,
    payload: GeneratePapersRequest = Body(default=GeneratePapersRequest(mode="missing")),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Identify incomplete/failed categories and generate strictly the missing shortfalls."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    readiness = compute_question_bank_readiness(db, exam, reserve_ratio=payload.reserve_ratio)
    missing_types = [
        qt for qt, info in (readiness.get("categories") or {}).items() if int(info.get("missing", 0)) > 0
    ]
    if not missing_types and readiness.get("ready_for_papers"):
        return _execute_generation_request(db, exam, payload, admin, mode_override="assemble")
    return _execute_generation_request(
        db,
        exam,
        payload,
        admin,
        mode_override="missing",
        only_types_override=missing_types or None,
    )


@router.post("/exams/{exam_id}/assemble-papers")
def assemble_student_papers_from_bank(
    exam_id: str,
    payload: GeneratePapersRequest = Body(default=GeneratePapersRequest(mode="assemble")),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Verify Question Bank readiness and assemble student papers purely from DB with ZERO AI calls."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    readiness = compute_question_bank_readiness(db, exam, reserve_ratio=payload.reserve_ratio)
    if not readiness["ready_for_papers"]:
        raise HTTPException(
            status_code=400,
            detail=f"Question bank is incomplete ({', '.join(readiness['missing_summary']) or 'quota mismatch'}). Generate missing questions before assembling papers.",
        )
    return _execute_generation_request(db, exam, payload, admin, mode_override="assemble")


@router.post("/exams/{exam_id}/reset-generation-job")
def reset_stuck_generation_job(
    exam_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Unlock an exam whose generation job is stuck in 'running' state after a network/worker hang."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")

    bank_ver = int(getattr(exam, "question_bank_version", 1) or 1)
    valid_cnt = (
        db.query(QuestionBank)
        .filter(
            QuestionBank.exam_id == exam.id,
            QuestionBank.question_bank_version == bank_ver,
            QuestionBank.is_approved.is_(True),
            QuestionBank.validation_status == "valid",
        )
        .count()
    )
    now_utc = datetime.now(timezone.utc)
    running_jobs = (
        db.query(ExamGenerationJob)
        .filter(ExamGenerationJob.exam_id == exam.id, ExamGenerationJob.status == "running")
        .all()
    )
    for rjob in running_jobs:
        rjob.status = "partial_failed" if valid_cnt > 0 else "failed"
        rjob.completed_at = now_utc
        rjob.error_message = "Stopped manually by admin so generation can be retried."
    if running_jobs:
        db.commit()

    return {
        "ok": True,
        "reset_count": len(running_jobs),
        "status": "partial_failed" if valid_cnt > 0 else "failed",
    }


@router.get("/exams/{exam_id}/generation-status")
def get_exam_generation_status(
    exam_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Return actual backend Question Bank & Student Paper generation progress (survives page refresh)."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")

    assignments = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).all()
    assigned_sids = [a.student_id for a in assignments]
    active_students = (
        db.query(Student).filter(Student.id.in_(assigned_sids), Student.is_active.is_(True)).all()
        if assigned_sids
        else []
    )
    bank_ver = int(getattr(exam, "question_bank_version", 1) or 1)
    valid_bank_cnt = (
        db.query(QuestionBank)
        .filter(
            QuestionBank.exam_id == exam.id,
            QuestionBank.question_bank_version == bank_ver,
            QuestionBank.is_approved.is_(True),
            QuestionBank.validation_status == "valid",
        )
        .count()
    )
    ready_papers = {
        p.student_id: p
        for p in db.query(StudentExamPaper)
        .filter(StudentExamPaper.exam_id == exam.id, StudentExamPaper.is_active.is_(True), StudentExamPaper.status == "ready")
        .all()
    }
    total_q = _exam_total_questions(exam)
    missing_list = [
        {"student_id": s.id, "student_name": s.full_name, "student_code": s.student_code, "reason": "Paper not yet generated"}
        for s in active_students
        if s.id not in ready_papers or ready_papers[s.id].question_count != total_q
    ]
    all_ready = len(active_students) > 0 and len(missing_list) == 0
    if bool(exam.papers_ready) != all_ready:
        exam.papers_ready = all_ready
        db.commit()

    latest_job = (
        db.query(ExamGenerationJob)
        .filter(ExamGenerationJob.exam_id == exam.id)
        .order_by(ExamGenerationJob.created_at.desc())
        .first()
    )
    targets = compute_shared_bank_targets(
        exam,
        len(active_students),
        reserve_ratio=float(getattr(exam, "paper_reserve_ratio", 1.5) or 1.5),
    )

    readiness = compute_question_bank_readiness(
        db,
        exam,
        num_students=len(active_students),
        reserve_ratio=float(getattr(exam, "paper_reserve_ratio", 1.5) or 1.5),
    )
    compliance = evaluate_exam_syllabus_compliance(db, exam, persist=True)

    if latest_job:
        if latest_job.status == "running":
            last_log = (
                db.query(ExamGenerationLog)
                .filter(ExamGenerationLog.job_id == latest_job.id)
                .order_by(ExamGenerationLog.created_at.desc())
                .first()
            )
            last_activity = (
                (last_log.created_at if last_log else None)
                or latest_job.updated_at
                or latest_job.started_at
                or latest_job.created_at
            )
            if last_activity is not None:
                if last_activity.tzinfo is None:
                    last_activity = last_activity.replace(tzinfo=timezone.utc)
                if (datetime.now(timezone.utc) - last_activity).total_seconds() > 180:
                    latest_job.status = "partial_failed" if valid_bank_cnt > 0 else "failed"
                    latest_job.completed_at = datetime.now(timezone.utc)
                    if not latest_job.error_message:
                        latest_job.error_message = (
                            "Generation worker stopped before completion (server restart or timeout). "
                            "Click 'Generate Missing Questions' to resume."
                        )
                    db.commit()
                    db.refresh(latest_job)

        out = _serialize_generation_job(latest_job, exam)
        if not out["failed_students"] and missing_list and latest_job.status != "running":
            out["failed_students"] = missing_list
        out["live_validated_questions"] = valid_bank_cnt
        out["live_ready_papers"] = len(ready_papers)
        out["live_assigned_students"] = len(active_students)
        out["bank_targets"] = targets
        out["readiness"] = readiness
        out["compliance_report"] = compliance
        return out

    return {
        "job_id": None,
        "exam_id": exam.id,
        "exam_title": exam.title,
        "status": "ready" if all_ready else "not_started",
        "question_bank_version": bank_ver,
        "provider_selected": exam.selected_ai_provider,
        "model_selected": exam.selected_ai_model,
        "provider_used": None,
        "total_required_bank_questions": sum(targets.values()),
        "questions_generated": valid_bank_cnt,
        "questions_validated": valid_bank_cnt,
        "questions_reused": valid_bank_cnt,
        "duplicate_questions": 0,
        "rejected_questions": 0,
        "failed_questions": 0,
        "assigned_students_total": len(active_students),
        "papers_generated": len(ready_papers),
        "papers_failed": len(missing_list) if valid_bank_cnt > 0 else 0,
        "failed_students": missing_list if valid_bank_cnt > 0 else [],
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "estimated_cost_usd": 0.0,
        "token_budget": exam.max_tokens_budget,
        "papers_ready": all_ready,
        "error_message": None,
        "live_validated_questions": valid_bank_cnt,
        "live_ready_papers": len(ready_papers),
        "live_assigned_students": len(active_students),
        "bank_targets": targets,
        "readiness": readiness,
        "compliance_report": compliance,
    }


@router.get("/exams/{exam_id}/generation-logs")
def get_exam_generation_logs(
    exam_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ExamGenerationLog)
        .filter(ExamGenerationLog.exam_id == exam_id)
        .order_by(ExamGenerationLog.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": r.id,
            "job_id": r.job_id,
            "provider": r.provider,
            "model": r.model,
            "stage": r.stage,
            "status": r.status,
            "batch_status": getattr(r, "batch_status", None),
            "question_type_target": getattr(r, "question_type_target", None),
            "requested_count": int(getattr(r, "requested_count", 0) or 0),
            "generated_count": int(getattr(r, "generated_count", 0) or 0),
            "parsed_count": int(getattr(r, "parsed_count", 0) or 0),
            "validated_count": int(getattr(r, "validated_count", 0) or 0),
            "duplicate_count": int(getattr(r, "duplicate_count", 0) or 0),
            "rejected_count": int(getattr(r, "rejected_count", 0) or 0),
            "saved_count": int(getattr(r, "saved_count", 0) or 0),
            "questions_count": r.questions_count,
            "total_tokens": r.total_tokens,
            "estimated_cost_usd": r.estimated_cost_usd,
            "message": r.message,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/exams/{exam_id}/compliance-report")
def get_exam_compliance_report(
    exam_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Return full pre-publish Syllabus Compliance Report (audits bank + papers against latest syllabus)."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    return evaluate_exam_syllabus_compliance(db, exam, persist=True)


@router.get("/exams/{exam_id}/question-bank")
def get_exam_question_bank(
    exam_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Admin-only preview of shared Question Bank for an examination (re-validated live against latest syllabus)."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    evaluate_exam_syllabus_compliance(db, exam, persist=True)
    bank_ver = int(getattr(exam, "question_bank_version", 1) or 1)
    rows = (
        db.query(QuestionBank)
        .filter(QuestionBank.exam_id == exam.id, QuestionBank.question_bank_version == bank_ver)
        .order_by(QuestionBank.sort_order.asc(), QuestionBank.question_type.asc(), QuestionBank.created_at.asc())
        .all()
    )
    usage_rows = db.query(StudentExamPaperQuestion.question_id).filter(StudentExamPaperQuestion.exam_id == exam.id).all()
    usage_counts: Dict[str, int] = {}
    for (qid,) in usage_rows:
        usage_counts[qid] = usage_counts.get(qid, 0) + 1

    return [
        {
            "id": q.id,
            "question_bank_version": getattr(q, "question_bank_version", 1),
            "sort_order": int(getattr(q, "sort_order", 0) or 0),
            "topic": q.topic,
            "difficulty": q.difficulty,
            "question_type": q.question_type,
            "question_text": q.question_text,
            "code_snippet": q.code_snippet,
            "marks": q.marks,
            "options": q.options,
            "correct_answer": q.correct_answer,
            "explanation": q.explanation,
            "constraints": getattr(q, "constraints", None),
            "input_description": getattr(q, "input_description", None),
            "output_description": getattr(q, "output_description", None),
            "starter_code": q.starter_code,
            "reference_solution": getattr(q, "reference_solution", None),
            "public_test_cases": q.public_test_cases,
            "hidden_test_cases": q.hidden_test_cases,
            "validation_status": getattr(q, "validation_status", "valid"),
            "validation_summary": getattr(q, "validation_summary", {}) or {},
            "paper_usage_count": usage_counts.get(q.id, 0),
            "created_at": q.created_at,
        }
        for q in rows
    ]


@router.put("/exams/{exam_id}/questions/{question_id}")
def update_exam_bank_question(
    exam_id: str,
    question_id: str,
    payload: ExamBankQuestionUpdate,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Admin edit + curriculum/sandbox re-validation of an exam bank question before live attempts."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    q = db.query(QuestionBank).filter(QuestionBank.id == question_id, QuestionBank.exam_id == exam_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found in exam bank.")
    if db.query(ExamAttempt).filter(ExamAttempt.exam_id == exam_id).count() > 0:
        raise HTTPException(status_code=400, detail="Cannot edit exam questions after student attempts have started.")

    prev_topics = list(exam.syllabus_topics or [])
    prev_lang = getattr(exam, "coding_language", "python") or "python"
    data = payload.model_dump(exclude_unset=True)
    for k in ("public_test_cases", "hidden_test_cases"):
        if k in data and data[k] is not None:
            data[k] = [dict(tc) if isinstance(tc, dict) else tc.model_dump() for tc in data[k]]
    for field, val in data.items():
        setattr(q, field, val)

    if q.question_type in ("mcq", "output_based"):
        if not q.options or len(q.options) < 2:
            raise HTTPException(status_code=400, detail="Objective questions require at least 2 options.")
        if not q.correct_answer or q.correct_answer not in q.options:
            raise HTTPException(status_code=400, detail="Correct answer must match one of the options.")
    elif q.question_type == "coding":
        pub = list(q.public_test_cases or [])
        hid = list(q.hidden_test_cases or [])
        if not pub and not hid:
            raise HTTPException(status_code=400, detail="Coding question requires at least one test case.")
        io_err = _validate_coding_io_format(pub, hid)
        if io_err:
            raise HTTPException(status_code=400, detail=io_err)
        q.starter_code = sanitize_coding_starter_code(q.starter_code, q.reference_solution)

    curr_ok, curr_err, summary = validate_question_curriculum_and_difficulty(
        language=getattr(exam, "coding_language", "python") or "python",
        selected_topics=list(exam.syllabus_topics or []),
        difficulty=q.difficulty,
        question_type=q.question_type,
        question_text=q.question_text,
        topic=q.topic,
        code_snippet=q.code_snippet,
        reference_solution=q.reference_solution,
        starter_code=q.starter_code,
        input_format=q.input_description or "",
        output_format=q.output_description or "",
        test_cases=[*(q.public_test_cases or []), *(q.hidden_test_cases or [])],
    )
    if not curr_ok and exam.syllabus_topics:
        raise HTTPException(status_code=400, detail=f"Curriculum check failed: {curr_err}")

    if q.question_type == "coding" and q.reference_solution and q.reference_solution.strip():
        ok, ref_err = validate_coding_reference_solution(
            q.reference_solution,
            list(q.public_test_cases or []),
            list(q.hidden_test_cases or []),
        )
        if not ok:
            raise HTTPException(status_code=400, detail=ref_err)

    q.validation_summary = summary
    q.question_fingerprint = compute_question_fingerprint(q.question_text, q.code_snippet)
    q.validation_status = "valid"
    q.syllabus_topic_verified = True
    q.is_approved = True
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="exam_question_updated",
        exam_id=exam.id,
        target_type="question",
        target_id=q.id,
    ))
    db.commit()
    db.refresh(q)
    return {
        "updated": True,
        "id": q.id,
        "question_text": q.question_text,
        "validation_summary": q.validation_summary,
    }


@router.delete("/exams/{exam_id}/questions/{question_id}")
def delete_exam_bank_question(
    exam_id: str,
    question_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Remove a question from an unstarted exam's shared question bank."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    q = db.query(QuestionBank).filter(QuestionBank.id == question_id, QuestionBank.exam_id == exam_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found.")
    if db.query(ExamAttempt).filter(ExamAttempt.exam_id == exam_id).count() > 0:
        raise HTTPException(status_code=400, detail="Cannot delete exam questions after student attempts have started.")
    db.query(StudentExamPaperQuestion).filter(StudentExamPaperQuestion.question_id == q.id).delete()
    db.query(ExamQuestionAllocation).filter(ExamQuestionAllocation.question_id == q.id).delete()
    db.delete(q)
    exam.papers_ready = False
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="exam_question_deleted",
        exam_id=exam.id,
        target_type="question",
        target_id=question_id,
    ))
    db.commit()
    return {"deleted": True, "id": question_id}


@router.post("/exams/{exam_id}/question-bank/reorder")
def reorder_exam_bank_questions(
    exam_id: str,
    payload: ExamBankReorderRequest,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Persist display sort_order across QuestionBank items for exam preview & ordering."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    q_map = {
        q.id: q
        for q in db.query(QuestionBank).filter(QuestionBank.exam_id == exam.id).all()
    }
    for idx, qid in enumerate(payload.question_ids, start=1):
        if qid in q_map:
            q_map[qid].sort_order = idx
    db.commit()
    return {"reordered": True, "count": len(payload.question_ids)}


@router.post("/exams/{exam_id}/questions/{question_id}/regenerate")
def regenerate_bank_question(
    exam_id: str,
    question_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Regenerate an individual QuestionBank entry using configured AI providers (blocked if live attempts exist)."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    q = db.query(QuestionBank).filter(QuestionBank.id == question_id, QuestionBank.exam_id == exam_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found in exam bank.")
    started_attempts = db.query(ExamAttempt).filter(ExamAttempt.exam_id == exam_id).count()
    if started_attempts > 0:
        raise HTTPException(status_code=400, detail="Cannot modify shared bank questions after student attempts have started.")

    chain = get_ordered_provider_chain(db, preferred_provider=exam.selected_ai_provider, preferred_model=exam.selected_ai_model)
    if not chain:
        raise HTTPException(status_code=503, detail="No enabled AI provider available to regenerate this question.")

    qt = q.question_type if q.question_type in ("mcq", "output_based", "coding") else "mcq"
    latest_topics = list(exam.syllabus_topics or [])
    exam_enabled_types = {
        t for t, c in (
            ("mcq", getattr(exam, "mcq_count", 0)),
            ("output_based", getattr(exam, "output_count", 0)),
            ("coding", getattr(exam, "coding_count", 0)),
        )
        if int(c or 0) > 0
    } | {qt}
    req = AIGenerateRequest(
        course_name=exam.course_name,
        coding_language=getattr(exam, "coding_language", "python") or "python",
        completed_topics=latest_topics or [q.topic],
        strict_curriculum=bool(latest_topics),
        syllabus_text=exam.syllabus_text,
        difficulty=q.difficulty if q.difficulty in ("easy", "medium", "hard") else "medium",
        mcq_count=1 if qt == "mcq" else 0,
        output_count=1 if qt == "output_based" else 0,
        coding_count=1 if qt == "coding" else 0,
        total_marks=q.marks,
        additional_instructions=f"Generate one fresh replacement question strictly aligned with latest syllabus ({', '.join(latest_topics) or q.topic}). Avoid repeating: {q.question_text[:80]}",
    )

    last_err = ""
    for prov_cfg in chain:
        try:
            res = generate_questions_from_syllabus(
                req,
                provider_override=prov_cfg["provider"],
                api_key_override=prov_cfg["api_key"],
                model_override=_resolve_model_for_provider(prov_cfg["provider"], prov_cfg.get("model") or ""),
                base_url_override=prov_cfg.get("base_url") or "",
                avoid_stems=[q.question_text],
                strict=True,
                allowed_topics=latest_topics,
                allowed_types=exam_enabled_types,
            )
            matching = [cand for cand in res["questions"] if cand.get("question_type") == qt]
            if not matching:
                raise ValueError(f"Provider did not return a replacement '{qt}' question.")
            item = matching[0]

            # Explicit Stage A-H curriculum & code validation before updating QuestionBank
            curr_ok, curr_err, curr_summary = validate_question_curriculum_and_difficulty(
                language=getattr(exam, "coding_language", "python") or "python",
                selected_topics=latest_topics,
                difficulty=q.difficulty if q.difficulty in ("easy", "medium", "hard") else "medium",
                question_type=qt,
                question_text=item["question_text"],
                topic=item.get("topic") or q.topic,
                code_snippet=item.get("code_snippet"),
                reference_solution=item.get("reference_solution"),
                starter_code=item.get("starter_code"),
                input_format=item.get("input_description") or "",
                output_format=item.get("output_description") or "",
                test_cases=[
                    *(item.get("public_test_cases") or []),
                    *(item.get("hidden_test_cases") or []),
                ],
            )
            if not curr_ok:
                raise ValueError(f"Regenerated question failed syllabus compliance: {curr_err}")

            q.topic = item.get("topic") or q.topic
            q.question_text = item["question_text"]
            q.code_snippet = item.get("code_snippet")
            q.options = list(item.get("options") or [])
            q.correct_answer = item.get("correct_answer")
            q.explanation = item.get("explanation")
            q.starter_code = item.get("starter_code")
            q.reference_solution = item.get("reference_solution")
            q.constraints = item.get("constraints")
            q.input_description = item.get("input_description")
            q.output_description = item.get("output_description")
            q.public_test_cases = list(item.get("public_test_cases") or [])
            q.hidden_test_cases = list(item.get("hidden_test_cases") or [])
            q.question_fingerprint = compute_question_fingerprint(q.question_text, q.code_snippet)
            q.question_bank_version = int(getattr(exam, "question_bank_version", 1) or 1)
            q.validation_status = "valid"
            q.syllabus_topic_verified = True
            q.validation_summary = curr_summary
            q.is_approved = True
            db.add(ExamGenerationLog(
                exam_id=exam.id,
                provider=prov_cfg["provider"],
                model=prov_cfg.get("model"),
                stage="regenerate_question",
                status="success",
                questions_count=1,
                message=f"Replaced question {q.id[:8]} ({qt})",
            ))
            db.add(SecurityAuditLog(
                actor_role="admin",
                actor_id=admin.id,
                actor_identifier=admin.email,
                event_type="question_regenerated",
                exam_id=exam.id,
                target_type="question",
                target_id=q.id,
            ))
            db.commit()
            db.refresh(q)
            return {"regenerated": True, "question_id": q.id, "question_text": q.question_text, "provider": prov_cfg["provider"]}
        except (AIProviderError, ValueError, Exception) as exc:  # noqa: BLE001
            last_err = getattr(exc, "user_message", None) or str(exc)
            continue

    raise HTTPException(status_code=502, detail=f"Failed to regenerate question: {last_err}")


@router.get("/exams/{exam_id}/papers")
def list_exam_student_papers(
    exam_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """List pre-generated StudentExamPapers with version, immutability status, and question summaries."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")

    papers = (
        db.query(StudentExamPaper)
        .filter(StudentExamPaper.exam_id == exam.id, StudentExamPaper.is_active.is_(True))
        .order_by(StudentExamPaper.generated_at.desc())
        .all()
    )
    students_map = {s.id: s for s in db.query(Student).filter(Student.id.in_([p.student_id for p in papers])).all()} if papers else {}
    attempts_map = {
        a.student_id: a
        for a in db.query(ExamAttempt).filter(ExamAttempt.exam_id == exam.id).all()
    }
    return [
        {
            "paper_id": p.id,
            "exam_id": p.exam_id,
            "student_id": p.student_id,
            "student_name": students_map[p.student_id].full_name if p.student_id in students_map else "Unknown",
            "student_code": students_map[p.student_id].student_code if p.student_id in students_map else "",
            "paper_version": p.paper_version,
            "question_bank_version": p.question_bank_version,
            "status": p.status,
            "question_count": p.question_count,
            "total_marks": p.total_marks,
            "provider_used": p.provider_used,
            "generated_at": p.generated_at,
            "attempt_started": p.student_id in attempts_map,
            "attempt_status": attempts_map[p.student_id].status if p.student_id in attempts_map else "not_started",
        }
        for p in papers
    ]


@router.get("/exams/{exam_id}/papers/{paper_id}")
def preview_student_exam_paper(
    exam_id: str,
    paper_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Admin-only preview of an individual pre-generated student paper."""
    paper = db.query(StudentExamPaper).filter(StudentExamPaper.id == paper_id, StudentExamPaper.exam_id == exam_id).first()
    if not paper:
        raise HTTPException(status_code=404, detail="Student paper not found.")
    student = db.query(Student).filter(Student.id == paper.student_id).first()
    pqs = (
        db.query(StudentExamPaperQuestion)
        .filter(StudentExamPaperQuestion.paper_id == paper.id)
        .order_by(StudentExamPaperQuestion.question_order.asc())
        .all()
    )
    q_map = {
        q.id: q
        for q in db.query(QuestionBank).filter(QuestionBank.id.in_([pq.question_id for pq in pqs])).all()
    } if pqs else {}

    questions_out = []
    for pq in pqs:
        q = q_map.get(pq.question_id)
        if not q:
            continue
        ordered_opts = [q.options[i] for i in pq.option_order] if q.options and pq.option_order and len(pq.option_order) == len(q.options) else list(q.options or [])
        questions_out.append({
            "question_order": pq.question_order,
            "question_id": q.id,
            "question_type": q.question_type,
            "difficulty": q.difficulty,
            "topic": q.topic,
            "marks": pq.allocated_marks,
            "question_text": q.question_text,
            "code_snippet": q.code_snippet,
            "options": ordered_opts,
            "correct_answer": q.correct_answer,
            "reference_solution": getattr(q, "reference_solution", None),
        })

    return {
        "paper_id": paper.id,
        "exam_id": paper.exam_id,
        "student_id": paper.student_id,
        "student_name": student.full_name if student else "Unknown",
        "student_code": student.student_code if student else "",
        "paper_version": paper.paper_version,
        "question_bank_version": paper.question_bank_version,
        "status": paper.status,
        "generated_at": paper.generated_at,
        "questions": questions_out,
    }


@router.post("/exams/{exam_id}/students/{student_id}/regenerate-paper")
def regenerate_student_paper_endpoint(
    exam_id: str,
    student_id: str,
    payload: RegenerateStudentPaperRequest = Body(default=RegenerateStudentPaperRequest()),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Regenerate a specific student's paper before they start the exam, invalidating prior version."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")
    try:
        paper = regenerate_single_student_paper(
            db,
            exam=exam,
            student=student,
            reason=payload.reason or "Admin manual paper regeneration",
            admin=admin,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "paper_id": paper.id,
        "student_id": student.id,
        "paper_version": paper.paper_version,
        "status": paper.status,
        "generated_at": paper.generated_at,
    }


@router.get("/exams/{exam_id}/allocations")
def preview_exam_allocations(
    exam_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Returns per-student dynamic allocation summary without exposing generated question lists."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")

    assignments = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).all()
    rows = []
    for a in assignments:
        student = db.query(Student).filter(Student.id == a.student_id).first()
        if not student:
            continue
        alloc_cnt = (
            db.query(ExamQuestionAllocation)
            .filter(
                ExamQuestionAllocation.exam_id == exam.id,
                ExamQuestionAllocation.student_id == student.id,
            )
            .count()
        )
        attempt = (
            db.query(ExamAttempt)
            .filter(ExamAttempt.exam_id == exam.id, ExamAttempt.student_id == student.id)
            .order_by(ExamAttempt.attempt_number.desc())
            .first()
        )
        ai_log = (
            db.query(AIGenerationLog)
            .filter(AIGenerationLog.exam_id == exam.id, AIGenerationLog.student_id == student.id)
            .order_by(AIGenerationLog.created_at.desc())
            .first()
        )
        code_rec = (
            db.query(ExamAccessCode)
            .filter(ExamAccessCode.exam_id == exam.id, ExamAccessCode.student_id == student.id)
            .first()
        )
        rows.append({
            "student_id": student.id,
            "student_name": student.full_name,
            "student_code": student.student_code,
            "email": student.email,
            "camera_proctoring_enabled": bool(getattr(a, "camera_proctoring_enabled", True)),
            "access_code_issued": bool(code_rec),
            "access_code_used": bool(code_rec and code_rec.is_used),
            "access_code_active": bool(code_rec and code_rec.is_active),
            "access_code_locked": bool(code_rec and code_rec.locked_until and code_rec.locked_until > datetime.now(timezone.utc)),
            "questions_generated": alloc_cnt,
            "attempt_id": attempt.id if attempt else None,
            "attempt_status": attempt.status if attempt else "not_started",
            "warning_count": attempt.warning_count if attempt else 0,
            "camera_status": attempt.camera_status if attempt else "unknown",
            "face_status": attempt.face_status if attempt else "unknown",
            "lighting_status": attempt.lighting_status if attempt else "unknown",
            "fullscreen_active": attempt.fullscreen_active if attempt else False,
            "flagged_for_review": attempt.flagged_for_review if attempt else False,
            "last_activity_at": attempt.last_activity_at if attempt else None,
            "ai_provider": ai_log.provider if ai_log else None,
            "ai_status": ai_log.status if ai_log else "pending_start",
            "ai_tokens_used": ai_log.total_tokens if ai_log else 0,
        })

    total_active_students = db.query(Student).filter(Student.is_active.is_(True)).count()
    cam_enabled_cnt = sum(1 for r in rows if r["camera_proctoring_enabled"])
    return {
        "exam_id": exam.id,
        "mode": "on_demand",
        "total_assigned": len(rows),
        "allocated_students": sum(1 for r in rows if r["questions_generated"] > 0),
        "summary": {
            "total_active_students": total_active_students,
            "assigned_count": len(rows),
            "excluded_count": max(0, total_active_students - len(rows)),
            "camera_enabled_count": cam_enabled_cnt,
            "camera_disabled_count": len(rows) - cam_enabled_cnt,
        },
        "allocations": rows,
    }


@router.get("/exams/{exam_id}/assignments")
def get_exam_assignments(
    exam_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return preview_exam_allocations(exam_id=exam_id, _admin=_admin, db=db)


@router.put("/exams/{exam_id}/assignments")
def update_exam_assignments(
    exam_id: str,
    payload: ExamAssignmentsPutRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Assign exam to all active students, batches, or individuals, with exclusions and per-student proctoring flags."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")

    exam.batch_ids = list(dict.fromkeys(payload.batch_ids or []))
    exam.batch_id = exam.batch_ids[0] if exam.batch_ids else None
    assigned_cnt = _sync_exam_assignments(
        db,
        exam,
        exam.batch_id,
        exam.batch_ids,
        payload.student_ids,
        excluded_student_ids=payload.excluded_student_ids,
        proctoring_student_ids=payload.proctoring_enabled_student_ids,
        assign_all=payload.assign_all,
        default_camera_proctoring=payload.default_camera_proctoring,
    )
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="students_assigned",
        exam_id=exam.id,
        target_type="exam",
        target_id=exam.id,
        details={"assigned_count": assigned_cnt, "assign_all": payload.assign_all},
    ))
    db.commit()
    return preview_exam_allocations(exam_id=exam_id, _admin=admin, db=db)


@router.put("/exams/{exam_id}/proctoring-students")
def update_exam_proctoring_students(
    exam_id: str,
    payload: ExamProctoringStudentsPutRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Toggle camera proctoring per individual assigned student (supports mixed Proctored & Non-Proctored students)."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")

    assignments = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).all()
    if not assignments:
        raise HTTPException(status_code=400, detail="Assign at least one student before configuring per-student proctoring.")

    updated_cnt = 0
    for a in assignments:
        if payload.select_all is not None:
            new_val = bool(payload.select_all)
        elif a.student_id in payload.student_settings:
            new_val = bool(payload.student_settings[a.student_id])
        else:
            continue
        if bool(getattr(a, "camera_proctoring_enabled", True)) != new_val:
            a.camera_proctoring_enabled = new_val
            updated_cnt += 1
        elif payload.select_all is not None or a.student_id in payload.student_settings:
            a.camera_proctoring_enabled = new_val

        # Also update any active in-progress attempt so runtime monitoring immediately reflects admin toggle
        active_att = (
            db.query(ExamAttempt)
            .filter(ExamAttempt.exam_id == exam.id, ExamAttempt.student_id == a.student_id, ExamAttempt.status == "in_progress")
            .first()
        )
        if active_att:
            effective = bool(getattr(exam, "require_camera_proctoring", True)) and new_val
            active_att.camera_proctoring_required = effective
            if not effective:
                active_att.camera_status = "not_applicable"
                active_att.face_status = "not_applicable"
                active_att.lighting_status = "not_applicable"

    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="proctoring_students_updated",
        exam_id=exam.id,
        target_type="exam",
        target_id=exam.id,
        details={"updated_count": updated_cnt, "select_all": payload.select_all},
    ))
    db.commit()
    return preview_exam_allocations(exam_id=exam_id, _admin=admin, db=db)


# --- Excel-Based Access Code Generation, View, Export & Instructions ---

@router.post("/exams/{exam_id}/codes/generate")
def generate_exam_codes_endpoint(
    exam_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Idempotently generate unique access codes for all eligible students without sending email."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    summary = ensure_exam_access_codes(
        db,
        exam,
        force_regenerate=False,
        actor_id=admin.id,
        actor_email=admin.email,
    )
    if summary["total_eligible"] == 0:
        raise HTTPException(status_code=400, detail="Assign at least one eligible student before generating codes.")
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="codes_generated",
        exam_id=exam.id,
        target_type="exam",
        target_id=exam.id,
        details={"newly_generated": summary["newly_generated"], "reused_existing": summary["reused_existing"]},
    ))
    db.commit()
    return {
        **summary,
        "summary": get_exam_access_codes_summary(db, exam),
    }


@router.get("/exams/{exam_id}/codes")
def list_exam_access_codes(
    exam_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Admin-only view of all student access codes & status summary for this exam."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    return get_exam_access_codes_summary(db, exam)


@router.get("/exams/{exam_id}/codes/excel")
def download_student_codes_excel(
    exam_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Download formatted BrightInfoTech_[ExamName]_Student_Codes.xlsx without regenerating codes."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    inst = db.query(InstituteSettings).first()
    inst_name = inst.institute_name if inst else "BrightInfoTech"
    try:
        xlsx_bytes = build_student_codes_excel(
            db,
            exam,
            institute_name=inst_name,
            portal_url=get_settings().FRONTEND_URL,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="report_downloaded",
        exam_id=exam.id,
        target_type="exam_codes_excel",
        target_id=exam.id,
    ))
    db.commit()

    safe_name = sanitize_exam_filename(exam.title)
    filename = f"BrightInfoTech_{safe_name}_Student_Codes.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/exams/{exam_id}/instructions-pdf")
def download_student_instructions_pdf(
    exam_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Download standalone student instructions PDF for sharing alongside the Excel codes sheet."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    inst = db.query(InstituteSettings).first()
    inst_name = inst.institute_name if inst else "BrightInfoTech"
    pdf_bytes = build_student_instructions_pdf(
        exam,
        institute_name=inst_name,
        portal_url=get_settings().FRONTEND_URL,
    )
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="report_downloaded",
        exam_id=exam.id,
        target_type="student_instructions_pdf",
        target_id=exam.id,
    ))
    db.commit()
    safe_name = sanitize_exam_filename(exam.title)
    filename = f"BrightInfoTech_{safe_name}_Student_Instructions.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- Detailed Examination & AI Proctoring Reports + Evidence Review ---

@router.get("/exams/{exam_id}/reports")
def get_exam_full_reports(
    exam_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    report_data = build_full_exam_report(db, exam)
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="proctoring_report_viewed",
        exam_id=exam.id,
        target_type="exam_report",
        target_id=exam.id,
    ))
    db.commit()
    return report_data


@router.get("/exams/{exam_id}/reports/excel")
def export_exam_full_report_excel(
    exam_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    inst = db.query(InstituteSettings).first()
    report_data = build_full_exam_report(db, exam)
    xlsx_bytes = build_exam_report_excel(
        report_data,
        institute_name=inst.institute_name if inst else "BrightInfoTech",
    )
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="report_downloaded",
        exam_id=exam.id,
        target_type="exam_report_excel",
        target_id=exam.id,
    ))
    db.commit()
    safe_name = sanitize_exam_filename(exam.title)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="BrightInfoTech_{safe_name}_Full_Report.xlsx"'},
    )


@router.get("/exams/{exam_id}/reports/pdf")
def export_exam_full_report_pdf(
    exam_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    inst = db.query(InstituteSettings).first()
    report_data = build_full_exam_report(db, exam)
    pdf_bytes = build_exam_summary_pdf(
        report_data,
        institute_name=inst.institute_name if inst else "BrightInfoTech",
    )
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="report_downloaded",
        exam_id=exam.id,
        target_type="exam_report_pdf",
        target_id=exam.id,
    ))
    db.commit()
    safe_name = sanitize_exam_filename(exam.title)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="BrightInfoTech_{safe_name}_Summary_Report.pdf"'},
    )


@router.get("/exams/{exam_id}/students/{student_id}/report-pdf")
def export_individual_student_report_pdf(
    exam_id: str,
    student_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    inst = db.query(InstituteSettings).first()
    report_data = build_full_exam_report(db, exam)
    stu_row = next((s for s in report_data["students"] if s["student_id"] == student_id), None)
    if not stu_row:
        raise HTTPException(status_code=404, detail="Student report not found for this exam.")
    pdf_bytes = build_individual_student_report_pdf(
        report_data,
        stu_row,
        institute_name=inst.institute_name if inst else "BrightInfoTech",
    )
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="report_downloaded",
        exam_id=exam.id,
        target_type="student_proctoring_pdf",
        target_id=student_id,
    ))
    db.commit()
    safe_stu = sanitize_exam_filename(stu_row["registration_id"] or stu_row["student_name"])
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="BrightInfoTech_{safe_stu}_Report.pdf"'},
    )


@router.get("/exams/{exam_id}/attempts/{attempt_id}/evidence")
def list_attempt_proctoring_evidence(
    exam_id: str,
    attempt_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ProctoringEvidence)
        .filter(ProctoringEvidence.exam_id == exam_id, ProctoringEvidence.attempt_id == attempt_id)
        .order_by(ProctoringEvidence.captured_at.desc())
        .limit(50)
        .all()
    )
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="proctoring_evidence_viewed",
        exam_id=exam_id,
        target_type="attempt",
        target_id=attempt_id,
    ))
    db.commit()
    return [
        {
            "id": r.id,
            "event_type": r.event_type,
            "image_data_url": r.image_data_url,
            "captured_at": r.captured_at,
            "expires_at": r.expires_at,
        }
        for r in rows
    ]


@router.delete("/exams/{exam_id}/evidence/purge")
def purge_exam_evidence(
    exam_id: str,
    force_all: bool = Query(default=False),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    now_utc = datetime.now(timezone.utc)
    q = db.query(ProctoringEvidence).filter(ProctoringEvidence.exam_id == exam_id)
    if not force_all:
        q = q.filter(ProctoringEvidence.expires_at <= now_utc)
    deleted_cnt = q.delete()
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="evidence_purged",
        exam_id=exam_id,
        target_type="exam",
        target_id=exam_id,
        details={"deleted_count": deleted_cnt, "force_all": force_all},
    ))
    db.commit()
    return {"deleted_count": deleted_cnt}


# --- Access Code Revocation & Regeneration ---

@router.post("/exams/{exam_id}/students/{student_id}/revoke-access")
def revoke_student_exam_access(
    exam_id: str,
    student_id: str,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    now_utc = datetime.now(timezone.utc)
    code_rec = (
        db.query(ExamAccessCode)
        .filter(ExamAccessCode.exam_id == exam_id, ExamAccessCode.student_id == student_id)
        .first()
    )
    if code_rec:
        code_rec.is_active = False
        code_rec.revoked_at = now_utc

    active_att = (
        db.query(ExamAttempt)
        .filter(
            ExamAttempt.exam_id == exam_id,
            ExamAttempt.student_id == student_id,
            ExamAttempt.status == "in_progress",
        )
        .first()
    )
    if active_att:
        active_att.status = "revoked"
        active_att.submitted_at = now_utc

    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="access_revoked",
        exam_id=exam_id,
        details={"student_id": student_id},
    ))
    db.commit()
    return {"revoked": True, "exam_id": exam_id, "student_id": student_id}


@router.post("/exams/{exam_id}/students/{student_id}/regenerate-code")
def regenerate_student_exam_code(
    exam_id: str,
    student_id: str,
    _payload: RegenerateCodeRequest = Body(default=RegenerateCodeRequest()),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    return _issue_codes_and_send_for_exam(
        db,
        exam,
        student_ids=[student_id],
        force_regenerate=True,
        actor_id=admin.id,
        actor_email=admin.email,
    )


# --- Monitoring & Statistics ---

@router.get("/exams/{exam_id}/monitoring")
def get_exam_monitoring(
    exam_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    sync_expired_exams(db, exam_id=exam_id)
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    warning_threshold = exam.warning_threshold
    assignments = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam_id).all()
    assignment_map = {a.student_id: a for a in assignments}
    attempts = db.query(ExamAttempt).filter(ExamAttempt.exam_id == exam_id).order_by(ExamAttempt.attempt_number.desc()).all()
    latest_attempt_by_student: Dict[str, ExamAttempt] = {}
    for att in attempts:
        if att.student_id not in latest_attempt_by_student:
            latest_attempt_by_student[att.student_id] = att

    exam_cam_on = bool(getattr(exam, "require_camera_proctoring", True))

    def _compute_dashboard_status(att: Optional[ExamAttempt], cam_req: bool) -> str:
        if att:
            is_alert = bool(att.flagged_for_review or att.warning_count >= warning_threshold)
            if is_alert:
                return "alert_for_review"
            if att.status in ("submitted", "auto_submitted", "evaluated", "completed"):
                return "completed"
            if not cam_req:
                return "non_proctored"
            if att.camera_status in ("denied", "stopped", "unknown", "pending"):
                return "pending_permission"
            return "active"
        return "proctored" if cam_req else "non_proctored"

    rows = []
    for att in attempts:
        student = db.query(Student).filter(Student.id == att.student_id).first()
        assign = assignment_map.get(att.student_id)
        cam_req = exam_cam_on and bool(getattr(assign, "camera_proctoring_enabled", True)) and bool(
            getattr(att, "camera_proctoring_required", True)
        )
        events = (
            db.query(ExamMonitoringEvent)
            .filter(ExamMonitoringEvent.attempt_id == att.id)
            .order_by(ExamMonitoringEvent.occurred_at.desc())
            .all()
        )
        flagged = bool(att.flagged_for_review or att.warning_count >= warning_threshold)
        rows.append({
            "attempt_id": att.id,
            "student_id": att.student_id,
            "student_name": student.full_name if student else "Unknown",
            "student_code": student.student_code if student else "",
            "status": att.status,
            "camera_proctoring_enabled": cam_req,
            "proctoring_mode": "proctored" if cam_req else "non_proctored",
            "dashboard_status": _compute_dashboard_status(att, cam_req),
            "camera_consent_given": att.camera_consent_given if cam_req else False,
            "camera_status": att.camera_status if cam_req else "not_applicable",
            "face_status": att.face_status if cam_req else "not_applicable",
            "lighting_status": att.lighting_status if cam_req else "not_applicable",
            "fullscreen_active": att.fullscreen_active,
            "last_activity_at": att.last_activity_at,
            "warning_count": att.warning_count,
            "warning_threshold": warning_threshold,
            "tab_switch_count": int(getattr(att, "tab_switch_count", 0) or 0),
            "flagged": flagged,
            "started_at": att.started_at,
            "expires_at": att.expires_at,
            "submitted_at": att.submitted_at,
            "events": [
                {
                    "id": ev.id,
                    "event_type": ev.event_type,
                    "details": ev.details,
                    "confidence_score": float(getattr(ev, "confidence_score", 1.0) or 1.0),
                    "review_status": getattr(ev, "review_status", "pending") or "pending",
                    "review_notes": getattr(ev, "review_notes", None),
                    "reviewed_at": getattr(ev, "reviewed_at", None),
                    "occurred_at": ev.occurred_at,
                }
                for ev in events[:50]
            ],
        })

    student_summaries = []
    assigned_student_ids = list(dict.fromkeys([*(assignment_map.keys()), *(latest_attempt_by_student.keys())]))
    students_map = {
        s.id: s
        for s in db.query(Student).filter(Student.id.in_(assigned_student_ids)).all()
    } if assigned_student_ids else {}

    counts = {
        "total_assigned": len(assigned_student_ids),
        "proctored_count": 0,
        "non_proctored_count": 0,
        "pending_permission_count": 0,
        "active_count": 0,
        "completed_count": 0,
        "alert_count": 0,
    }
    for sid in assigned_student_ids:
        st = students_map.get(sid)
        assign = assignment_map.get(sid)
        att = latest_attempt_by_student.get(sid)
        cam_req = exam_cam_on and bool(getattr(assign, "camera_proctoring_enabled", True))
        if att is not None:
            cam_req = cam_req and bool(getattr(att, "camera_proctoring_required", True))
        dstat = _compute_dashboard_status(att, cam_req)
        if cam_req:
            counts["proctored_count"] += 1
        else:
            counts["non_proctored_count"] += 1
        if dstat == "pending_permission":
            counts["pending_permission_count"] += 1
        elif dstat == "active":
            counts["active_count"] += 1
        elif dstat == "completed":
            counts["completed_count"] += 1
        elif dstat == "alert_for_review":
            counts["alert_count"] += 1

        student_summaries.append({
            "student_id": sid,
            "student_name": st.full_name if st else "Unknown",
            "student_code": st.student_code if st else "",
            "attempt_id": att.id if att else None,
            "attempt_status": att.status if att else "not_started",
            "camera_proctoring_enabled": cam_req,
            "proctoring_mode": "proctored" if cam_req else "non_proctored",
            "dashboard_status": dstat,
            "camera_status": (att.camera_status if att else ("pending" if cam_req else "not_applicable")) if cam_req else "not_applicable",
            "face_status": (att.face_status if att else ("pending" if cam_req else "not_applicable")) if cam_req else "not_applicable",
            "warning_count": att.warning_count if att else 0,
            "tab_switch_count": int(getattr(att, "tab_switch_count", 0) or 0) if att else 0,
            "flagged": dstat == "alert_for_review",
            "last_activity_at": att.last_activity_at if att else None,
        })

    return {
        "exam_id": exam_id,
        "warning_threshold": warning_threshold,
        "summary": counts,
        "students": student_summaries,
        "attempts": rows,
    }


@router.post("/exams/{exam_id}/monitoring/events/{event_id}/review")
def review_monitoring_event(
    exam_id: str,
    event_id: str,
    payload: MonitoringEventReviewRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Admin confirm/dismiss review workflow for automated proctoring alerts."""
    ev = (
        db.query(ExamMonitoringEvent)
        .filter(ExamMonitoringEvent.id == event_id, ExamMonitoringEvent.exam_id == exam_id)
        .first()
    )
    if not ev:
        raise HTTPException(status_code=404, detail="Monitoring event not found.")
    ev.review_status = payload.review_status
    ev.review_notes = payload.review_notes
    ev.reviewed_by = admin.id
    ev.reviewed_at = datetime.now(timezone.utc)

    # If dismissed, check if any other pending/confirmed alerts remain on this attempt
    if payload.review_status == "dismissed" and ev.attempt_id:
        att = db.query(ExamAttempt).filter(ExamAttempt.id == ev.attempt_id).first()
        if att:
            remaining_confirmed_or_pending = (
                db.query(ExamMonitoringEvent)
                .filter(
                    ExamMonitoringEvent.attempt_id == att.id,
                    ExamMonitoringEvent.id != ev.id,
                    ExamMonitoringEvent.review_status.in_(["pending", "confirmed"]),
                    ExamMonitoringEvent.event_type.in_(
                        ["multiple_faces", "prolonged_face_absence", "tab_switch", "camera_stopped", "fullscreen_exit"]
                    ),
                )
                .count()
            )
            if remaining_confirmed_or_pending == 0 and att.warning_count < 3:
                att.flagged_for_review = False

    db.commit()
    return {
        "reviewed": True,
        "event_id": ev.id,
        "review_status": ev.review_status,
        "review_notes": ev.review_notes,
        "reviewed_at": ev.reviewed_at,
    }


@router.get("/exams/{exam_id}/audit-export")
def export_exam_audit_report(
    exam_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Export comprehensive per-exam security, AI token, proctoring, and delivery audit trail."""
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    mon = get_exam_monitoring(exam_id=exam_id, _admin=_admin, db=db)
    sec_logs = (
        db.query(SecurityAuditLog)
        .filter(SecurityAuditLog.exam_id == exam_id)
        .order_by(SecurityAuditLog.created_at.desc())
        .limit(200)
        .all()
    )
    ai_logs = (
        db.query(AIGenerationLog)
        .filter(AIGenerationLog.exam_id == exam_id)
        .order_by(AIGenerationLog.created_at.desc())
        .all()
    )
    return {
        "exam_id": exam.id,
        "exam_title": exam.title,
        "exported_at": datetime.now(timezone.utc),
        "monitoring": mon,
        "security_events": [
            {
                "event_type": s.event_type,
                "actor_role": s.actor_role,
                "actor_identifier": s.actor_identifier,
                "ip_address": s.ip_address,
                "details": s.details,
                "created_at": s.created_at,
            }
            for s in sec_logs
        ],
        "ai_generation": [
            {
                "student_id": a.student_id,
                "provider": a.provider,
                "model": a.model,
                "status": a.status,
                "question_count": a.question_count,
                "from_pool_count": a.from_pool_count,
                "total_tokens": a.total_tokens,
                "estimated_cost_usd": a.estimated_cost_usd,
                "duration_ms": a.duration_ms,
                "created_at": a.created_at,
            }
            for a in ai_logs
        ],
    }


@router.get("/exams/{exam_id}/statistics")
def get_exam_statistics(
    exam_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")

    assignments = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam_id).all()
    total_assigned = len(assignments)
    attempts = db.query(ExamAttempt).filter(ExamAttempt.exam_id == exam_id).all()
    attempted_students = {a.student_id for a in attempts}
    reports = db.query(ResultReport).filter(ResultReport.exam_id == exam_id).all()

    passed_count = sum(1 for r in reports if r.passed)
    failed_count = len(reports) - passed_count
    avg_score = round(sum(r.obtained_marks for r in reports) / len(reports), 2) if reports else 0.0
    avg_pct = round(sum(r.percentage for r in reports) / len(reports), 2) if reports else 0.0
    highest_pct = round(max(r.percentage for r in reports), 2) if reports else 0.0
    lowest_pct = round(min(r.percentage for r in reports), 2) if reports else 0.0
    pass_rate = round((passed_count / len(reports)) * 100.0, 2) if reports else 0.0

    # Aggregate topic & difficulty performance across submissions
    topic_agg: Dict[str, Dict[str, float]] = {}
    diff_agg: Dict[str, Dict[str, float]] = {}
    for rep in reports:
        t_items = (
            rep.topic_breakdown
            if isinstance(rep.topic_breakdown, list)
            else [{"topic": k, **v} for k, v in (rep.topic_breakdown or {}).items()]
        )
        for td in t_items:
            t_name = str(td.get("topic") or "General")
            row = topic_agg.setdefault(t_name, {"earned": 0.0, "possible": 0.0})
            row["earned"] += float(td.get("obtained", td.get("earned", 0.0)))
            row["possible"] += float(td.get("total", td.get("possible", 0.0)))

        d_items = (
            rep.difficulty_breakdown
            if isinstance(rep.difficulty_breakdown, list)
            else [{"difficulty": k, **v} for k, v in (rep.difficulty_breakdown or {}).items()]
        )
        for dd in d_items:
            d_name = str(dd.get("difficulty") or "medium")
            row = diff_agg.setdefault(d_name, {"earned": 0.0, "possible": 0.0})
            row["earned"] += float(dd.get("obtained", dd.get("earned", 0.0)))
            row["possible"] += float(dd.get("total", dd.get("possible", 0.0)))

    topic_summary = {
        k: {
            "earned": round(v["earned"], 2),
            "possible": round(v["possible"], 2),
            "percentage": round((v["earned"] / v["possible"]) * 100.0, 2) if v["possible"] > 0 else 0.0,
        }
        for k, v in topic_agg.items()
    }
    difficulty_summary = {
        k: {
            "earned": round(v["earned"], 2),
            "possible": round(v["possible"], 2),
            "percentage": round((v["earned"] / v["possible"]) * 100.0, 2) if v["possible"] > 0 else 0.0,
        }
        for k, v in diff_agg.items()
    }

    ai_logs = db.query(AIGenerationLog).filter(AIGenerationLog.exam_id == exam_id).all()
    return {
        "exam_id": exam.id,
        "exam_title": exam.title,
        "total_assigned": total_assigned,
        "attempted_count": len(attempted_students),
        "completed_count": len(reports),
        "absent_count": max(0, total_assigned - len(attempted_students)),
        "passed_count": passed_count,
        "failed_count": failed_count,
        "pass_percentage": pass_rate,
        "average_score": avg_score,
        "average_percentage": avg_pct,
        "highest_percentage": highest_pct,
        "lowest_percentage": lowest_pct,
        "topic_summary": topic_summary,
        "difficulty_summary": difficulty_summary,
        "ai_generation": {
            "total_calls": len(ai_logs),
            "success_count": sum(1 for lg in ai_logs if lg.status == "success"),
            "failure_count": sum(1 for lg in ai_logs if lg.status != "success"),
            "fallback_count": sum(1 for lg in ai_logs if lg.used_fallback),
        },
    }


# --- Results & Analytics ---

def _query_filtered_result_rows(
    db: Session,
    *,
    exam_id: Optional[str] = None,
    batch_id: Optional[str] = None,
    search: Optional[str] = None,
) -> List[Dict[str, Any]]:
    query = db.query(ResultReport)
    if exam_id:
        query = query.filter(ResultReport.exam_id == exam_id)
    if batch_id:
        batch_sids = [
            link.student_id
            for link in db.query(BatchStudent).filter(BatchStudent.batch_id == batch_id).all()
        ]
        query = query.filter(ResultReport.student_id.in_(batch_sids)) if batch_sids else query.filter(False)

    reports = query.order_by(ResultReport.generated_at.desc()).all()
    exam_ids = {r.exam_id for r in reports}
    cohort_by_exam: Dict[str, List[ResultReport]] = {}
    if exam_ids:
        for cr in db.query(ResultReport).filter(ResultReport.exam_id.in_(exam_ids)).all():
            cohort_by_exam.setdefault(cr.exam_id, []).append(cr)

    items = []
    for r in reports:
        student = db.query(Student).filter(Student.id == r.student_id).first()
        exam = db.query(Exam).filter(Exam.id == r.exam_id).first()
        if search:
            s_lower = search.lower()
            hay = f"{student.full_name if student else ''} {student.student_code if student else ''} {exam.title if exam else ''}".lower()
            if s_lower not in hay:
                continue
        items.append(
            build_detailed_result_payload(
                db,
                r,
                exam,
                student,
                exam_reports=cohort_by_exam.get(r.exam_id, []),
                include_question_review=True,
            )
        )
    return items


@router.get("/results")
def list_admin_results(
    exam_id: Optional[str] = Query(default=None),
    batch_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return _query_filtered_result_rows(db, exam_id=exam_id, batch_id=batch_id, search=search)


@router.get("/results/export-excel")
def export_admin_results_excel(
    exam_id: Optional[str] = Query(default=None),
    batch_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    rows = _query_filtered_result_rows(db, exam_id=exam_id, batch_id=batch_id, search=search)
    xlsx_bytes = build_results_excel(rows)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="BrightInfoTech_Results.xlsx"'},
    )


@router.post("/exams/{exam_id}/release-results")
def release_exam_results(
    exam_id: str,
    released: bool = Query(default=True),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found.")
    exam.results_released = released
    evaluated_count = db.query(ResultReport).filter(ResultReport.exam_id == exam.id).count()
    db.add(
        SecurityAuditLog(
            actor_role="admin",
            actor_id=admin.id,
            actor_identifier=admin.email,
            event_type="results_released" if released else "results_unpublished",
            exam_id=exam.id,
            target_type="exam",
            target_id=exam.id,
            details={"results_released": released, "evaluated_reports": evaluated_count},
        )
    )
    db.commit()
    return {
        "exam_id": exam.id,
        "results_released": exam.results_released,
        "evaluated_reports": evaluated_count,
    }


@router.get("/results/{attempt_id}/pdf")
def download_admin_result_pdf(
    attempt_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    report = db.query(ResultReport).filter(ResultReport.attempt_id == attempt_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Result report not found.")
    exam = db.query(Exam).filter(Exam.id == report.exam_id).first()
    student = db.query(Student).filter(Student.id == report.student_id).first()
    inst = db.query(InstituteSettings).first()
    pdf_bytes = build_result_pdf(report, exam, student, institute_name=inst.institute_name if inst else "BrightInfoTech")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="result_{student.student_code}_{exam.id[:8]}.pdf"'},
    )
