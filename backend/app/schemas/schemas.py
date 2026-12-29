"""Pydantic v2 request and response schemas with strict student/admin projection separation."""

from datetime import date, datetime, time
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

QuestionTypeLiteral = Literal[
    "mcq",
    "multiple_select",
    "output_based",
    "debugging",
    "coding",
    "conceptual",
]

AIProviderLiteral = Literal[
    "gemini",
    "groq",
    "openrouter",
    "grok",
    "openai",
    "anthropic",
    "ollama",
    "openai_compatible",
]


# --- Auth ---

class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)


class StudentLoginRequest(BaseModel):
    identifier: str = Field(min_length=2, description="Username or email")
    password: str = Field(min_length=4)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Literal["admin", "student"]
    user: Dict[str, Any]


# --- Batches ---

class BatchCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    course_name: str = Field(default="Python Programming", min_length=2, max_length=150)
    description: Optional[str] = None
    start_date: Optional[date] = None


class BatchUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    course_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    description: Optional[str] = None
    start_date: Optional[date] = None
    is_active: Optional[bool] = None


class BatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    course_name: str
    description: Optional[str]
    start_date: Optional[date]
    is_active: bool
    student_count: int = 0
    analytics_enabled: bool = False
    analytics_status: str = "not_started"
    analytics_libraries: List[str] = Field(default_factory=list)
    created_at: datetime


# --- Students ---

class StudentCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=255)
    username: str = Field(min_length=3, max_length=100, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: EmailStr
    phone: Optional[str] = None
    password: Optional[str] = Field(default=None, min_length=6)
    batch_ids: List[str] = Field(default_factory=list)


class StudentUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    username: Optional[str] = Field(default=None, min_length=3, max_length=100, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    password: Optional[str] = Field(default=None, min_length=6)
    is_active: Optional[bool] = None
    batch_ids: Optional[List[str]] = None


class StudentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    student_code: str
    username: str
    email: str
    full_name: str
    phone: Optional[str]
    is_active: bool
    batches: List[Dict[str, str]] = Field(default_factory=list)
    created_at: datetime


class StudentCreateResponse(BaseModel):
    student: StudentOut
    temporary_password: Optional[str] = None


# --- Internal AI Question Generation & Evaluation ---

class TestCaseItem(BaseModel):
    input: str = ""
    expected_output: str
    weight: float = Field(default=1.0, gt=0)
    description: Optional[str] = None

    @field_validator("input", "expected_output", mode="before")
    @classmethod
    def coerce_str(cls, v: Any) -> str:
        if v is None:
            return ""
        return str(v)

    @field_validator("weight", mode="before")
    @classmethod
    def coerce_weight(cls, v: Any) -> float:
        if v is None or v == "":
            return 1.0
        return float(v)


class QuestionCreate(BaseModel):
    course_name: str = "Python Programming"
    topic: str = Field(min_length=1, max_length=150)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    question_type: QuestionTypeLiteral
    question_text: str = Field(min_length=5)
    code_snippet: Optional[str] = None
    marks: float = Field(gt=0)
    options: List[str] = Field(default_factory=list)
    correct_answer: Optional[str] = None
    acceptable_answers: List[str] = Field(default_factory=list)
    explanation: Optional[str] = None
    starter_code: Optional[str] = None
    reference_solution: Optional[str] = None
    constraints: Optional[str] = None
    input_description: Optional[str] = None
    output_description: Optional[str] = None
    public_test_cases: List[TestCaseItem] = Field(default_factory=list)
    hidden_test_cases: List[TestCaseItem] = Field(default_factory=list)
    execution_timeout_sec: int = Field(default=5, ge=1, le=20)
    memory_limit_mb: int = Field(default=128, ge=32, le=512)
    is_ai_generated: bool = True
    is_approved: bool = True

    @field_validator("options")
    @classmethod
    def validate_options(cls, v: List[str], info) -> List[str]:
        qtype = info.data.get("question_type")
        if qtype in ("mcq", "multiple_select", "output_based", "debugging") and len(v) < 2:
            raise ValueError("Objective questions require at least 2 options.")
        return v


class QuestionUpdate(BaseModel):
    course_name: Optional[str] = None
    topic: Optional[str] = None
    difficulty: Optional[Literal["easy", "medium", "hard"]] = None
    question_type: Optional[QuestionTypeLiteral] = None
    question_text: Optional[str] = None
    code_snippet: Optional[str] = None
    marks: Optional[float] = Field(default=None, gt=0)
    options: Optional[List[str]] = None
    correct_answer: Optional[str] = None
    acceptable_answers: Optional[List[str]] = None
    explanation: Optional[str] = None
    starter_code: Optional[str] = None
    reference_solution: Optional[str] = None
    constraints: Optional[str] = None
    input_description: Optional[str] = None
    output_description: Optional[str] = None
    public_test_cases: Optional[List[TestCaseItem]] = None
    hidden_test_cases: Optional[List[TestCaseItem]] = None
    execution_timeout_sec: Optional[int] = Field(default=None, ge=1, le=20)
    memory_limit_mb: Optional[int] = Field(default=None, ge=32, le=512)
    is_approved: Optional[bool] = None


class AdminQuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    course_name: str
    topic: str
    difficulty: str
    question_type: str
    question_text: str
    code_snippet: Optional[str]
    marks: float
    options: List[str]
    correct_answer: Optional[str]
    acceptable_answers: List[str] = Field(default_factory=list)
    explanation: Optional[str]
    starter_code: Optional[str]
    reference_solution: Optional[str] = None
    constraints: Optional[str] = None
    input_description: Optional[str] = None
    output_description: Optional[str] = None
    public_test_cases: List[Dict[str, Any]]
    hidden_test_cases: List[Dict[str, Any]]
    execution_timeout_sec: int
    memory_limit_mb: int
    is_ai_generated: bool
    is_approved: bool
    created_at: datetime


class PublicTestCaseView(BaseModel):
    input: str
    expected_output: str
    weight: float
    description: Optional[str] = None


class StudentQuestionView(BaseModel):
    """Strict student-safe projection: NEVER exposes correct_answer, acceptable_answers, explanation, or hidden_test_cases."""
    question_id: str
    question_order: int
    topic: str
    difficulty: str
    question_type: QuestionTypeLiteral
    question_text: str
    code_snippet: Optional[str] = None
    marks: float
    options: List[str] = Field(default_factory=list)
    starter_code: Optional[str] = None
    constraints: Optional[str] = None
    input_description: Optional[str] = None
    output_description: Optional[str] = None
    public_test_cases: List[PublicTestCaseView] = Field(default_factory=list)
    selected_option: Optional[str] = None
    selected_options: List[str] = Field(default_factory=list)
    text_answer: Optional[str] = None
    submitted_code: Optional[str] = None
    marked_for_review: bool = False
    visited: bool = False


class AIGenerateRequest(BaseModel):
    syllabus_prompt: Optional[str] = None
    course_name: str = "Python Programming"
    coding_language: str = "python"
    completed_topics: List[str] = Field(default_factory=list)
    strict_curriculum: bool = False
    syllabus_text: Optional[str] = None
    difficulty: Literal["easy", "medium", "hard", "mixed"] = "medium"
    mcq_count: int = Field(default=5, ge=0, le=100)
    multiple_select_count: int = Field(default=0, ge=0, le=100)
    output_count: int = Field(default=0, ge=0, le=100)
    debugging_count: int = Field(default=0, ge=0, le=100)
    coding_count: int = Field(default=0, ge=0, le=50)
    conceptual_count: int = Field(default=0, ge=0, le=100)
    easy_count: int = Field(default=0, ge=0, le=200)
    medium_count: int = Field(default=0, ge=0, le=200)
    hard_count: int = Field(default=0, ge=0, le=200)
    total_marks: float = Field(default=20.0, gt=0)
    additional_instructions: str = "Generate questions strictly from the provided syllabus topics and reference content."


class AIRegenerateSingleRequest(BaseModel):
    course_name: str = "Python Programming"
    topic: str
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    question_type: QuestionTypeLiteral
    marks: float = 2.0
    completed_topics: List[str] = Field(default_factory=list)
    additional_instructions: str = ""


class AIApproveRequest(BaseModel):
    questions: List[QuestionCreate]


# --- Exams ---

ExamStatusLiteral = Literal[
    "draft",
    "published",
    "scheduled",
    "active",
    "live",
    "completed",
    "cancelled",
    "archived",
]


class ExamCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: Optional[str] = None
    course_name: str = "Python Programming"
    coding_language: str = "python"
    batch_id: Optional[str] = None
    batch_ids: List[str] = Field(default_factory=list)
    student_ids: List[str] = Field(default_factory=list)
    excluded_student_ids: List[str] = Field(default_factory=list)
    proctoring_student_ids: Optional[List[str]] = None
    syllabus_topics: List[str] = Field(default_factory=list)
    syllabus_text: Optional[str] = None
    exam_date: date
    start_time: time
    end_time: time
    duration_minutes: int = Field(gt=0, le=360)
    total_marks: float = Field(gt=0)
    passing_marks: Optional[float] = Field(default=None, ge=0)
    passing_percentage: float = Field(default=40.0, ge=0, le=100)
    mcq_count: int = Field(default=0, ge=0)
    multiple_select_count: int = Field(default=0, ge=0)
    output_count: int = Field(default=0, ge=0)
    debugging_count: int = Field(default=0, ge=0)
    coding_count: int = Field(default=0, ge=0)
    conceptual_count: int = Field(default=0, ge=0)
    easy_count: int = Field(default=0, ge=0)
    medium_count: int = Field(default=0, ge=0)
    hard_count: int = Field(default=0, ge=0)
    difficulty: Literal["easy", "medium", "hard", "mixed"] = "mixed"
    negative_marking_enabled: bool = False
    negative_marks_per_wrong: float = Field(default=0.0, ge=0)
    randomize_questions: bool = True
    randomize_options: bool = True
    allow_navigation: bool = True
    max_attempts: int = Field(default=1, ge=1, le=5)
    warning_threshold: int = Field(default=5, ge=1, le=50)
    max_tab_switches: int = Field(default=2, ge=1, le=10)
    remind_24h: bool = True
    remind_1h: bool = True
    remind_on_start: bool = False
    require_camera_proctoring: bool = True
    require_fullscreen: bool = True
    monitor_tab_switch: bool = True
    detect_multiple_faces: bool = True
    detect_no_face: bool = True
    require_microphone: bool = False
    capture_evidence: bool = False
    proctor_browser_visibility: bool = True
    proctor_copy_paste_restrict: bool = True
    proctor_camera_disconnect_alert: bool = True
    proctor_auto_submit_timer: bool = True
    evidence_retention_days: int = Field(default=30, ge=1, le=365)
    allow_question_pool_reuse: bool = True
    max_tokens_budget: Optional[int] = Field(default=200000, ge=5000, le=5000000)
    max_tokens_per_student: Optional[int] = Field(default=12000, ge=1000, le=100000)
    selected_ai_provider: Optional[str] = None
    selected_ai_model: Optional[str] = None
    paper_reserve_ratio: float = Field(default=1.5, ge=1.0, le=5.0)
    reference_study_material: Optional[str] = None
    results_released: bool = False
    instructions: Optional[str] = None


class ExamUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=255)
    description: Optional[str] = None
    course_name: Optional[str] = None
    coding_language: Optional[str] = None
    batch_id: Optional[str] = None
    batch_ids: Optional[List[str]] = None
    student_ids: Optional[List[str]] = None
    excluded_student_ids: Optional[List[str]] = None
    proctoring_student_ids: Optional[List[str]] = None
    syllabus_topics: Optional[List[str]] = None
    syllabus_text: Optional[str] = None
    exam_date: Optional[date] = None
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    duration_minutes: Optional[int] = Field(default=None, gt=0, le=360)
    total_marks: Optional[float] = Field(default=None, gt=0)
    passing_marks: Optional[float] = Field(default=None, ge=0)
    passing_percentage: Optional[float] = Field(default=None, ge=0, le=100)
    mcq_count: Optional[int] = Field(default=None, ge=0)
    multiple_select_count: Optional[int] = Field(default=None, ge=0)
    output_count: Optional[int] = Field(default=None, ge=0)
    debugging_count: Optional[int] = Field(default=None, ge=0)
    coding_count: Optional[int] = Field(default=None, ge=0)
    conceptual_count: Optional[int] = Field(default=None, ge=0)
    easy_count: Optional[int] = Field(default=None, ge=0)
    medium_count: Optional[int] = Field(default=None, ge=0)
    hard_count: Optional[int] = Field(default=None, ge=0)
    difficulty: Optional[Literal["easy", "medium", "hard", "mixed"]] = None
    negative_marking_enabled: Optional[bool] = None
    negative_marks_per_wrong: Optional[float] = Field(default=None, ge=0)
    randomize_questions: Optional[bool] = None
    randomize_options: Optional[bool] = None
    allow_navigation: Optional[bool] = None
    max_attempts: Optional[int] = Field(default=None, ge=1, le=5)
    warning_threshold: Optional[int] = Field(default=None, ge=1, le=50)
    max_tab_switches: Optional[int] = Field(default=None, ge=1, le=10)
    remind_24h: Optional[bool] = None
    remind_1h: Optional[bool] = None
    remind_on_start: Optional[bool] = None
    require_camera_proctoring: Optional[bool] = None
    require_fullscreen: Optional[bool] = None
    monitor_tab_switch: Optional[bool] = None
    detect_multiple_faces: Optional[bool] = None
    detect_no_face: Optional[bool] = None
    require_microphone: Optional[bool] = None
    capture_evidence: Optional[bool] = None
    proctor_browser_visibility: Optional[bool] = None
    proctor_copy_paste_restrict: Optional[bool] = None
    proctor_camera_disconnect_alert: Optional[bool] = None
    proctor_auto_submit_timer: Optional[bool] = None
    evidence_retention_days: Optional[int] = Field(default=None, ge=1, le=365)
    allow_question_pool_reuse: Optional[bool] = None
    max_tokens_budget: Optional[int] = Field(default=None, ge=5000, le=5000000)
    max_tokens_per_student: Optional[int] = Field(default=None, ge=1000, le=100000)
    selected_ai_provider: Optional[str] = None
    selected_ai_model: Optional[str] = None
    paper_reserve_ratio: Optional[float] = Field(default=None, ge=1.0, le=5.0)
    reference_study_material: Optional[str] = None
    results_released: Optional[bool] = None
    instructions: Optional[str] = None
    status: Optional[ExamStatusLiteral] = None


class ExamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: Optional[str]
    course_name: str
    coding_language: str = "python"
    batch_id: Optional[str]
    batch_ids: List[str] = Field(default_factory=list)
    batch_name: Optional[str] = None
    assigned_student_ids: List[str] = Field(default_factory=list)
    proctoring_enabled_student_ids: List[str] = Field(default_factory=list)
    proctoring_disabled_student_ids: List[str] = Field(default_factory=list)
    syllabus_topics: List[str]
    syllabus_snapshot: List[str] = Field(default_factory=list)
    papers_outdated: bool = False
    has_syllabus_document: bool = False
    exam_date: date
    start_time: time
    end_time: time
    duration_minutes: int
    total_marks: float
    passing_marks: float
    passing_percentage: float
    mcq_count: int
    multiple_select_count: int
    output_count: int
    debugging_count: int
    coding_count: int
    conceptual_count: int
    easy_count: int
    medium_count: int
    hard_count: int
    difficulty: str
    negative_marking_enabled: bool
    negative_marks_per_wrong: float
    randomize_questions: bool
    randomize_options: bool
    allow_navigation: bool
    max_attempts: int
    warning_threshold: int
    max_tab_switches: int = 2
    remind_24h: bool
    remind_1h: bool
    remind_on_start: bool
    require_camera_proctoring: bool = True
    require_fullscreen: bool = True
    monitor_tab_switch: bool = True
    detect_multiple_faces: bool = True
    detect_no_face: bool = True
    require_microphone: bool = False
    capture_evidence: bool = False
    proctor_browser_visibility: bool = True
    proctor_copy_paste_restrict: bool = True
    proctor_camera_disconnect_alert: bool = True
    proctor_auto_submit_timer: bool = True
    evidence_retention_days: int = 30
    allow_question_pool_reuse: bool = True
    max_tokens_budget: int = 200000
    max_tokens_per_student: int = 12000
    question_bank_version: int = 1
    papers_ready: bool = False
    selected_ai_provider: Optional[str] = None
    selected_ai_model: Optional[str] = None
    paper_reserve_ratio: float = 1.5
    reference_study_material: Optional[str] = None
    latest_start_time: Optional[str] = None
    results_released: bool
    instructions: Optional[str]
    status: str
    is_archived: bool = False
    archived_at: Optional[datetime] = None
    archived_by: Optional[str] = None
    pre_archive_status: Optional[str] = None
    assigned_student_count: int = 0
    allocated_student_count: int = 0
    attempt_count: int = 0
    created_at: datetime


# --- Exam Execution, Answers, Code Execution, Monitoring ---

class StartExamRequest(BaseModel):
    access_code: str = Field(min_length=4, max_length=64)
    camera_consent_given: bool


class SaveAnswerRequest(BaseModel):
    question_id: str
    selected_option: Optional[str] = None
    selected_options: Optional[List[str]] = None
    text_answer: Optional[str] = None
    submitted_code: Optional[str] = None
    marked_for_review: Optional[bool] = None
    visited: bool = True


class RunCodeRequest(BaseModel):
    question_id: str
    source_code: str = Field(max_length=50000)
    stdin_input: str = Field(default="", max_length=10000)


class SubmitCodeRequest(BaseModel):
    question_id: str
    source_code: str = Field(max_length=50000)


class MonitoringEventRequest(BaseModel):
    event_type: Literal[
        "camera_started",
        "camera_stopped",
        "camera_denied",
        "camera_obstructed",
        "camera_restored",
        "microphone_denied",
        "face_detected",
        "face_restored",
        "face_missing",
        "prolonged_face_absence",
        "face_off_center",
        "multiple_faces",
        "scene_change",
        "low_light",
        "overexposure",
        "excessive_darkness",
        "lighting_ok",
        "tab_switch",
        "tab_returned",
        "visibility_hidden",
        "window_blur",
        "fullscreen_exit",
        "fullscreen_entered",
        "copy_attempt",
        "paste_attempt",
        "cut_attempt",
        "print_attempt",
        "screenshot_shortcut_attempt",
        "page_navigation",
        "context_menu",
        "multiple_session_detected",
    ]
    duration_seconds: int = Field(default=0, ge=0, le=86400)
    confidence_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    details: Dict[str, Any] = Field(default_factory=dict)


class MonitoringEventReviewRequest(BaseModel):
    review_status: Literal["pending", "confirmed", "dismissed"]
    review_notes: Optional[str] = Field(default=None, max_length=500)


class ExamBankQuestionUpdate(BaseModel):
    question_text: Optional[str] = Field(default=None, min_length=3)
    topic: Optional[str] = None
    difficulty: Optional[Literal["easy", "medium", "hard"]] = None
    question_type: Optional[QuestionTypeLiteral] = None
    code_snippet: Optional[str] = None
    marks: Optional[float] = Field(default=None, gt=0)
    options: Optional[List[str]] = None
    correct_answer: Optional[str] = None
    explanation: Optional[str] = None
    starter_code: Optional[str] = None
    reference_solution: Optional[str] = None
    input_description: Optional[str] = None
    output_description: Optional[str] = None
    constraints: Optional[str] = None
    public_test_cases: Optional[List[TestCaseItem]] = None
    hidden_test_cases: Optional[List[TestCaseItem]] = None


class ExamBankReorderRequest(BaseModel):
    question_ids: List[str] = Field(min_length=1)


class ExamAssignmentsPutRequest(BaseModel):
    assign_all: bool = False
    batch_ids: List[str] = Field(default_factory=list)
    student_ids: List[str] = Field(default_factory=list)
    excluded_student_ids: List[str] = Field(default_factory=list)
    proctoring_enabled_student_ids: Optional[List[str]] = None
    default_camera_proctoring: Optional[bool] = None


class ExamProctoringStudentsPutRequest(BaseModel):
    student_settings: Dict[str, bool] = Field(default_factory=dict)
    select_all: Optional[bool] = None


class EvidenceUploadRequest(BaseModel):
    event_type: str = Field(min_length=2, max_length=64)
    image_data_url: str = Field(min_length=20, max_length=400000)


class PermanentDeleteExamRequest(BaseModel):
    confirm_title: str = Field(min_length=1)
    confirm_phrase: str = Field(min_length=1)


class InstituteSettingsUpdate(BaseModel):
    institute_name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    logo_url: Optional[str] = None
    support_email: Optional[str] = None
    default_ai_provider: Optional[AIProviderLiteral] = None
    ai_model: Optional[str] = Field(default=None, max_length=100)
    ai_base_url: Optional[str] = None
    ai_api_key: Optional[str] = Field(default=None, max_length=512)
    clear_ai_key: Optional[bool] = None
    fallback_ai_provider: Optional[AIProviderLiteral] = None
    fallback_ai_model: Optional[str] = Field(default=None, max_length=100)
    fallback_ai_base_url: Optional[str] = None
    fallback_ai_api_key: Optional[str] = Field(default=None, max_length=512)
    clear_fallback_ai_key: Optional[bool] = None
    default_passing_percentage: Optional[float] = Field(default=None, ge=0, le=100)
    default_duration_minutes: Optional[int] = Field(default=None, ge=5, le=360)
    default_warning_threshold: Optional[int] = Field(default=None, ge=1, le=50)
    max_ai_concurrency: Optional[int] = Field(default=None, ge=1, le=32)
    default_max_tokens_per_student: Optional[int] = Field(default=None, ge=1000, le=100000)
    auto_release_results: Optional[bool] = None
    default_instructions: Optional[str] = None


class AITestConnectionRequest(BaseModel):
    provider: Optional[AIProviderLiteral] = None
    model: Optional[str] = Field(default=None, max_length=150)
    base_url: Optional[str] = None
    api_key: Optional[str] = Field(default=None, max_length=512)
    target: Literal["primary", "fallback"] = "primary"


class AIProviderConfigUpdate(BaseModel):
    is_enabled: Optional[bool] = None
    priority_order: Optional[int] = Field(default=None, ge=1, le=100)
    role: Optional[Literal["primary", "fallback", "alternative"]] = None
    model_name: Optional[str] = Field(default=None, max_length=150)
    base_url: Optional[str] = None
    api_key: Optional[str] = Field(default=None, max_length=512)
    clear_api_key: Optional[bool] = None


class AIProviderTestRequest(BaseModel):
    model_name: Optional[str] = Field(default=None, max_length=150)
    base_url: Optional[str] = None
    api_key: Optional[str] = Field(default=None, max_length=512)


class GeneratePapersRequest(BaseModel):
    provider: Optional[str] = None
    model: Optional[str] = None
    reserve_ratio: float = Field(default=1.5, ge=1.0, le=5.0)
    resume: bool = True
    background: bool = False
    mode: Literal["full", "bank", "missing", "assemble"] = "full"
    only_types: Optional[List[str]] = None
    assemble_if_ready: bool = True


class RegenerateStudentPaperRequest(BaseModel):
    reason: Optional[str] = Field(default="Admin manual paper regeneration", max_length=255)
