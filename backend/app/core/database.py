"""SQLAlchemy database engine and session management."""

from typing import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def _create_engine_from_url(database_url: str, *, pool_size: int = 5, max_overflow: int = 10):
    connect_args: dict = {}
    pool_kwargs: dict = {"pool_pre_ping": True, "future": True}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        connect_args["timeout"] = 30
        pool_kwargs["pool_size"] = 64
        pool_kwargs["max_overflow"] = 100
        pool_kwargs["pool_timeout"] = 60
    else:
        pool_kwargs["pool_size"] = max(1, pool_size)
        pool_kwargs["max_overflow"] = max(0, max_overflow)
        pool_kwargs["pool_timeout"] = 30
        pool_kwargs["pool_recycle"] = 1800
        if "connect_timeout=" not in database_url:
            connect_args["connect_timeout"] = 10
        if ".supabase." in database_url and "sslmode=" not in database_url:
            connect_args["sslmode"] = "require"
        if "pooler.supabase.com" in database_url or ":6543" in database_url:
            connect_args["prepare_threshold"] = None

    engine = create_engine(
        database_url,
        connect_args=connect_args,
        **pool_kwargs,
    )
    if database_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.execute("PRAGMA busy_timeout=30000;")
            cursor.close()
    return engine


settings = get_settings()
engine = _create_engine_from_url(
    settings.normalized_database_url,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)


def get_db() -> Generator[Session, None, None]:
    """Yield a transactional database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_columns(inspector, table_name: str, alter_map: dict[str, str]) -> None:
    if table_name not in inspector.get_table_names():
        return
    existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
    with engine.begin() as conn:
        for col_name, stmt in alter_map.items():
            if col_name not in existing_cols:
                conn.execute(text(stmt))


def init_db() -> None:
    """Create tables if they do not exist and safely add new V2 columns to existing DBs."""
    from app.models import models  # noqa: F401
    Base.metadata.create_all(bind=engine)

    inspector = inspect(engine)
    _ensure_columns(
        inspector,
        "institute_settings",
        {
            "ai_model": "ALTER TABLE institute_settings ADD COLUMN ai_model VARCHAR(100) NOT NULL DEFAULT 'llama-3.3-70b-versatile'",
            "ai_base_url": "ALTER TABLE institute_settings ADD COLUMN ai_base_url TEXT",
            "ai_api_key_encrypted": "ALTER TABLE institute_settings ADD COLUMN ai_api_key_encrypted TEXT",
            "ai_connection_verified": "ALTER TABLE institute_settings ADD COLUMN ai_connection_verified BOOLEAN NOT NULL DEFAULT FALSE",
            "ai_last_verified_at": "ALTER TABLE institute_settings ADD COLUMN ai_last_verified_at TIMESTAMP",
            "fallback_ai_provider": "ALTER TABLE institute_settings ADD COLUMN fallback_ai_provider VARCHAR(50)",
            "fallback_ai_model": "ALTER TABLE institute_settings ADD COLUMN fallback_ai_model VARCHAR(100)",
            "fallback_ai_base_url": "ALTER TABLE institute_settings ADD COLUMN fallback_ai_base_url TEXT",
            "fallback_ai_api_key_encrypted": "ALTER TABLE institute_settings ADD COLUMN fallback_ai_api_key_encrypted TEXT",
            "fallback_ai_verified": "ALTER TABLE institute_settings ADD COLUMN fallback_ai_verified BOOLEAN NOT NULL DEFAULT FALSE",
            "fallback_ai_last_verified_at": "ALTER TABLE institute_settings ADD COLUMN fallback_ai_last_verified_at TIMESTAMP",
            "resend_api_key_encrypted": "ALTER TABLE institute_settings ADD COLUMN resend_api_key_encrypted TEXT",
            "resend_from_email": "ALTER TABLE institute_settings ADD COLUMN resend_from_email VARCHAR(255)",
            "resend_verified": "ALTER TABLE institute_settings ADD COLUMN resend_verified BOOLEAN NOT NULL DEFAULT FALSE",
            "resend_last_verified_at": "ALTER TABLE institute_settings ADD COLUMN resend_last_verified_at TIMESTAMP",
            "max_ai_concurrency": "ALTER TABLE institute_settings ADD COLUMN max_ai_concurrency INTEGER NOT NULL DEFAULT 4",
            "default_max_tokens_per_student": "ALTER TABLE institute_settings ADD COLUMN default_max_tokens_per_student INTEGER NOT NULL DEFAULT 12000",
            "resend_webhook_secret_encrypted": "ALTER TABLE institute_settings ADD COLUMN resend_webhook_secret_encrypted TEXT",
        },
    )
    _ensure_columns(
        inspector,
        "exams",
        {
            "batch_ids": "ALTER TABLE exams ADD COLUMN batch_ids JSON NOT NULL DEFAULT '[]'",
            "syllabus_text": "ALTER TABLE exams ADD COLUMN syllabus_text TEXT",
            "multiple_select_count": "ALTER TABLE exams ADD COLUMN multiple_select_count INTEGER NOT NULL DEFAULT 0",
            "conceptual_count": "ALTER TABLE exams ADD COLUMN conceptual_count INTEGER NOT NULL DEFAULT 0",
            "easy_count": "ALTER TABLE exams ADD COLUMN easy_count INTEGER NOT NULL DEFAULT 0",
            "medium_count": "ALTER TABLE exams ADD COLUMN medium_count INTEGER NOT NULL DEFAULT 0",
            "hard_count": "ALTER TABLE exams ADD COLUMN hard_count INTEGER NOT NULL DEFAULT 0",
            "passing_percentage": "ALTER TABLE exams ADD COLUMN passing_percentage FLOAT NOT NULL DEFAULT 40.0",
            "warning_threshold": "ALTER TABLE exams ADD COLUMN warning_threshold INTEGER NOT NULL DEFAULT 5",
            "max_tab_switches": "ALTER TABLE exams ADD COLUMN max_tab_switches INTEGER NOT NULL DEFAULT 2",
            "remind_24h": "ALTER TABLE exams ADD COLUMN remind_24h BOOLEAN NOT NULL DEFAULT TRUE",
            "remind_1h": "ALTER TABLE exams ADD COLUMN remind_1h BOOLEAN NOT NULL DEFAULT TRUE",
            "remind_on_start": "ALTER TABLE exams ADD COLUMN remind_on_start BOOLEAN NOT NULL DEFAULT FALSE",
            "require_camera_proctoring": "ALTER TABLE exams ADD COLUMN require_camera_proctoring BOOLEAN NOT NULL DEFAULT TRUE",
            "require_fullscreen": "ALTER TABLE exams ADD COLUMN require_fullscreen BOOLEAN NOT NULL DEFAULT TRUE",
            "monitor_tab_switch": "ALTER TABLE exams ADD COLUMN monitor_tab_switch BOOLEAN NOT NULL DEFAULT TRUE",
            "detect_multiple_faces": "ALTER TABLE exams ADD COLUMN detect_multiple_faces BOOLEAN NOT NULL DEFAULT TRUE",
            "detect_no_face": "ALTER TABLE exams ADD COLUMN detect_no_face BOOLEAN NOT NULL DEFAULT TRUE",
            "require_microphone": "ALTER TABLE exams ADD COLUMN require_microphone BOOLEAN NOT NULL DEFAULT FALSE",
            "capture_evidence": "ALTER TABLE exams ADD COLUMN capture_evidence BOOLEAN NOT NULL DEFAULT FALSE",
            "evidence_retention_days": "ALTER TABLE exams ADD COLUMN evidence_retention_days INTEGER NOT NULL DEFAULT 30",
            "allow_question_pool_reuse": "ALTER TABLE exams ADD COLUMN allow_question_pool_reuse BOOLEAN NOT NULL DEFAULT TRUE",
            "max_tokens_budget": "ALTER TABLE exams ADD COLUMN max_tokens_budget INTEGER NOT NULL DEFAULT 200000",
            "max_tokens_per_student": "ALTER TABLE exams ADD COLUMN max_tokens_per_student INTEGER NOT NULL DEFAULT 12000",
            "question_bank_version": "ALTER TABLE exams ADD COLUMN question_bank_version INTEGER NOT NULL DEFAULT 1",
            "papers_ready": "ALTER TABLE exams ADD COLUMN papers_ready BOOLEAN NOT NULL DEFAULT FALSE",
            "selected_ai_provider": "ALTER TABLE exams ADD COLUMN selected_ai_provider VARCHAR(50)",
            "selected_ai_model": "ALTER TABLE exams ADD COLUMN selected_ai_model VARCHAR(150)",
            "paper_reserve_ratio": "ALTER TABLE exams ADD COLUMN paper_reserve_ratio FLOAT NOT NULL DEFAULT 1.5",
            "reference_study_material": "ALTER TABLE exams ADD COLUMN reference_study_material TEXT",
            "is_archived": "ALTER TABLE exams ADD COLUMN is_archived BOOLEAN NOT NULL DEFAULT FALSE",
            "archived_at": "ALTER TABLE exams ADD COLUMN archived_at TIMESTAMP",
            "archived_by": "ALTER TABLE exams ADD COLUMN archived_by VARCHAR(36)",
            "pre_archive_status": "ALTER TABLE exams ADD COLUMN pre_archive_status VARCHAR(20)",
            "coding_language": "ALTER TABLE exams ADD COLUMN coding_language VARCHAR(40) NOT NULL DEFAULT 'python'",
            "proctor_browser_visibility": "ALTER TABLE exams ADD COLUMN proctor_browser_visibility BOOLEAN NOT NULL DEFAULT TRUE",
            "proctor_copy_paste_restrict": "ALTER TABLE exams ADD COLUMN proctor_copy_paste_restrict BOOLEAN NOT NULL DEFAULT TRUE",
            "proctor_camera_disconnect_alert": "ALTER TABLE exams ADD COLUMN proctor_camera_disconnect_alert BOOLEAN NOT NULL DEFAULT TRUE",
            "proctor_auto_submit_timer": "ALTER TABLE exams ADD COLUMN proctor_auto_submit_timer BOOLEAN NOT NULL DEFAULT TRUE",
            "syllabus_snapshot": "ALTER TABLE exams ADD COLUMN syllabus_snapshot JSON NOT NULL DEFAULT '[]'",
            "papers_outdated": "ALTER TABLE exams ADD COLUMN papers_outdated BOOLEAN NOT NULL DEFAULT FALSE",
        },
    )
    _ensure_columns(
        inspector,
        "exam_assignments",
        {
            "camera_proctoring_enabled": "ALTER TABLE exam_assignments ADD COLUMN camera_proctoring_enabled BOOLEAN NOT NULL DEFAULT TRUE",
        },
    )
    _ensure_columns(
        inspector,
        "exam_monitoring_events",
        {
            "exam_id": "ALTER TABLE exam_monitoring_events ADD COLUMN exam_id VARCHAR(36)",
            "duration_seconds": "ALTER TABLE exam_monitoring_events ADD COLUMN duration_seconds INTEGER NOT NULL DEFAULT 0",
            "confidence_score": "ALTER TABLE exam_monitoring_events ADD COLUMN confidence_score FLOAT NOT NULL DEFAULT 1.0",
            "review_status": "ALTER TABLE exam_monitoring_events ADD COLUMN review_status VARCHAR(30) NOT NULL DEFAULT 'pending'",
            "review_notes": "ALTER TABLE exam_monitoring_events ADD COLUMN review_notes TEXT",
            "reviewed_by": "ALTER TABLE exam_monitoring_events ADD COLUMN reviewed_by VARCHAR(36)",
            "reviewed_at": "ALTER TABLE exam_monitoring_events ADD COLUMN reviewed_at TIMESTAMP",
        },
    )
    _ensure_columns(
        inspector,
        "practice_questions",
        {
            "curriculum_topics": "ALTER TABLE practice_questions ADD COLUMN curriculum_topics JSON NOT NULL DEFAULT '[]'",
            "validation_summary": "ALTER TABLE practice_questions ADD COLUMN validation_summary JSON NOT NULL DEFAULT '{}'",
            "reference_solution": "ALTER TABLE practice_questions ADD COLUMN reference_solution TEXT",
            "is_approved": "ALTER TABLE practice_questions ADD COLUMN is_approved BOOLEAN NOT NULL DEFAULT TRUE",
        },
    )
    _ensure_columns(
        inspector,
        "security_audit_logs",
        {
            "target_type": "ALTER TABLE security_audit_logs ADD COLUMN target_type VARCHAR(50)",
            "target_id": "ALTER TABLE security_audit_logs ADD COLUMN target_id VARCHAR(64)",
        },
    )
    _ensure_columns(
        inspector,
        "exam_access_codes",
        {
            "batch_id": "ALTER TABLE exam_access_codes ADD COLUMN batch_id VARCHAR(36)",
            "code_encrypted": "ALTER TABLE exam_access_codes ADD COLUMN code_encrypted TEXT",
            "is_active": "ALTER TABLE exam_access_codes ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT TRUE",
            "revoked_at": "ALTER TABLE exam_access_codes ADD COLUMN revoked_at TIMESTAMP",
            "failed_attempts": "ALTER TABLE exam_access_codes ADD COLUMN failed_attempts INTEGER NOT NULL DEFAULT 0",
            "locked_until": "ALTER TABLE exam_access_codes ADD COLUMN locked_until TIMESTAMP",
            "issued_at": "ALTER TABLE exam_access_codes ADD COLUMN issued_at TIMESTAMP",
        },
    )
    with engine.begin() as conn:
        conn.execute(
            text("CREATE UNIQUE INDEX IF NOT EXISTS uq_exam_code_hash ON exam_access_codes(exam_id, code_hash)")
        )
    _ensure_columns(
        inspector,
        "question_bank",
        {
            "exam_id": "ALTER TABLE question_bank ADD COLUMN exam_id VARCHAR(36)",
            "attempt_id": "ALTER TABLE question_bank ADD COLUMN attempt_id VARCHAR(36)",
            "student_id": "ALTER TABLE question_bank ADD COLUMN student_id VARCHAR(36)",
            "question_fingerprint": "ALTER TABLE question_bank ADD COLUMN question_fingerprint VARCHAR(128)",
            "structural_fingerprint": "ALTER TABLE question_bank ADD COLUMN structural_fingerprint VARCHAR(128)",
            "generated_by_provider": "ALTER TABLE question_bank ADD COLUMN generated_by_provider VARCHAR(80)",
            "acceptable_answers": "ALTER TABLE question_bank ADD COLUMN acceptable_answers JSON NOT NULL DEFAULT '[]'",
            "exam_generation_job_id": "ALTER TABLE question_bank ADD COLUMN exam_generation_job_id VARCHAR(36)",
            "question_bank_version": "ALTER TABLE question_bank ADD COLUMN question_bank_version INTEGER NOT NULL DEFAULT 1",
            "reference_solution": "ALTER TABLE question_bank ADD COLUMN reference_solution TEXT",
            "constraints": "ALTER TABLE question_bank ADD COLUMN constraints TEXT",
            "input_description": "ALTER TABLE question_bank ADD COLUMN input_description TEXT",
            "output_description": "ALTER TABLE question_bank ADD COLUMN output_description TEXT",
            "syllabus_topic_verified": "ALTER TABLE question_bank ADD COLUMN syllabus_topic_verified BOOLEAN NOT NULL DEFAULT TRUE",
            "validation_status": "ALTER TABLE question_bank ADD COLUMN validation_status VARCHAR(20) NOT NULL DEFAULT 'valid'",
            "validation_summary": "ALTER TABLE question_bank ADD COLUMN validation_summary JSON NOT NULL DEFAULT '{}'",
            "sort_order": "ALTER TABLE question_bank ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0",
        },
    )
    _ensure_columns(
        inspector,
        "exam_question_allocations",
        {
            "paper_id": "ALTER TABLE exam_question_allocations ADD COLUMN paper_id VARCHAR(36)",
            "paper_version": "ALTER TABLE exam_question_allocations ADD COLUMN paper_version INTEGER NOT NULL DEFAULT 1",
        },
    )
    _ensure_columns(
        inspector,
        "exam_attempts",
        {
            "active_session_token": "ALTER TABLE exam_attempts ADD COLUMN active_session_token VARCHAR(128)",
            "camera_status": "ALTER TABLE exam_attempts ADD COLUMN camera_status VARCHAR(30) NOT NULL DEFAULT 'unknown'",
            "face_status": "ALTER TABLE exam_attempts ADD COLUMN face_status VARCHAR(30) NOT NULL DEFAULT 'unknown'",
            "lighting_status": "ALTER TABLE exam_attempts ADD COLUMN lighting_status VARCHAR(30) NOT NULL DEFAULT 'unknown'",
            "fullscreen_active": "ALTER TABLE exam_attempts ADD COLUMN fullscreen_active BOOLEAN NOT NULL DEFAULT FALSE",
            "last_activity_at": "ALTER TABLE exam_attempts ADD COLUMN last_activity_at TIMESTAMP",
            "flagged_for_review": "ALTER TABLE exam_attempts ADD COLUMN flagged_for_review BOOLEAN NOT NULL DEFAULT FALSE",
            "tab_switch_count": "ALTER TABLE exam_attempts ADD COLUMN tab_switch_count INTEGER NOT NULL DEFAULT 0",
            "termination_reason": "ALTER TABLE exam_attempts ADD COLUMN termination_reason TEXT",
            "camera_proctoring_required": "ALTER TABLE exam_attempts ADD COLUMN camera_proctoring_required BOOLEAN NOT NULL DEFAULT TRUE",
        },
    )
    _ensure_columns(
        inspector,
        "student_answers",
        {
            "selected_options": "ALTER TABLE student_answers ADD COLUMN selected_options JSON NOT NULL DEFAULT '[]'",
            "text_answer": "ALTER TABLE student_answers ADD COLUMN text_answer TEXT",
        },
    )
    _ensure_columns(
        inspector,
        "email_logs",
        {
            "invitation_type": "ALTER TABLE email_logs ADD COLUMN invitation_type VARCHAR(40) NOT NULL DEFAULT 'invitation'",
            "delivered_at": "ALTER TABLE email_logs ADD COLUMN delivered_at TIMESTAMP",
            "provider_event": "ALTER TABLE email_logs ADD COLUMN provider_event VARCHAR(80)",
            "retry_count": "ALTER TABLE email_logs ADD COLUMN retry_count INTEGER NOT NULL DEFAULT 0",
            "outbox_id": "ALTER TABLE email_logs ADD COLUMN outbox_id VARCHAR(36)",
            "provider_response": "ALTER TABLE email_logs ADD COLUMN provider_response JSON NOT NULL DEFAULT '{}'",
        },
    )
    _ensure_columns(
        inspector,
        "ai_generation_logs",
        {
            "prompt_tokens": "ALTER TABLE ai_generation_logs ADD COLUMN prompt_tokens INTEGER NOT NULL DEFAULT 0",
            "completion_tokens": "ALTER TABLE ai_generation_logs ADD COLUMN completion_tokens INTEGER NOT NULL DEFAULT 0",
            "total_tokens": "ALTER TABLE ai_generation_logs ADD COLUMN total_tokens INTEGER NOT NULL DEFAULT 0",
            "estimated_cost_usd": "ALTER TABLE ai_generation_logs ADD COLUMN estimated_cost_usd FLOAT NOT NULL DEFAULT 0.0",
            "from_pool_count": "ALTER TABLE ai_generation_logs ADD COLUMN from_pool_count INTEGER NOT NULL DEFAULT 0",
        },
    )
    _ensure_columns(
        inspector,
        "result_reports",
        {
            "difficulty_breakdown": "ALTER TABLE result_reports ADD COLUMN difficulty_breakdown JSON NOT NULL DEFAULT '[]'",
            "accuracy_percentage": "ALTER TABLE result_reports ADD COLUMN accuracy_percentage FLOAT NOT NULL DEFAULT 0.0",
            "ai_insights": "ALTER TABLE result_reports ADD COLUMN ai_insights JSON NOT NULL DEFAULT '[]'",
            "passing_marks": "ALTER TABLE result_reports ADD COLUMN passing_marks FLOAT NOT NULL DEFAULT 0.0",
            "section_breakdown": "ALTER TABLE result_reports ADD COLUMN section_breakdown JSON NOT NULL DEFAULT '[]'",
            "weak_areas": "ALTER TABLE result_reports ADD COLUMN weak_areas JSON NOT NULL DEFAULT '[]'",
            "failure_reasons": "ALTER TABLE result_reports ADD COLUMN failure_reasons JSON NOT NULL DEFAULT '[]'",
        },
    )
    _ensure_columns(
        inspector,
        "exam_generation_jobs",
        {
            "duplicate_questions": "ALTER TABLE exam_generation_jobs ADD COLUMN duplicate_questions INTEGER NOT NULL DEFAULT 0",
            "rejected_questions": "ALTER TABLE exam_generation_jobs ADD COLUMN rejected_questions INTEGER NOT NULL DEFAULT 0",
        },
    )
    _ensure_columns(
        inspector,
        "exam_generation_logs",
        {
            "batch_status": "ALTER TABLE exam_generation_logs ADD COLUMN batch_status VARCHAR(40)",
            "question_type_target": "ALTER TABLE exam_generation_logs ADD COLUMN question_type_target VARCHAR(40)",
            "requested_count": "ALTER TABLE exam_generation_logs ADD COLUMN requested_count INTEGER NOT NULL DEFAULT 0",
            "generated_count": "ALTER TABLE exam_generation_logs ADD COLUMN generated_count INTEGER NOT NULL DEFAULT 0",
            "parsed_count": "ALTER TABLE exam_generation_logs ADD COLUMN parsed_count INTEGER NOT NULL DEFAULT 0",
            "validated_count": "ALTER TABLE exam_generation_logs ADD COLUMN validated_count INTEGER NOT NULL DEFAULT 0",
            "duplicate_count": "ALTER TABLE exam_generation_logs ADD COLUMN duplicate_count INTEGER NOT NULL DEFAULT 0",
            "rejected_count": "ALTER TABLE exam_generation_logs ADD COLUMN rejected_count INTEGER NOT NULL DEFAULT 0",
            "saved_count": "ALTER TABLE exam_generation_logs ADD COLUMN saved_count INTEGER NOT NULL DEFAULT 0",
        },
    )
    if engine.dialect.name != "sqlite":
        pg_widen_stmts = (
            "ALTER TABLE question_bank ALTER COLUMN course_name TYPE VARCHAR(500)",
            "ALTER TABLE question_bank ALTER COLUMN topic TYPE VARCHAR(500)",
            "ALTER TABLE question_bank ALTER COLUMN generated_by_provider TYPE VARCHAR(150)",
            "ALTER TABLE exam_generation_jobs ALTER COLUMN provider_used TYPE VARCHAR(150)",
            "ALTER TABLE student_exam_papers ALTER COLUMN provider_used TYPE VARCHAR(150)",
            "ALTER TABLE ai_generation_logs ALTER COLUMN model TYPE VARCHAR(150)",
        )
        with engine.begin() as conn:
            for stmt in pg_widen_stmts:
                try:
                    conn.execute(text(stmt))
                except Exception:  # noqa: BLE001
                    pass
