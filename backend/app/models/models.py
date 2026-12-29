"""SQLAlchemy ORM models matching the Supabase PostgreSQL schema."""

from datetime import date, datetime, time, timezone
import uuid

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Admin(Base):
    __tablename__ = "admins"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Student(Base):
    __tablename__ = "students"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    student_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    batch_links: Mapped[list["BatchStudent"]] = relationship(back_populates="student", cascade="all, delete-orphan")


class Batch(Base):
    __tablename__ = "batches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    course_name: Mapped[str] = mapped_column(String(150), default="Python Programming", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    student_links: Mapped[list["BatchStudent"]] = relationship(back_populates="batch", cascade="all, delete-orphan")


class BatchStudent(Base):
    __tablename__ = "batch_students"
    __table_args__ = (UniqueConstraint("batch_id", "student_id", name="uq_batch_student"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("batches.id", ondelete="CASCADE"), nullable=False)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    batch: Mapped["Batch"] = relationship(back_populates="student_links")
    student: Mapped["Student"] = relationship(back_populates="batch_links")


class Exam(Base):
    __tablename__ = "exams"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    course_name: Mapped[str] = mapped_column(String(150), default="Python Programming", nullable=False)
    batch_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("batches.id", ondelete="SET NULL"), nullable=True)
    batch_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    syllabus_topics: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    syllabus_snapshot: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    papers_outdated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    syllabus_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    exam_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    total_marks: Mapped[float] = mapped_column(Float, nullable=False)
    passing_marks: Mapped[float] = mapped_column(Float, nullable=False)
    passing_percentage: Mapped[float] = mapped_column(Float, default=40.0, nullable=False)
    mcq_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    multiple_select_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    coding_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    output_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    debugging_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    conceptual_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    easy_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    medium_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    hard_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), default="medium", nullable=False)
    negative_marking_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    negative_marks_per_wrong: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    randomize_questions: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    randomize_options: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allow_navigation: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    warning_threshold: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    max_tab_switches: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    remind_24h: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    remind_1h: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    remind_on_start: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    require_camera_proctoring: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    require_fullscreen: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    monitor_tab_switch: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    detect_multiple_faces: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    detect_no_face: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    require_microphone: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    capture_evidence: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    evidence_retention_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    coding_language: Mapped[str] = mapped_column(String(40), default="python", nullable=False)
    proctor_browser_visibility: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    proctor_copy_paste_restrict: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    proctor_camera_disconnect_alert: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    proctor_auto_submit_timer: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allow_question_pool_reuse: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    max_tokens_budget: Mapped[int] = mapped_column(Integer, default=200000, nullable=False)
    max_tokens_per_student: Mapped[int] = mapped_column(Integer, default=12000, nullable=False)
    question_bank_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    papers_ready: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    selected_ai_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    selected_ai_model: Mapped[str | None] = mapped_column(String(150), nullable=True)
    paper_reserve_ratio: Mapped[float] = mapped_column(Float, default=1.5, nullable=False)
    reference_study_material: Mapped[str | None] = mapped_column(Text, nullable=True)
    results_released: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False, index=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archived_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    pre_archive_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ExamAssignment(Base):
    __tablename__ = "exam_assignments"
    __table_args__ = (UniqueConstraint("exam_id", "student_id", name="uq_exam_assignment"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    camera_proctoring_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class QuestionBank(Base):
    """Internal generated-question storage for exam execution, evaluation, and audit."""

    __tablename__ = "question_bank"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("exams.id", ondelete="SET NULL"), nullable=True, index=True)
    attempt_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    student_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    question_fingerprint: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    structural_fingerprint: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    generated_by_provider: Mapped[str | None] = mapped_column(String(150), nullable=True)
    exam_generation_job_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    question_bank_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    course_name: Mapped[str] = mapped_column(String(500), default="Python Programming", nullable=False)
    topic: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    question_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    code_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    marks: Mapped[float] = mapped_column(Float, nullable=False)
    options: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    correct_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    acceptable_answers: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    starter_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_solution: Mapped[str | None] = mapped_column(Text, nullable=True)
    constraints: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    syllabus_topic_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    validation_status: Mapped[str] = mapped_column(String(20), default="valid", nullable=False)
    validation_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    public_test_cases: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    hidden_test_cases: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    execution_timeout_sec: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    memory_limit_mb: Mapped[int] = mapped_column(Integer, default=128, nullable=False)
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ExamQuestionAllocation(Base):
    __tablename__ = "exam_question_allocations"
    __table_args__ = (UniqueConstraint("exam_id", "student_id", "question_id", name="uq_exam_student_question"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    paper_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    paper_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("question_bank.id", ondelete="RESTRICT"), nullable=False)
    question_order: Mapped[int] = mapped_column(Integer, nullable=False)
    option_order: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    allocated_marks: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIProviderConfig(Base):
    """Multi-provider AI settings with priority/role, encrypted keys, and health tracking."""

    __tablename__ = "ai_provider_configurations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    provider: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    priority_order: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="alternative", nullable=False)  # primary | fallback | alternative
    model_name: Mapped[str] = mapped_column(String(150), default="", nullable=False)
    base_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    api_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    connection_status: Mapped[str] = mapped_column(String(20), default="unverified", nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ExamGenerationJob(Base):
    """Persistent backend job tracking pre-generation of shared question bank + student papers."""

    __tablename__ = "exam_generation_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    question_bank_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    provider_selected: Mapped[str | None] = mapped_column(String(50), nullable=True)
    model_selected: Mapped[str | None] = mapped_column(String(150), nullable=True)
    provider_used: Mapped[str | None] = mapped_column(String(150), nullable=True)
    total_required_bank_questions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    questions_generated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    questions_validated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    questions_reused: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_questions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rejected_questions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_questions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    assigned_students_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    papers_generated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    papers_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_student_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    token_budget: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ExamGenerationLog(Base):
    """Per-stage audit & diagnostic log for pre-generation jobs."""

    __tablename__ = "exam_generation_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    job_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("exam_generation_jobs.id", ondelete="CASCADE"), nullable=True)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    model: Mapped[str | None] = mapped_column(String(150), nullable=True)
    stage: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    batch_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    question_type_target: Mapped[str | None] = mapped_column(String(40), nullable=True)
    requested_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    generated_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    parsed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    validated_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rejected_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    saved_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    questions_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StudentExamPaper(Base):
    """Permanently persisted, versioned pre-generated question paper assigned to a specific student."""

    __tablename__ = "student_exam_papers"
    __table_args__ = (UniqueConstraint("exam_id", "student_id", "paper_version", name="uq_exam_student_paper_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    paper_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    question_bank_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ready", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    total_marks: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    question_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    provider_used: Mapped[str | None] = mapped_column(String(150), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class StudentExamPaperQuestion(Base):
    """Ordered question & randomized option order entries for a versioned StudentExamPaper."""

    __tablename__ = "student_exam_paper_questions"
    __table_args__ = (UniqueConstraint("paper_id", "question_id", name="uq_paper_question"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    paper_id: Mapped[str] = mapped_column(String(36), ForeignKey("student_exam_papers.id", ondelete="CASCADE"), nullable=False, index=True)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("question_bank.id", ondelete="RESTRICT"), nullable=False)
    question_order: Mapped[int] = mapped_column(Integer, nullable=False)
    option_order: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    allocated_marks: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ExamAccessCode(Base):
    __tablename__ = "exam_access_codes"
    __table_args__ = (
        UniqueConstraint("exam_id", "student_id", name="uq_exam_student_code"),
        UniqueConstraint("exam_id", "code_hash", name="uq_exam_code_hash"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    code_hash: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    code_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ExamAttempt(Base):
    __tablename__ = "exam_attempts"
    __table_args__ = (UniqueConstraint("exam_id", "student_id", "attempt_number", name="uq_attempt_number"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    attempt_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="in_progress", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    camera_consent_given: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    camera_proctoring_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    active_session_token: Mapped[str | None] = mapped_column(String(128), nullable=True)
    camera_status: Mapped[str] = mapped_column(String(30), default="unknown", nullable=False)
    face_status: Mapped[str] = mapped_column(String(30), default="unknown", nullable=False)
    lighting_status: Mapped[str] = mapped_column(String(30), default="unknown", nullable=False)
    fullscreen_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    flagged_for_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    total_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    mcq_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    coding_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    max_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    percentage: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    warning_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tab_switch_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    termination_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class StudentAnswer(Base):
    __tablename__ = "student_answers"
    __table_args__ = (UniqueConstraint("attempt_id", "question_id", name="uq_attempt_question_answer"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    attempt_id: Mapped[str] = mapped_column(String(36), ForeignKey("exam_attempts.id", ondelete="CASCADE"), nullable=False)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("question_bank.id", ondelete="RESTRICT"), nullable=False)
    selected_option: Mapped[str | None] = mapped_column(Text, nullable=True)
    selected_options: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    text_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    marked_for_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    visited: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    marks_awarded: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CodingSubmission(Base):
    __tablename__ = "coding_submissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    attempt_id: Mapped[str] = mapped_column(String(36), ForeignKey("exam_attempts.id", ondelete="CASCADE"), nullable=False)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("question_bank.id", ondelete="RESTRICT"), nullable=False)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    source_code: Mapped[str] = mapped_column(Text, nullable=False)
    stdin_input: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_final_submission: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    stdout_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    stderr_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    execution_time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="completed", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CodingEvaluation(Base):
    __tablename__ = "coding_evaluations"
    __table_args__ = (UniqueConstraint("attempt_id", "question_id", name="uq_coding_eval_attempt_q"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    submission_id: Mapped[str] = mapped_column(String(36), ForeignKey("coding_submissions.id", ondelete="CASCADE"), nullable=False)
    attempt_id: Mapped[str] = mapped_column(String(36), ForeignKey("exam_attempts.id", ondelete="CASCADE"), nullable=False)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("question_bank.id", ondelete="RESTRICT"), nullable=False)
    total_tests: Mapped[int] = mapped_column(Integer, nullable=False)
    passed_tests: Mapped[int] = mapped_column(Integer, nullable=False)
    failed_tests: Mapped[int] = mapped_column(Integer, nullable=False)
    total_weight: Mapped[float] = mapped_column(Float, nullable=False)
    earned_weight: Mapped[float] = mapped_column(Float, nullable=False)
    marks_awarded: Mapped[float] = mapped_column(Float, nullable=False)
    max_marks: Mapped[float] = mapped_column(Float, nullable=False)
    execution_time_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    test_results: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ExamMonitoringEvent(Base):
    __tablename__ = "exam_monitoring_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    attempt_id: Mapped[str] = mapped_column(String(36), ForeignKey("exam_attempts.id", ondelete="CASCADE"), nullable=False, index=True)
    exam_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    review_status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProctoringEvidence(Base):
    __tablename__ = "proctoring_evidences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    attempt_id: Mapped[str] = mapped_column(String(36), ForeignKey("exam_attempts.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    event_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    image_data_url: Mapped[str] = mapped_column(Text, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RevokedAuthToken(Base):
    __tablename__ = "revoked_auth_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    jti: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    subject_id: Mapped[str] = mapped_column(String(36), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    revoked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmailLog(Base):
    __tablename__ = "email_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    invitation_type: Mapped[str] = mapped_column(String(40), default="invitation", nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    provider_event: Mapped[str | None] = mapped_column(String(80), nullable=True)
    outbox_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    provider_response: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class EmailOutbox(Base):
    __tablename__ = "email_outbox"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    email_log_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    html_body: Mapped[str] = mapped_column(Text, nullable=False)
    invitation_type: Mapped[str] = mapped_column(String(40), default="invitation", nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="queued", nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    next_retry_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    provider_response: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class SecurityAuditLog(Base):
    __tablename__ = "security_audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    actor_role: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    actor_identifier: Mapped[str | None] = mapped_column(String(255), nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    exam_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    target_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class ExamReminder(Base):
    __tablename__ = "exam_reminders"
    __table_args__ = (UniqueConstraint("exam_id", "student_id", "reminder_type", name="uq_exam_student_reminder"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    reminder_type: Mapped[str] = mapped_column(String(20), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AIGenerationLog(Base):
    __tablename__ = "ai_generation_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("exams.id", ondelete="SET NULL"), nullable=True, index=True)
    student_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("students.id", ondelete="SET NULL"), nullable=True)
    attempt_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model: Mapped[str] = mapped_column(String(150), nullable=False)
    used_fallback: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    question_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    from_pool_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ResultReport(Base):
    __tablename__ = "result_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    attempt_id: Mapped[str] = mapped_column(String(36), ForeignKey("exam_attempts.id", ondelete="CASCADE"), unique=True, nullable=False)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    total_marks: Mapped[float] = mapped_column(Float, nullable=False)
    obtained_marks: Mapped[float] = mapped_column(Float, nullable=False)
    passing_marks: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    percentage: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy_percentage: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    mcq_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    coding_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    incorrect_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unanswered_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    topic_breakdown: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    difficulty_breakdown: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    section_breakdown: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    weak_areas: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    failure_reasons: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    improvement_suggestions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    ai_insights: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    time_taken_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class InstituteSettings(Base):
    __tablename__ = "institute_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    institute_name: Mapped[str] = mapped_column(String(255), default="DRISHTI", nullable=False)
    logo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    support_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    default_ai_provider: Mapped[str] = mapped_column(String(50), default="groq", nullable=False)
    ai_model: Mapped[str] = mapped_column(String(100), default="llama-3.3-70b-versatile", nullable=False)
    ai_base_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_api_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_connection_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ai_last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fallback_ai_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    fallback_ai_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    fallback_ai_base_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    fallback_ai_api_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    fallback_ai_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fallback_ai_last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    default_email_provider: Mapped[str] = mapped_column(String(50), default="manual", nullable=False)
    resend_api_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    resend_from_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    resend_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    resend_last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    default_passing_percentage: Mapped[float] = mapped_column(Float, default=40.0, nullable=False)
    default_duration_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    default_warning_threshold: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    max_ai_concurrency: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    default_max_tokens_per_student: Mapped[int] = mapped_column(Integer, default=12000, nullable=False)
    resend_webhook_secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    auto_release_results: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_instructions: Mapped[str] = mapped_column(
        Text,
        default="1. Read each question carefully.\n2. Webcam access is required during the exam (microphone is never used).\n3. Do not switch tabs, copy/paste, or exit fullscreen mode.",
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class VisualizationTemplate(Base):
    """Curated beginner-to-intermediate Python example templates for the Code Visualizer."""

    __tablename__ = "visualization_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    difficulty: Mapped[str] = mapped_column(String(20), default="beginner", nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    code_content: Mapped[str] = mapped_column(Text, nullable=False)
    default_stdin: Mapped[str] = mapped_column(Text, default="", nullable=False)
    concepts: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class VisualizationSession(Base):
    """Recorded Python execution-visualization session (summary + concept tags, bounded preview)."""

    __tablename__ = "visualization_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    student_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=True, index=True)
    batch_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("batches.id", ondelete="SET NULL"), nullable=True, index=True)
    template_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("visualization_templates.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), default="Custom Python Program", nullable=False)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_code_preview: Mapped[str] = mapped_column(Text, default="", nullable=False)
    concept_tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="completed", nullable=False)
    error_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_steps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    execution_time_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class VisualizationExecutionStep(Base):
    """Persisted trace step snapshot for a visualization session."""

    __tablename__ = "visualization_execution_steps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    session_id: Mapped[str] = mapped_column(String(36), ForeignKey("visualization_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(30), nullable=False)
    function_name: Mapped[str] = mapped_column(String(120), default="<module>", nullable=False)
    variables_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    call_stack: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    stdout_snapshot: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class VisualizationActivity(Base):
    """Concept-level analytics activity log for Code Visualization tracking."""

    __tablename__ = "visualization_activity"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    student_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=True, index=True)
    batch_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("batches.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("visualization_sessions.id", ondelete="CASCADE"), nullable=True)
    concept: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    event_action: Mapped[str] = mapped_column(String(40), default="run", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PracticeQuestion(Base):
    """Independent coding practice question published by instructors for Practice Arena."""

    __tablename__ = "practice_questions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    language: Mapped[str] = mapped_column(String(40), default="python", nullable=False)
    topic: Mapped[str] = mapped_column(String(100), default="Variables", nullable=False, index=True)
    difficulty: Mapped[str] = mapped_column(String(20), default="easy", nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    input_format: Mapped[str] = mapped_column(Text, default="", nullable=False)
    output_format: Mapped[str] = mapped_column(Text, default="", nullable=False)
    constraints: Mapped[str] = mapped_column(Text, default="", nullable=False)
    example_input: Mapped[str] = mapped_column(Text, default="", nullable=False)
    example_output: Mapped[str] = mapped_column(Text, default="", nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    starter_code: Mapped[str] = mapped_column(Text, default="# Write your Python solution here\n", nullable=False)
    reference_solution: Mapped[str | None] = mapped_column(Text, nullable=True)
    curriculum_topics: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    validation_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False, index=True)
    execution_timeout_sec: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    memory_limit_mb: Mapped[int] = mapped_column(Integer, default=128, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    assignments: Mapped[list["PracticeAssignment"]] = relationship("PracticeAssignment", back_populates="question", cascade="all, delete-orphan")
    test_cases: Mapped[list["PracticeTestCase"]] = relationship("PracticeTestCase", back_populates="question", cascade="all, delete-orphan", order_by="PracticeTestCase.sort_order")
    hints: Mapped[list["PracticeHint"]] = relationship("PracticeHint", back_populates="question", cascade="all, delete-orphan", order_by="PracticeHint.hint_order")
    attempts: Mapped[list["PracticeAttempt"]] = relationship("PracticeAttempt", back_populates="question", cascade="all, delete-orphan")
    submissions: Mapped[list["PracticeSubmission"]] = relationship("PracticeSubmission", back_populates="question", cascade="all, delete-orphan")
    feedbacks: Mapped[list["PracticeFeedback"]] = relationship("PracticeFeedback", back_populates="question", cascade="all, delete-orphan")


class PracticeAssignment(Base):
    """Assigns a practice question to all students, a specific batch, or selected individual students."""

    __tablename__ = "practice_assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("practice_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    assignment_scope: Mapped[str] = mapped_column(String(20), default="batch", nullable=False)  # all | batch | student
    batch_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("batches.id", ondelete="CASCADE"), nullable=True, index=True)
    student_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=True, index=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    question: Mapped["PracticeQuestion"] = relationship("PracticeQuestion", back_populates="assignments")


class PracticeTestCase(Base):
    """Public or hidden test case attached to a practice question."""

    __tablename__ = "practice_test_cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("practice_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    input_data: Mapped[str] = mapped_column(Text, default="", nullable=False)
    expected_output: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    question: Mapped["PracticeQuestion"] = relationship("PracticeQuestion", back_populates="test_cases")


class PracticeHint(Base):
    """Progressive hint attached to a practice question."""

    __tablename__ = "practice_hints"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("practice_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    hint_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    hint_text: Mapped[str] = mapped_column(Text, nullable=False)

    question: Mapped["PracticeQuestion"] = relationship("PracticeQuestion", back_populates="hints")


class PracticeAttempt(Base):
    """Tracks individual student practice progress and hint usage separately from exams."""

    __tablename__ = "practice_attempts"
    __table_args__ = (UniqueConstraint("question_id", "student_id", name="uq_practice_attempt_question_student"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("practice_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), default="not_started", nullable=False)  # not_started | in_progress | completed
    last_code: Mapped[str] = mapped_column(Text, default="", nullable=False)
    attempts_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    hints_revealed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    best_passed_tests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_execution_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    question: Mapped["PracticeQuestion"] = relationship("PracticeQuestion", back_populates="attempts")
    submissions: Mapped[list["PracticeSubmission"]] = relationship("PracticeSubmission", back_populates="attempt")


class PracticeSubmission(Base):
    """Individual student code submission snapshot in Practice Arena."""

    __tablename__ = "practice_submissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("practice_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    attempt_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("practice_attempts.id", ondelete="SET NULL"), nullable=True)
    language: Mapped[str] = mapped_column(String(40), default="python", nullable=False)
    submitted_code: Mapped[str] = mapped_column(Text, default="", nullable=False)
    submission_status: Mapped[str] = mapped_column(String(40), nullable=False)
    passed_test_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_test_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    execution_time_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    test_results: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    question: Mapped["PracticeQuestion"] = relationship("PracticeQuestion", back_populates="submissions")
    attempt: Mapped["PracticeAttempt | None"] = relationship("PracticeAttempt", back_populates="submissions")


class PracticeFeedback(Base):
    """Student usability / quality feedback on a Practice Arena coding question."""

    __tablename__ = "practice_feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("practice_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    comment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="open", nullable=False)  # open | reviewed | resolved
    admin_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    question: Mapped["PracticeQuestion"] = relationship("PracticeQuestion", back_populates="feedbacks")


# =====================================================================
# DRISHTI DATA ANALYTICS LEARNING & PRACTICE MODULE MODELS
# =====================================================================


class AnalyticsCourse(Base):
    __tablename__ = "analytics_courses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    modules: Mapped[list["AnalyticsModule"]] = relationship(
        "AnalyticsModule", back_populates="course", cascade="all, delete-orphan", order_by="AnalyticsModule.sort_order"
    )


class AnalyticsModule(Base):
    __tablename__ = "analytics_modules"
    __table_args__ = (UniqueConstraint("course_id", "slug", name="uq_analytics_module_slug"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    course_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_courses.id", ondelete="CASCADE"), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    library: Mapped[str] = mapped_column(String(60), default="numpy", nullable=False, index=True)
    stage_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    published_levels: Mapped[list] = mapped_column(JSON, default=lambda: ["learn_understand"], nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    course: Mapped["AnalyticsCourse"] = relationship("AnalyticsCourse", back_populates="modules")
    lessons: Mapped[list["AnalyticsLesson"]] = relationship(
        "AnalyticsLesson", back_populates="module", cascade="all, delete-orphan", order_by="AnalyticsLesson.sort_order"
    )
    topics: Mapped[list["AnalyticsTopic"]] = relationship(
        "AnalyticsTopic", back_populates="module", cascade="all, delete-orphan", order_by="AnalyticsTopic.sort_order"
    )


class AnalyticsLesson(Base):
    __tablename__ = "analytics_lessons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    module_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_modules.id", ondelete="CASCADE"), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(120), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    learning_objectives: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    concept_what: Mapped[str] = mapped_column(Text, default="", nullable=False)
    concept_why: Mapped[str] = mapped_column(Text, default="", nullable=False)
    concept_when: Mapped[str] = mapped_column(Text, default="", nullable=False)
    analogy: Mapped[str] = mapped_column(Text, default="", nullable=False)
    example_code: Mapped[str] = mapped_column(Text, default="", nullable=False)
    example_expected_output: Mapped[str] = mapped_column(Text, default="", nullable=False)
    line_explanations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    predict_code: Mapped[str] = mapped_column(Text, default="", nullable=False)
    predict_options: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    predict_answer: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    predict_explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    summary_takeaways: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    common_mistakes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    reference_material: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    module: Mapped["AnalyticsModule"] = relationship("AnalyticsModule", back_populates="lessons")
    topics: Mapped[list["AnalyticsTopic"]] = relationship("AnalyticsTopic", back_populates="lesson")


class AnalyticsTopic(Base):
    __tablename__ = "analytics_topics"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    module_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_modules.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_lessons.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="not_taught", nullable=False, index=True)
    allowed_functions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    allowed_concepts: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    prerequisite_topic_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    updated_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    module: Mapped["AnalyticsModule"] = relationship("AnalyticsModule", back_populates="topics")
    lesson: Mapped["AnalyticsLesson | None"] = relationship("AnalyticsLesson", back_populates="topics")


class AnalyticsPrerequisite(Base):
    __tablename__ = "analytics_prerequisites"
    __table_args__ = (UniqueConstraint("topic_id", "prerequisite_topic_id", name="uq_analytics_prereq_pair"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    topic_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_topics.id", ondelete="CASCADE"), nullable=False)
    prerequisite_topic_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_topics.id", ondelete="CASCADE"), nullable=False)


class AnalyticsTopicPermission(Base):
    __tablename__ = "analytics_topic_permissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    topic_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_topics.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("batches.id", ondelete="CASCADE"), nullable=True, index=True)
    can_practice: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AnalyticsExample(Base):
    __tablename__ = "analytics_examples"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lesson_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(Text, default="", nullable=False)
    expected_output: Mapped[str] = mapped_column(Text, default="", nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class AnalyticsLearningMaterial(Base):
    __tablename__ = "analytics_learning_materials"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    lesson_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    material_type: Mapped[str] = mapped_column(String(40), default="notes", nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AnalyticsDataset(Base):
    __tablename__ = "analytics_datasets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    filename: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="General", nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), default="easy", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    column_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    columns_meta: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    sample_rows: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    csv_content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AnalyticsDatasetVersion(Base):
    __tablename__ = "analytics_dataset_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    dataset_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    csv_content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AnalyticsPracticeSet(Base):
    __tablename__ = "analytics_practice_sets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    course_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_courses.id", ondelete="SET NULL"), nullable=True)
    module_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_modules.id", ondelete="SET NULL"), nullable=True, index=True)
    library: Mapped[str] = mapped_column(String(60), default="numpy", nullable=False, index=True)
    practice_level: Mapped[str] = mapped_column(String(40), default="guided_coding", nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), default="easy", nullable=False)
    topic_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False, index=True)
    assign_all: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    available_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ai_assistant_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ai_reveal_solution_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    questions: Mapped[list["AnalyticsQuestion"]] = relationship(
        "AnalyticsQuestion", back_populates="practice_set", order_by="AnalyticsQuestion.sort_order"
    )
    assignments: Mapped[list["AnalyticsAssignment"]] = relationship(
        "AnalyticsAssignment", back_populates="practice_set", cascade="all, delete-orphan"
    )


class AnalyticsQuestion(Base):
    __tablename__ = "analytics_questions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    practice_set_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_practice_sets.id", ondelete="SET NULL"), nullable=True, index=True)
    course_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_courses.id", ondelete="SET NULL"), nullable=True)
    module_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_modules.id", ondelete="SET NULL"), nullable=True, index=True)
    topic_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_topics.id", ondelete="SET NULL"), nullable=True, index=True)
    library: Mapped[str] = mapped_column(String(60), default="numpy", nullable=False, index=True)
    topic_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    subtopic: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    practice_level: Mapped[str] = mapped_column(String(40), default="guided_coding", nullable=False)
    question_type: Mapped[str] = mapped_column(String(40), default="guided_coding", nullable=False, index=True)
    difficulty: Mapped[str] = mapped_column(String(20), default="easy", nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    learning_objective: Mapped[str] = mapped_column(Text, default="", nullable=False)
    instructions: Mapped[str] = mapped_column(Text, default="", nullable=False)
    code_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    starter_code: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reference_solution: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_format: Mapped[str] = mapped_column(Text, default="", nullable=False)
    output_format: Mapped[str] = mapped_column(Text, default="", nullable=False)
    constraints: Mapped[str] = mapped_column(Text, default="", nullable=False)
    example_input: Mapped[str] = mapped_column(Text, default="", nullable=False)
    example_output: Mapped[str] = mapped_column(Text, default="", nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    options: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    correct_answer: Mapped[str] = mapped_column(Text, default="", nullable=False)
    required_concepts: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    required_functions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    prerequisite_topics: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    curriculum_validation_status: Mapped[str] = mapped_column(String(30), default="valid", nullable=False)
    validation_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    eval_mode: Mapped[str] = mapped_column(String(30), default="whitespace", nullable=False)
    dataset_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_datasets.id", ondelete="SET NULL"), nullable=True)
    execution_timeout_sec: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    memory_limit_mb: Mapped[int] = mapped_column(Integer, default=512, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False, index=True)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    practice_set: Mapped["AnalyticsPracticeSet | None"] = relationship("AnalyticsPracticeSet", back_populates="questions")
    hints: Mapped[list["AnalyticsHint"]] = relationship("AnalyticsHint", back_populates="question", cascade="all, delete-orphan", order_by="AnalyticsHint.hint_order")
    test_cases: Mapped[list["AnalyticsTestCase"]] = relationship("AnalyticsTestCase", back_populates="question", cascade="all, delete-orphan", order_by="AnalyticsTestCase.sort_order")


class AnalyticsQuestionOption(Base):
    __tablename__ = "analytics_question_options"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    option_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class AnalyticsHint(Base):
    __tablename__ = "analytics_hints"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    hint_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    hint_text: Mapped[str] = mapped_column(Text, nullable=False)

    question: Mapped["AnalyticsQuestion"] = relationship("AnalyticsQuestion", back_populates="hints")


class AnalyticsTestCase(Base):
    __tablename__ = "analytics_test_cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    input_data: Mapped[str] = mapped_column(Text, default="", nullable=False)
    expected_output: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    question: Mapped["AnalyticsQuestion"] = relationship("AnalyticsQuestion", back_populates="test_cases")


class AnalyticsReferenceSolution(Base):
    __tablename__ = "analytics_reference_solutions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_questions.id", ondelete="CASCADE"), unique=True, nullable=False)
    solution_code: Mapped[str] = mapped_column(Text, nullable=False)
    last_verified_status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    last_verified_output: Mapped[str] = mapped_column(Text, default="", nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AnalyticsQuestionDataset(Base):
    __tablename__ = "analytics_question_datasets"
    __table_args__ = (UniqueConstraint("question_id", "dataset_id", name="uq_analytics_q_dataset"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_questions.id", ondelete="CASCADE"), nullable=False)
    dataset_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_datasets.id", ondelete="CASCADE"), nullable=False)


class AnalyticsAssignment(Base):
    __tablename__ = "analytics_assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    practice_set_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_practice_sets.id", ondelete="CASCADE"), nullable=False, index=True)
    assignment_scope: Mapped[str] = mapped_column(String(20), default="batch", nullable=False)
    batch_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("batches.id", ondelete="CASCADE"), nullable=True, index=True)
    student_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=True, index=True)
    assigned_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    practice_set: Mapped["AnalyticsPracticeSet"] = relationship("AnalyticsPracticeSet", back_populates="assignments")


class AnalyticsAssignmentBatch(Base):
    __tablename__ = "analytics_assignment_batches"
    __table_args__ = (UniqueConstraint("practice_set_id", "batch_id", name="uq_analytics_set_batch"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    practice_set_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_practice_sets.id", ondelete="CASCADE"), nullable=False)
    batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("batches.id", ondelete="CASCADE"), nullable=False)


class AnalyticsAssignmentStudent(Base):
    __tablename__ = "analytics_assignment_students"
    __table_args__ = (UniqueConstraint("practice_set_id", "student_id", name="uq_analytics_set_student"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    practice_set_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_practice_sets.id", ondelete="CASCADE"), nullable=False)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False)


class AnalyticsAttempt(Base):
    __tablename__ = "analytics_attempts"
    __table_args__ = (UniqueConstraint("question_id", "student_id", name="uq_analytics_attempt_q_stu"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    practice_set_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_practice_sets.id", ondelete="SET NULL"), nullable=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), default="not_started", nullable=False)
    last_code: Mapped[str] = mapped_column(Text, default="", nullable=False)
    selected_answer: Mapped[str] = mapped_column(Text, default="", nullable=False)
    attempts_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    hints_revealed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    best_passed_tests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    time_taken_sec: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AnalyticsSubmission(Base):
    __tablename__ = "analytics_submissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    attempt_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_attempts.id", ondelete="SET NULL"), nullable=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    submitted_code: Mapped[str] = mapped_column(Text, default="", nullable=False)
    submitted_answer: Mapped[str] = mapped_column(Text, default="", nullable=False)
    submission_status: Mapped[str] = mapped_column(String(40), nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    passed_test_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_test_cases: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    execution_time_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    friendly_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    chart_images: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    test_results: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class AnalyticsTopicProgress(Base):
    __tablename__ = "analytics_topic_progress"
    __table_args__ = (UniqueConstraint("topic_id", "student_id", name="uq_analytics_topic_stu"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    topic_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_topics.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    questions_attempted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    correct_answers: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    incorrect_answers: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    coding_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    successful_submissions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_submissions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    hints_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_time_sec: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    common_errors: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AnalyticsStudentMastery(Base):
    __tablename__ = "analytics_student_mastery"
    __table_args__ = (UniqueConstraint("topic_id", "student_id", name="uq_analytics_mastery_stu"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    topic_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_topics.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    mastery_status: Mapped[str] = mapped_column(String(30), default="not_started", nullable=False)
    accuracy_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    streak_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    recommended_action: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AnalyticsFeedback(Base):
    __tablename__ = "analytics_feedback"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_questions.id", ondelete="CASCADE"), nullable=True, index=True)
    practice_set_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_practice_sets.id", ondelete="CASCADE"), nullable=True, index=True)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    comment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="open", nullable=False)
    admin_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AnalyticsGenerationRequest(Base):
    __tablename__ = "analytics_generation_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    course_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_courses.id", ondelete="SET NULL"), nullable=True)
    module_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_modules.id", ondelete="SET NULL"), nullable=True)
    library: Mapped[str] = mapped_column(String(60), default="numpy", nullable=False)
    practice_level: Mapped[str] = mapped_column(String(40), default="guided_coding", nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), default="easy", nullable=False)
    requested_count: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    generated_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rejected_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    provider_used: Mapped[str | None] = mapped_column(String(50), nullable=True)
    model_used: Mapped[str | None] = mapped_column(String(150), nullable=True)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="completed", nullable=False)
    rejection_notes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AnalyticsGeneratedQuestion(Base):
    __tablename__ = "analytics_generated_questions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    generation_request_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_generation_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("analytics_questions.id", ondelete="SET NULL"), nullable=True)
    raw_title: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    accepted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class AnalyticsValidationResult(Base):
    __tablename__ = "analytics_validation_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("analytics_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    validation_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    error_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AnalyticsBatchAccess(Base):
    __tablename__ = "analytics_batch_access"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    batch_id: Mapped[str] = mapped_column(String(36), ForeignKey("batches.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    learning_status: Mapped[str] = mapped_column(String(40), default="not_started", nullable=False)
    enabled_libraries: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    updated_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AnalyticsStudentAccess(Base):
    __tablename__ = "analytics_student_access"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    student_id: Mapped[str] = mapped_column(String(36), ForeignKey("students.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    override_mode: Mapped[str] = mapped_column(String(20), default="inherit", nullable=False)
    enabled_libraries: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_by: Mapped[str | None] = mapped_column(String(36), ForeignKey("admins.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
