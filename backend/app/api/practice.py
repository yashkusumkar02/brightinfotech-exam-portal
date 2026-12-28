"""DRISHTI Practice Arena API: Admin Practice Management, Analytics & Student Coding Workspace."""

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.curriculum import CURRICULUM_MODULES, PRACTICE_QUESTION_TYPES, SUPPORTED_LANGUAGES
from app.ai.practice_generator import generate_practice_questions_with_ai
from app.ai.question_generator import AIProviderError, acquire_ai_generation_slot, compute_question_fingerprint
from app.code_execution.sandbox import execute_python_code
from app.core.database import get_db
from app.models.models import (
    AIGenerationLog,
    Admin,
    Batch,
    BatchStudent,
    Exam,
    InstituteSettings,
    PracticeAssignment,
    PracticeAttempt,
    PracticeFeedback,
    PracticeHint,
    PracticeQuestion,
    PracticeSubmission,
    PracticeTestCase,
    QuestionBank,
    Student,
)
from app.security.auth import get_current_admin, get_current_student
from app.security.rate_limit import enforce_rate_limit
from app.services.ai_provider_manager import get_ordered_provider_chain, record_provider_health
from app.services.exam_lifecycle import IST_TZ

router = APIRouter(tags=["Practice Arena"])

PRACTICE_TOPICS = [
    "Variables",
    "Data Types",
    "Operators",
    "Conditional Statements",
    "Loops",
    "Nested Loops",
    "Functions",
    "Lists",
    "Tuples",
    "Sets",
    "Dictionaries",
    "Strings",
    "File Handling",
    "Other Python Topics",
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ist_group_date(dt: Optional[datetime]) -> str:
    ref = dt or _utcnow()
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    return ref.astimezone(IST_TZ).strftime("%Y-%m-%d")


def _normalize_output(text: str) -> str:
    return "\n".join(line.rstrip() for line in (text or "").replace("\r\n", "\n").strip().splitlines())


# --- Pydantic Schemas ---


class PracticeTestCaseIn(BaseModel):
    input_data: str = ""
    expected_output: str = ""
    is_hidden: bool = False


class PracticeHintIn(BaseModel):
    hint_text: str = Field(..., min_length=1, max_length=2000)


class PracticeQuestionUpsert(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    language: str = Field(default="python", max_length=40)
    topic: str = Field(default="Variables", max_length=100)
    difficulty: Literal["easy", "medium", "hard"] = "easy"
    description: str = Field(..., min_length=3)
    input_format: str = ""
    output_format: str = ""
    constraints: str = ""
    example_input: str = ""
    example_output: str = ""
    explanation: str = ""
    starter_code: str = "# Write your Python solution here\n"
    status: Literal["draft", "published"] = "draft"
    execution_timeout_sec: int = Field(default=5, ge=1, le=15)
    memory_limit_mb: int = Field(default=128, ge=64, le=512)
    assign_all: bool = False
    batch_ids: List[str] = Field(default_factory=list)
    student_ids: List[str] = Field(default_factory=list)
    test_cases: List[PracticeTestCaseIn] = Field(default_factory=list)
    hints: List[PracticeHintIn] = Field(default_factory=list)


class PracticeRunRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=50000)
    stdin_input: str = Field(default="", max_length=20000)


class PracticeSubmitRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=50000)
    language: str = Field(default="python", max_length=40)


class PracticeAIGenerateRequest(BaseModel):
    count: int = Field(default=3, ge=1, le=15)
    language: str = Field(default="python", max_length=40)
    topic: str = Field(default="Mixed", max_length=100)
    difficulty: Literal["easy", "medium", "hard", "mixed"] = "easy"
    question_type: str = Field(default="basic_coding", max_length=60)
    completed_topics: List[str] = Field(default_factory=list)
    learning_stage: Literal["basics", "conditions", "loops", "functions", "lists_strings", "full"] = "loops"
    instructions: str = Field(default="", max_length=2000)
    provider_override: Optional[str] = Field(default=None, max_length=50)
    status: Literal["draft", "published"] = "draft"
    assign_all: bool = True
    batch_ids: List[str] = Field(default_factory=list)
    student_ids: List[str] = Field(default_factory=list)


class PracticeApproveRequest(BaseModel):
    publish: bool = True
    assign_all: Optional[bool] = None
    batch_ids: Optional[List[str]] = None
    student_ids: Optional[List[str]] = None


class PracticeFeedbackCreate(BaseModel):
    category: Literal[
        "too_difficult",
        "unfamiliar_concept",
        "unclear_statement",
        "incorrect_example",
        "test_case_issue",
        "editor_issue",
        "other",
    ]
    comment: str = Field(default="", max_length=2000)


class PracticeFeedbackReview(BaseModel):
    status: Literal["open", "reviewed", "resolved"]
    admin_notes: Optional[str] = Field(default=None, max_length=2000)


# --- Authorization & Helpers ---


def _student_batch_ids(db: Session, student_id: str) -> set[str]:
    rows = db.query(BatchStudent.batch_id).filter(BatchStudent.student_id == student_id).all()
    return {r[0] for r in rows}


def _eligible_student_ids_for_question(db: Session, question: PracticeQuestion) -> set[str]:
    assignments = question.assignments or []
    if not assignments:
        return set()
    eligible: set[str] = set()
    has_all = any(a.assignment_scope == "all" for a in assignments)
    if has_all:
        rows = db.query(Student.id).filter(Student.is_active.is_(True)).all()
        return {r[0] for r in rows}
    batch_ids = [a.batch_id for a in assignments if a.assignment_scope == "batch" and a.batch_id]
    if batch_ids:
        b_rows = db.query(BatchStudent.student_id).filter(BatchStudent.batch_id.in_(batch_ids)).all()
        eligible.update(r[0] for r in b_rows)
    for a in assignments:
        if a.assignment_scope == "student" and a.student_id:
            eligible.add(a.student_id)
    if not eligible:
        return set()
    active_rows = (
        db.query(Student.id)
        .filter(Student.id.in_(list(eligible)), Student.is_active.is_(True))
        .all()
    )
    return {r[0] for r in active_rows}


def _student_has_access(db: Session, question: PracticeQuestion, student: Student) -> tuple[bool, Optional[datetime]]:
    if question.status != "published":
        return False, None
    assignments = question.assignments or []
    if not assignments:
        return False, None
    stu_batches = _student_batch_ids(db, student.id)
    earliest_assigned: Optional[datetime] = None
    matched = False
    for a in assignments:
        if a.assignment_scope == "all":
            matched = True
        elif a.assignment_scope == "batch" and a.batch_id in stu_batches:
            matched = True
        elif a.assignment_scope == "student" and a.student_id == student.id:
            matched = True
        else:
            continue
        if earliest_assigned is None or (a.assigned_at and a.assigned_at < earliest_assigned):
            earliest_assigned = a.assigned_at
    return matched, earliest_assigned


def _get_or_create_attempt(db: Session, question: PracticeQuestion, student: Student) -> PracticeAttempt:
    attempt = (
        db.query(PracticeAttempt)
        .filter(PracticeAttempt.question_id == question.id, PracticeAttempt.student_id == student.id)
        .first()
    )
    if not attempt:
        attempt = PracticeAttempt(
            question_id=question.id,
            student_id=student.id,
            status="not_started",
            last_code=question.starter_code or "# Write your Python solution here\n",
            total_tests=len(question.test_cases or []),
        )
        db.add(attempt)
        db.flush()
    return attempt


def _replace_children(db: Session, question: PracticeQuestion, payload: PracticeQuestionUpsert) -> None:
    db.query(PracticeAssignment).filter(PracticeAssignment.question_id == question.id).delete()
    db.query(PracticeTestCase).filter(PracticeTestCase.question_id == question.id).delete()
    db.query(PracticeHint).filter(PracticeHint.question_id == question.id).delete()
    db.flush()

    if payload.assign_all:
        db.add(PracticeAssignment(question_id=question.id, assignment_scope="all"))
    for bid in dict.fromkeys(b for b in payload.batch_ids if b):
        db.add(PracticeAssignment(question_id=question.id, assignment_scope="batch", batch_id=bid))
    for sid in dict.fromkeys(s for s in payload.student_ids if s):
        db.add(PracticeAssignment(question_id=question.id, assignment_scope="student", student_id=sid))

    for idx, tc in enumerate(payload.test_cases, start=1):
        db.add(
            PracticeTestCase(
                question_id=question.id,
                input_data=tc.input_data or "",
                expected_output=tc.expected_output or "",
                is_hidden=bool(tc.is_hidden),
                sort_order=idx,
            )
        )

    for idx, h in enumerate(payload.hints, start=1):
        text = (h.hint_text or "").strip()
        if text:
            db.add(PracticeHint(question_id=question.id, hint_order=idx, hint_text=text))


def _serialize_admin_question(db: Session, q: PracticeQuestion, include_details: bool = False) -> Dict[str, Any]:
    assignments = q.assignments or []
    assign_all = any(a.assignment_scope == "all" for a in assignments)
    batch_ids = [a.batch_id for a in assignments if a.assignment_scope == "batch" and a.batch_id]
    student_ids = [a.student_id for a in assignments if a.assignment_scope == "student" and a.student_id]
    batch_names = []
    if batch_ids:
        batch_names = [b.name for b in db.query(Batch).filter(Batch.id.in_(batch_ids)).all()]

    attempts = q.attempts or []
    submissions = q.submissions or []
    feedbacks = q.feedbacks or []
    completed_count = sum(1 for a in attempts if a.status == "completed")
    in_progress_count = sum(1 for a in attempts if a.status == "in_progress")
    eligible_count = len(_eligible_student_ids_for_question(db, q))

    base: Dict[str, Any] = {
        "id": q.id,
        "title": q.title,
        "language": q.language,
        "topic": q.topic,
        "difficulty": q.difficulty,
        "description": q.description,
        "status": q.status,
        "is_approved": bool(getattr(q, "is_approved", True)),
        "curriculum_topics": list(getattr(q, "curriculum_topics", None) or []),
        "validation_summary": dict(getattr(q, "validation_summary", None) or {}),
        "assign_all": assign_all,
        "batch_ids": batch_ids,
        "batch_names": batch_names,
        "student_ids": student_ids,
        "eligible_students": eligible_count,
        "test_cases_count": len(q.test_cases or []),
        "hidden_test_cases_count": sum(1 for tc in (q.test_cases or []) if tc.is_hidden),
        "hints_count": len(q.hints or []),
        "submissions_count": len(submissions),
        "feedback_count": len(feedbacks),
        "open_feedback_count": sum(1 for fb in feedbacks if fb.status == "open"),
        "completed_count": completed_count,
        "in_progress_count": in_progress_count,
        "published_at": q.published_at.isoformat() if q.published_at else None,
        "created_at": q.created_at.isoformat() if q.created_at else None,
        "updated_at": q.updated_at.isoformat() if q.updated_at else None,
        "group_date": _ist_group_date(q.published_at or q.created_at),
    }
    if include_details:
        base.update({
            "input_format": q.input_format,
            "output_format": q.output_format,
            "constraints": q.constraints,
            "example_input": q.example_input,
            "example_output": q.example_output,
            "explanation": q.explanation,
            "starter_code": q.starter_code,
            "reference_solution": getattr(q, "reference_solution", None),
            "execution_timeout_sec": q.execution_timeout_sec,
            "memory_limit_mb": q.memory_limit_mb,
            "test_cases": [
                {
                    "id": tc.id,
                    "input_data": tc.input_data,
                    "expected_output": tc.expected_output,
                    "is_hidden": tc.is_hidden,
                    "sort_order": tc.sort_order,
                }
                for tc in (q.test_cases or [])
            ],
            "hints": [
                {"id": h.id, "hint_order": h.hint_order, "hint_text": h.hint_text}
                for h in (q.hints or [])
            ],
        })
    return base


def _evaluate_test_cases(
    code: str,
    test_cases: List[PracticeTestCase],
    *,
    timeout_sec: int,
    memory_mb: int,
    reveal_hidden: bool = False,
) -> Dict[str, Any]:
    """Run code safely against test cases inside isolated sandbox without exposing hidden expectations."""
    if not test_cases:
        res = execute_python_code(code, "", timeout_sec=timeout_sec, memory_limit_mb=memory_mb)
        if res.status == "syntax_error":
            sub_status = "Compilation Error"
        elif res.status == "timeout":
            sub_status = "Time Limit Exceeded"
        elif res.status == "blocked":
            sub_status = "Blocked"
        elif res.status != "completed":
            sub_status = "Runtime Error"
        else:
            sub_status = "Accepted"
        return {
            "submission_status": sub_status,
            "passed": 1 if sub_status == "Accepted" else 0,
            "total": 1 if sub_status == "Accepted" else 1,
            "total_time_ms": res.execution_time_ms,
            "error_message": res.stderr or None,
            "results": [],
        }

    results: List[Dict[str, Any]] = []
    passed = 0
    total_time = 0
    first_error_status: Optional[str] = None
    first_error_msg: Optional[str] = None

    for idx, tc in enumerate(test_cases, start=1):
        res = execute_python_code(
            code,
            tc.input_data or "",
            timeout_sec=timeout_sec,
            memory_limit_mb=memory_mb,
        )
        total_time += int(res.execution_time_ms or 0)

        if res.status in ("syntax_error", "timeout", "blocked", "runtime_error"):
            if res.status == "syntax_error":
                err_status = "Compilation Error"
            elif res.status == "timeout":
                err_status = "Time Limit Exceeded"
            elif res.status == "blocked":
                err_status = "Blocked"
            else:
                err_status = "Runtime Error"
            if first_error_status is None:
                first_error_status = err_status
                first_error_msg = res.stderr
            item = {
                "case_number": idx,
                "is_hidden": bool(tc.is_hidden),
                "passed": False,
                "status": err_status,
                "execution_time_ms": res.execution_time_ms,
                "error_message": res.stderr,
            }
            if not tc.is_hidden or reveal_hidden:
                item["input_data"] = tc.input_data
                item["expected_output"] = tc.expected_output
                item["actual_output"] = res.stdout
            results.append(item)
            # Syntax error or blocked policy fails identically across remaining cases -> stop fast
            if res.status in ("syntax_error", "blocked"):
                break
            continue

        actual_norm = _normalize_output(res.stdout)
        expected_norm = _normalize_output(tc.expected_output)
        ok = actual_norm == expected_norm
        if ok:
            passed += 1
        item = {
            "case_number": idx,
            "is_hidden": bool(tc.is_hidden),
            "passed": ok,
            "status": "Passed" if ok else "Failed",
            "execution_time_ms": res.execution_time_ms,
            "error_message": None,
        }
        if not tc.is_hidden or reveal_hidden:
            item["input_data"] = tc.input_data
            item["expected_output"] = tc.expected_output
            item["actual_output"] = res.stdout.rstrip("\n")
        results.append(item)

    total = len(test_cases)
    if passed == total:
        final_status = "Accepted"
    elif first_error_status:
        final_status = first_error_status
    else:
        final_status = "Wrong Answer"

    return {
        "submission_status": final_status,
        "passed": passed,
        "total": total,
        "total_time_ms": total_time,
        "error_message": first_error_msg,
        "results": results,
    }


# =====================================================================
# ADMIN PRACTICE MANAGEMENT & ANALYTICS
# =====================================================================


@router.get("/admin/practice/questions")
def admin_list_practice_questions(
    topic: Optional[str] = Query(default=None),
    difficulty: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(PracticeQuestion)
    if topic:
        q = q.filter(PracticeQuestion.topic == topic)
    if difficulty:
        q = q.filter(PracticeQuestion.difficulty == difficulty)
    if status_filter:
        q = q.filter(PracticeQuestion.status == status_filter)
    rows = q.order_by(PracticeQuestion.created_at.desc()).all()
    if search and search.strip():
        needle = search.strip().lower()
        rows = [
            r
            for r in rows
            if needle in r.title.lower() or needle in r.topic.lower() or needle in (r.description or "").lower()
        ]
    return [_serialize_admin_question(db, r, include_details=False) for r in rows]


@router.post("/admin/practice/questions", status_code=status.HTTP_201_CREATED)
def admin_create_practice_question(
    payload: PracticeQuestionUpsert,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = PracticeQuestion(
        title=payload.title.strip(),
        language=(payload.language or "python").strip().lower(),
        topic=payload.topic.strip(),
        difficulty=payload.difficulty,
        description=payload.description.strip(),
        input_format=payload.input_format,
        output_format=payload.output_format,
        constraints=payload.constraints,
        example_input=payload.example_input,
        example_output=payload.example_output,
        explanation=payload.explanation,
        starter_code=payload.starter_code,
        status=payload.status,
        execution_timeout_sec=payload.execution_timeout_sec,
        memory_limit_mb=payload.memory_limit_mb,
        created_by=admin.id,
        published_at=_utcnow() if payload.status == "published" else None,
    )
    db.add(q)
    db.flush()
    _replace_children(db, q, payload)
    db.commit()
    db.refresh(q)
    return _serialize_admin_question(db, q, include_details=True)


@router.get("/admin/curriculum")
def admin_get_curriculum_metadata(_admin: Admin = Depends(get_current_admin)):
    """Return grouped curriculum checklist, supported languages, and practice question types."""
    return {
        "languages": SUPPORTED_LANGUAGES,
        "curriculum_modules": CURRICULUM_MODULES,
        "question_types": PRACTICE_QUESTION_TYPES,
        "practice_topics": PRACTICE_TOPICS,
    }


@router.post("/admin/practice/questions/ai-generate", status_code=status.HTTP_201_CREATED)
def admin_ai_generate_practice_questions(
    payload: PracticeAIGenerateRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Automatically generate & validate curriculum-aware Practice Arena coding questions."""
    provider_chain = get_ordered_provider_chain(
        db,
        preferred_provider=(payload.provider_override.strip().lower() if payload.provider_override else None),
    )
    if not provider_chain:
        raise HTTPException(
            status_code=400,
            detail="No active AI provider configured. Please enable an AI provider and add its API key in System Settings.",
        )

    existing_titles = [row[0] for row in db.query(PracticeQuestion.title).all() if row[0]]
    inst = db.query(InstituteSettings).first()
    max_conc = int(inst.max_ai_concurrency if inst and inst.max_ai_concurrency else 4)

    def _health_cb(prov: str, ok: bool, err: Optional[str], key: str) -> None:
        record_provider_health(db, prov, ok=ok, error_message=err, api_key=key)

    try:
        with acquire_ai_generation_slot(max_concurrency=max_conc):
            result = generate_practice_questions_with_ai(
                count=payload.count,
                language=payload.language,
                topic=payload.topic.strip() or "Mixed",
                difficulty=payload.difficulty,
                question_type=payload.question_type,
                completed_topics=payload.completed_topics,
                learning_stage=payload.learning_stage,
                instructions=payload.instructions,
                allowed_topics=PRACTICE_TOPICS,
                existing_titles=existing_titles,
                provider_chain=provider_chain,
                on_provider_health=_health_cb,
            )
    except AIProviderError as exc:
        db.add(
            AIGenerationLog(
                provider=provider_chain[0]["provider"],
                model=provider_chain[0]["model"],
                used_fallback=False,
                status="failed",
                question_count=0,
                error_message=f"[Practice AI] {exc.user_message}"[:1000],
            )
        )
        db.commit()
        raise HTTPException(status_code=exc.status_code, detail=exc.user_message) from exc

    is_pub = payload.status == "published"
    created_questions: List[Dict[str, Any]] = []
    for item in result["questions"]:
        upsert_payload = PracticeQuestionUpsert(
            title=item["title"],
            language=item.get("language", "python"),
            topic=item["topic"],
            difficulty=item["difficulty"],
            description=item["description"],
            input_format=item["input_format"],
            output_format=item["output_format"],
            constraints=item["constraints"],
            example_input=item["example_input"],
            example_output=item["example_output"],
            explanation=item["explanation"],
            starter_code=item["starter_code"],
            status=payload.status,
            assign_all=payload.assign_all,
            batch_ids=payload.batch_ids,
            student_ids=payload.student_ids,
            test_cases=[
                PracticeTestCaseIn(
                    input_data=tc["input_data"],
                    expected_output=tc["expected_output"],
                    is_hidden=bool(tc["is_hidden"]),
                )
                for tc in item["test_cases"]
            ],
            hints=[PracticeHintIn(hint_text=h) for h in item["hints"]],
        )
        q = PracticeQuestion(
            title=upsert_payload.title,
            language=upsert_payload.language,
            topic=upsert_payload.topic,
            difficulty=upsert_payload.difficulty,
            description=upsert_payload.description,
            input_format=upsert_payload.input_format,
            output_format=upsert_payload.output_format,
            constraints=upsert_payload.constraints,
            example_input=upsert_payload.example_input,
            example_output=upsert_payload.example_output,
            explanation=upsert_payload.explanation,
            starter_code=upsert_payload.starter_code,
            reference_solution=item.get("reference_solution"),
            curriculum_topics=list(item.get("curriculum_topics") or payload.completed_topics or []),
            validation_summary=dict(item.get("validation_summary") or {}),
            is_approved=is_pub,
            status=upsert_payload.status,
            execution_timeout_sec=5,
            memory_limit_mb=128,
            created_by=admin.id,
            published_at=_utcnow() if is_pub else None,
        )
        db.add(q)
        db.flush()
        _replace_children(db, q, upsert_payload)
        db.flush()
        db.refresh(q)
        created_questions.append(_serialize_admin_question(db, q, include_details=True))

    db.add(
        AIGenerationLog(
            provider=result["provider_used"],
            model=result["model_used"],
            used_fallback=bool(result["used_fallback"]),
            status="success",
            question_count=len(created_questions),
            duration_ms=result["duration_ms"],
            prompt_tokens=result["prompt_tokens"],
            completion_tokens=result["completion_tokens"],
            total_tokens=result["total_tokens"],
            estimated_cost_usd=result["estimated_cost_usd"],
        )
    )
    db.commit()

    return {
        "generated_count": len(created_questions),
        "requested_count": payload.count,
        "provider_used": result["provider_used"],
        "model_used": result["model_used"],
        "used_fallback": result["used_fallback"],
        "total_tokens": result["total_tokens"],
        "estimated_cost_usd": result["estimated_cost_usd"],
        "curriculum_topics": result.get("curriculum_topics", []),
        "questions": created_questions,
    }


@router.get("/admin/practice/questions/{question_id}")
def admin_get_practice_question(
    question_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(PracticeQuestion).filter(PracticeQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Practice question not found.")
    return _serialize_admin_question(db, q, include_details=True)


@router.put("/admin/practice/questions/{question_id}")
def admin_update_practice_question(
    question_id: str,
    payload: PracticeQuestionUpsert,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(PracticeQuestion).filter(PracticeQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Practice question not found.")

    was_published = q.status == "published"
    q.title = payload.title.strip()
    q.language = (payload.language or "python").strip().lower()
    q.topic = payload.topic.strip()
    q.difficulty = payload.difficulty
    q.description = payload.description.strip()
    q.input_format = payload.input_format
    q.output_format = payload.output_format
    q.constraints = payload.constraints
    q.example_input = payload.example_input
    q.example_output = payload.example_output
    q.explanation = payload.explanation
    q.starter_code = payload.starter_code
    q.status = payload.status
    q.execution_timeout_sec = payload.execution_timeout_sec
    q.memory_limit_mb = payload.memory_limit_mb
    if payload.status == "published" and not was_published:
        q.published_at = _utcnow()
    elif payload.status == "draft":
        q.published_at = None

    _replace_children(db, q, payload)
    db.commit()
    db.refresh(q)
    return _serialize_admin_question(db, q, include_details=True)


@router.post("/admin/practice/questions/{question_id}/approve")
def admin_approve_practice_question(
    question_id: str,
    payload: PracticeApproveRequest = PracticeApproveRequest(),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(PracticeQuestion).filter(PracticeQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Practice question not found.")
    q.is_approved = True
    if payload.publish:
        q.status = "published"
        q.published_at = q.published_at or _utcnow()

    if payload.assign_all is not None or payload.batch_ids is not None or payload.student_ids is not None:
        db.query(PracticeAssignment).filter(PracticeAssignment.question_id == q.id).delete()
        if payload.assign_all:
            db.add(PracticeAssignment(question_id=q.id, assignment_scope="all"))
        for bid in dict.fromkeys(b for b in (payload.batch_ids or []) if b):
            db.add(PracticeAssignment(question_id=q.id, assignment_scope="batch", batch_id=bid))
        for sid in dict.fromkeys(s for s in (payload.student_ids or []) if s):
            db.add(PracticeAssignment(question_id=q.id, assignment_scope="student", student_id=sid))

    db.commit()
    db.refresh(q)
    return _serialize_admin_question(db, q, include_details=True)


@router.post("/admin/practice/questions/{question_id}/regenerate")
def admin_regenerate_practice_question(
    question_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(PracticeQuestion).filter(PracticeQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Practice question not found.")

    provider_chain = get_ordered_provider_chain(db)
    if not provider_chain:
        raise HTTPException(status_code=400, detail="No active AI provider configured.")

    existing_titles = [row[0] for row in db.query(PracticeQuestion.title).all() if row[0]]
    try:
        with acquire_ai_generation_slot(max_concurrency=4):
            res = generate_practice_questions_with_ai(
                count=1,
                language=q.language or "python",
                topic=q.topic or "Variables",
                difficulty=q.difficulty or "easy",
                completed_topics=list(getattr(q, "curriculum_topics", None) or []),
                instructions="Generate a genuinely fresh problem different from the previous version.",
                allowed_topics=PRACTICE_TOPICS,
                existing_titles=existing_titles,
                provider_chain=provider_chain,
            )
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.user_message) from exc

    item = res["questions"][0]
    q.title = item["title"]
    q.topic = item["topic"]
    q.difficulty = item["difficulty"]
    q.description = item["description"]
    q.input_format = item["input_format"]
    q.output_format = item["output_format"]
    q.constraints = item["constraints"]
    q.example_input = item["example_input"]
    q.example_output = item["example_output"]
    q.explanation = item["explanation"]
    q.starter_code = item["starter_code"]
    q.reference_solution = item.get("reference_solution")
    q.validation_summary = dict(item.get("validation_summary") or {})
    q.is_approved = False
    q.status = "draft"
    q.published_at = None

    db.query(PracticeTestCase).filter(PracticeTestCase.question_id == q.id).delete()
    db.query(PracticeHint).filter(PracticeHint.question_id == q.id).delete()
    for idx, tc in enumerate(item["test_cases"], start=1):
        db.add(
            PracticeTestCase(
                question_id=q.id,
                input_data=tc["input_data"],
                expected_output=tc["expected_output"],
                is_hidden=bool(tc["is_hidden"]),
                sort_order=idx,
            )
        )
    for idx, h_txt in enumerate(item["hints"], start=1):
        db.add(PracticeHint(question_id=q.id, hint_order=idx, hint_text=h_txt))

    db.commit()
    db.refresh(q)
    return _serialize_admin_question(db, q, include_details=True)


class AddToBankPayload(BaseModel):
    exam_id: Optional[str] = None
    marks: Optional[float] = None


@router.post("/admin/practice/questions/{question_id}/add-to-bank")
def admin_add_practice_question_to_bank(
    question_id: str,
    payload: Optional[AddToBankPayload] = Body(default=None),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Promote an approved Practice Question into the shared Question Bank for Examinations."""
    q = db.query(PracticeQuestion).filter(PracticeQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Practice question not found.")
    if not getattr(q, "is_approved", True):
        raise HTTPException(status_code=400, detail="Approve the question before adding it to the Question Bank.")

    target_exam = None
    target_exam_id = payload.exam_id if payload and payload.exam_id else None
    next_sort_order = 0
    if target_exam_id:
        target_exam = db.query(Exam).filter(Exam.id == target_exam_id).first()
        if not target_exam:
            raise HTTPException(status_code=404, detail="Target examination not found.")
        next_sort_order = db.query(QuestionBank).filter(QuestionBank.exam_id == target_exam_id).count()

    public_tcs = [
        {"input": tc.input_data, "expected_output": tc.expected_output, "weight": 1.0}
        for tc in (q.test_cases or [])
        if not tc.is_hidden
    ]
    hidden_tcs = [
        {"input": tc.input_data, "expected_output": tc.expected_output, "weight": 1.0}
        for tc in (q.test_cases or [])
        if tc.is_hidden
    ]
    question_text = f"{q.title}\n\n{q.description}"
    default_marks = 5.0 if q.difficulty == "easy" else (10.0 if q.difficulty == "medium" else 15.0)
    qb = QuestionBank(
        exam_id=target_exam_id,
        course_name=(
            target_exam.course_name
            if target_exam
            else ("Python Programming" if (q.language or "python") == "python" else q.language.title())
        ),
        topic=q.topic[:150],
        difficulty=q.difficulty,
        question_type="coding",
        question_text=question_text,
        question_fingerprint=compute_question_fingerprint(question_text, None),
        marks=float(payload.marks) if (payload and payload.marks is not None) else default_marks,
        options=[],
        explanation=q.explanation,
        starter_code=q.starter_code,
        reference_solution=getattr(q, "reference_solution", None),
        constraints=q.constraints,
        input_description=q.input_format,
        output_description=q.output_format,
        public_test_cases=public_tcs,
        hidden_test_cases=hidden_tcs,
        execution_timeout_sec=q.execution_timeout_sec,
        memory_limit_mb=q.memory_limit_mb,
        validation_summary=getattr(q, "validation_summary", None) or {},
        sort_order=next_sort_order,
        is_ai_generated=True,
        is_approved=True,
        created_by=admin.id,
    )
    db.add(qb)
    db.commit()
    db.refresh(qb)
    return {"message": "Added to Question Bank.", "question_bank_id": qb.id, "exam_id": target_exam_id}


@router.get("/admin/practice/feedback")
def admin_list_practice_feedback(
    question_id: Optional[str] = Query(default=None),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(PracticeFeedback).order_by(PracticeFeedback.created_at.desc())
    if question_id:
        query = query.filter(PracticeFeedback.question_id == question_id)
    rows = query.all()
    q_ids = list({r.question_id for r in rows})
    s_ids = list({r.student_id for r in rows})
    q_map = {q.id: q for q in db.query(PracticeQuestion).filter(PracticeQuestion.id.in_(q_ids)).all()} if q_ids else {}
    s_map = {s.id: s for s in db.query(Student).filter(Student.id.in_(s_ids)).all()} if s_ids else {}
    return [
        {
            "id": r.id,
            "question_id": r.question_id,
            "question_title": q_map[r.question_id].title if r.question_id in q_map else "Question",
            "student_id": r.student_id,
            "student_name": s_map[r.student_id].full_name if r.student_id in s_map else "Student",
            "student_code": s_map[r.student_id].student_code if r.student_id in s_map else "",
            "category": r.category,
            "comment": r.comment,
            "status": r.status,
            "admin_notes": r.admin_notes,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.put("/admin/practice/feedback/{feedback_id}")
def admin_update_practice_feedback(
    feedback_id: str,
    payload: PracticeFeedbackReview,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    fb = db.query(PracticeFeedback).filter(PracticeFeedback.id == feedback_id).first()
    if not fb:
        raise HTTPException(status_code=404, detail="Feedback record not found.")
    fb.status = payload.status
    if payload.admin_notes is not None:
        fb.admin_notes = payload.admin_notes.strip()
    db.commit()
    db.refresh(fb)
    return {"id": fb.id, "status": fb.status, "admin_notes": fb.admin_notes}


class PracticeBulkStatusRequest(BaseModel):
    question_ids: List[str] = Field(..., min_length=1)
    status: Literal["published", "draft"]


class PracticeBulkDeleteRequest(BaseModel):
    question_ids: List[str] = Field(..., min_length=1)


@router.post("/admin/practice/questions/bulk-status")
def admin_bulk_update_practice_status(
    payload: PracticeBulkStatusRequest,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Publish or unpublish multiple practice questions (e.g., an entire day group) at once."""
    unique_ids = list(dict.fromkeys(qid for qid in payload.question_ids if qid))
    rows = db.query(PracticeQuestion).filter(PracticeQuestion.id.in_(unique_ids)).all()
    if not rows:
        raise HTTPException(status_code=404, detail="No matching practice questions found.")

    now_utc = _utcnow()
    updated_ids: List[str] = []
    for q in rows:
        q.status = payload.status
        if payload.status == "published":
            q.is_approved = True
            q.published_at = q.published_at or now_utc
        updated_ids.append(q.id)

    db.commit()
    return {
        "updated_count": len(updated_ids),
        "status": payload.status,
        "question_ids": updated_ids,
    }


@router.post("/admin/practice/questions/{question_id}/publish")
def admin_publish_practice_question(
    question_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(PracticeQuestion).filter(PracticeQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Practice question not found.")
    q.status = "published"
    q.published_at = q.published_at or _utcnow()
    db.commit()
    db.refresh(q)
    return _serialize_admin_question(db, q, include_details=False)


@router.post("/admin/practice/questions/{question_id}/unpublish")
def admin_unpublish_practice_question(
    question_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(PracticeQuestion).filter(PracticeQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Practice question not found.")
    q.status = "draft"
    db.commit()
    db.refresh(q)
    return _serialize_admin_question(db, q, include_details=False)


@router.post("/admin/practice/questions/bulk-delete")
def admin_bulk_delete_practice_questions(
    payload: PracticeBulkDeleteRequest,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Delete multiple practice questions (e.g., an entire day group or selection) cleanly."""
    unique_ids = list(dict.fromkeys(qid for qid in payload.question_ids if qid))
    rows = db.query(PracticeQuestion).filter(PracticeQuestion.id.in_(unique_ids)).all()
    if not rows:
        raise HTTPException(status_code=404, detail="No matching practice questions found.")

    found_ids = [r.id for r in rows]
    # Explicitly clean child rows in dependency order so bulk deletes stay atomic across SQLite and PostgreSQL
    db.query(PracticeFeedback).filter(PracticeFeedback.question_id.in_(found_ids)).delete(synchronize_session=False)
    db.query(PracticeSubmission).filter(PracticeSubmission.question_id.in_(found_ids)).delete(synchronize_session=False)
    db.query(PracticeAttempt).filter(PracticeAttempt.question_id.in_(found_ids)).delete(synchronize_session=False)
    db.query(PracticeAssignment).filter(PracticeAssignment.question_id.in_(found_ids)).delete(synchronize_session=False)
    db.query(PracticeTestCase).filter(PracticeTestCase.question_id.in_(found_ids)).delete(synchronize_session=False)
    db.query(PracticeHint).filter(PracticeHint.question_id.in_(found_ids)).delete(synchronize_session=False)
    db.query(PracticeQuestion).filter(PracticeQuestion.id.in_(found_ids)).delete(synchronize_session=False)
    db.commit()
    return {
        "deleted_count": len(found_ids),
        "question_ids": found_ids,
    }


@router.delete("/admin/practice/questions/{question_id}")
def admin_delete_practice_question(
    question_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(PracticeQuestion).filter(PracticeQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Practice question not found.")
    db.delete(q)
    db.commit()
    return {"message": "Practice question deleted."}


@router.get("/admin/practice/questions/{question_id}/submissions")
def admin_practice_question_submissions(
    question_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(PracticeQuestion).filter(PracticeQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Practice question not found.")

    subs = (
        db.query(PracticeSubmission)
        .filter(PracticeSubmission.question_id == question_id)
        .order_by(PracticeSubmission.submitted_at.desc())
        .all()
    )
    attempts = {
        a.student_id: a
        for a in db.query(PracticeAttempt).filter(PracticeAttempt.question_id == question_id).all()
    }
    student_ids = list({s.student_id for s in subs} | set(attempts.keys()))
    students = {st.id: st for st in db.query(Student).filter(Student.id.in_(student_ids)).all()} if student_ids else {}

    submission_rows = []
    for s in subs:
        st = students.get(s.student_id)
        att = attempts.get(s.student_id)
        submission_rows.append({
            "submission_id": s.id,
            "student_id": s.student_id,
            "student_name": st.full_name if st else "Unknown",
            "student_code": st.student_code if st else "",
            "submission_status": s.submission_status,
            "passed_test_cases": s.passed_test_cases,
            "total_test_cases": s.total_test_cases,
            "execution_time_ms": s.execution_time_ms,
            "hints_revealed": att.hints_revealed if att else 0,
            "attempts_count": att.attempts_count if att else 1,
            "submitted_code": s.submitted_code,
            "error_message": s.error_message,
            "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
        })

    return {
        "question": _serialize_admin_question(db, q, include_details=False),
        "submissions": submission_rows,
    }


@router.get("/admin/practice/analytics")
def admin_practice_analytics(
    batch_id: Optional[str] = Query(default=None),
    question_id: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    questions = db.query(PracticeQuestion).all()
    if question_id:
        questions = [q for q in questions if q.id == question_id]

    batches = db.query(Batch).order_by(Batch.name.asc()).all()
    students = db.query(Student).all()
    student_map = {s.id: s for s in students}
    batch_links = db.query(BatchStudent).all()

    stu_to_batches: Dict[str, List[str]] = defaultdict(list)
    batch_to_students: Dict[str, set[str]] = defaultdict(set)
    for link in batch_links:
        stu_to_batches[link.student_id].append(link.batch_id)
        batch_to_students[link.batch_id].add(link.student_id)

    allowed_students: Optional[set[str]] = None
    if batch_id:
        allowed_students = set(batch_to_students.get(batch_id, set()))

    subs_q = db.query(PracticeSubmission)
    if question_id:
        subs_q = subs_q.filter(PracticeSubmission.question_id == question_id)
    if date_from:
        try:
            dt_from = datetime.fromisoformat(date_from).replace(tzinfo=timezone.utc)
            subs_q = subs_q.filter(PracticeSubmission.submitted_at >= dt_from)
        except ValueError:
            pass
    if date_to:
        try:
            dt_to = datetime.fromisoformat(date_to).replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
            subs_q = subs_q.filter(PracticeSubmission.submitted_at <= dt_to)
        except ValueError:
            pass

    subs = subs_q.all()
    if allowed_students is not None:
        subs = [s for s in subs if s.student_id in allowed_students]

    attempts_q = db.query(PracticeAttempt)
    if question_id:
        attempts_q = attempts_q.filter(PracticeAttempt.question_id == question_id)
    attempts = attempts_q.all()
    if allowed_students is not None:
        attempts = [a for a in attempts if a.student_id in allowed_students]

    published_questions = [q for q in questions if q.status == "published"]
    if batch_id:
        published_questions = [
            q
            for q in published_questions
            if any(
                a.assignment_scope == "all"
                or (a.assignment_scope == "batch" and a.batch_id == batch_id)
                or (a.assignment_scope == "student" and a.student_id in (allowed_students or set()))
                for a in (q.assignments or [])
            )
        ]

    total_assigned_slots = 0
    for q in published_questions:
        el = _eligible_student_ids_for_question(db, q)
        if allowed_students is not None:
            el = el & allowed_students
        total_assigned_slots += len(el)

    completed_attempts = sum(1 for a in attempts if a.status == "completed")
    pending_slots = max(0, total_assigned_slots - completed_attempts)

    # Student-wise activity
    stu_stats: Dict[str, Dict[str, Any]] = {}
    for a in attempts:
        row = stu_stats.setdefault(a.student_id, {"attempts": 0, "completed": 0, "submissions": 0, "accepted": 0, "hints": 0})
        row["attempts"] += int(a.attempts_count or 0)
        row["hints"] += int(a.hints_revealed or 0)
        if a.status == "completed":
            row["completed"] += 1
    for s in subs:
        row = stu_stats.setdefault(s.student_id, {"attempts": 0, "completed": 0, "submissions": 0, "accepted": 0, "hints": 0})
        row["submissions"] += 1
        if s.submission_status == "Accepted":
            row["accepted"] += 1

    batch_name_map = {b.id: b.name for b in batches}
    student_activity = []
    for sid, st_data in stu_stats.items():
        st = student_map.get(sid)
        if not st:
            continue
        student_activity.append({
            "student_id": sid,
            "full_name": st.full_name,
            "student_code": st.student_code,
            "batches": [batch_name_map.get(bid, "") for bid in stu_to_batches.get(sid, []) if bid in batch_name_map],
            "total_submissions": st_data["submissions"],
            "accepted_submissions": st_data["accepted"],
            "completed_questions": st_data["completed"],
            "hints_used": st_data["hints"],
        })
    student_activity.sort(key=lambda r: (r["completed_questions"], r["total_submissions"]), reverse=True)

    # Batch-wise performance
    batch_performance = []
    for b in batches:
        if batch_id and b.id != batch_id:
            continue
        b_students = batch_to_students.get(b.id, set())
        b_subs = [s for s in subs if s.student_id in b_students]
        b_completed = sum(1 for a in attempts if a.student_id in b_students and a.status == "completed")
        b_acc = sum(1 for s in b_subs if s.submission_status == "Accepted")
        batch_performance.append({
            "batch_id": b.id,
            "batch_name": b.name,
            "total_students": len(b_students),
            "total_submissions": len(b_subs),
            "accepted_submissions": b_acc,
            "completed_questions": b_completed,
            "acceptance_rate_pct": round((b_acc / len(b_subs)) * 100, 1) if b_subs else 0.0,
        })

    # Question-level & topic-level stats
    q_subs_map: Dict[str, List[PracticeSubmission]] = defaultdict(list)
    for s in subs:
        q_subs_map[s.question_id].append(s)

    question_perf = []
    topic_map: Dict[str, Dict[str, int]] = defaultdict(lambda: {"submissions": 0, "accepted": 0, "questions": 0})
    for q in published_questions:
        topic_map[q.topic]["questions"] += 1
        q_subs = q_subs_map.get(q.id, [])
        q_acc = sum(1 for s in q_subs if s.submission_status == "Accepted")
        q_fail = len(q_subs) - q_acc
        topic_map[q.topic]["submissions"] += len(q_subs)
        topic_map[q.topic]["accepted"] += q_acc
        question_perf.append({
            "question_id": q.id,
            "title": q.title,
            "topic": q.topic,
            "difficulty": q.difficulty,
            "total_submissions": len(q_subs),
            "accepted_count": q_acc,
            "failed_count": q_fail,
            "pass_rate_pct": round((q_acc / len(q_subs)) * 100, 1) if q_subs else 0.0,
        })

    frequently_failed = sorted(
        [qp for qp in question_perf if qp["failed_count"] > 0],
        key=lambda x: (x["failed_count"], -x["pass_rate_pct"]),
        reverse=True,
    )[:8]
    difficult_questions = sorted(
        [qp for qp in question_perf if qp["total_submissions"] > 0],
        key=lambda x: (x["pass_rate_pct"], -x["total_submissions"]),
    )[:8]

    topic_performance = [
        {
            "topic": t,
            "questions": d["questions"],
            "submissions": d["submissions"],
            "accepted": d["accepted"],
            "acceptance_rate_pct": round((d["accepted"] / d["submissions"]) * 100, 1) if d["submissions"] else 0.0,
        }
        for t, d in sorted(topic_map.items())
    ]

    return {
        "summary": {
            "total_assigned_questions": len(published_questions),
            "total_attempts": len(subs),
            "completed_questions": completed_attempts,
            "pending_questions": pending_slots,
        },
        "student_activity": student_activity,
        "batch_performance": batch_performance,
        "difficult_questions": difficult_questions,
        "frequently_failed_questions": frequently_failed,
        "topic_performance": topic_performance,
    }


# =====================================================================
# STUDENT PRACTICE ARENA & WORKSPACE
# =====================================================================


@router.get("/student/practice/questions")
def student_list_practice_questions(
    topic: Optional[str] = Query(default=None),
    difficulty: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    published = db.query(PracticeQuestion).filter(PracticeQuestion.status == "published").order_by(PracticeQuestion.created_at.desc()).all()
    attempts = {
        a.question_id: a
        for a in db.query(PracticeAttempt).filter(PracticeAttempt.student_id == student.id).all()
    }
    total_submissions = (
        db.query(PracticeSubmission).filter(PracticeSubmission.student_id == student.id).count()
    )

    assigned_items = []
    not_started = 0
    in_progress = 0
    completed = 0

    for q in published:
        has_access, assigned_at = _student_has_access(db, q, student)
        if not has_access:
            continue
        att = attempts.get(q.id)
        st_status = att.status if att else "not_started"
        if st_status == "completed":
            completed += 1
        elif st_status == "in_progress":
            in_progress += 1
        else:
            not_started += 1

        if topic and q.topic != topic:
            continue
        if difficulty and q.difficulty != difficulty:
            continue
        if search and search.strip():
            needle = search.strip().lower()
            if needle not in q.title.lower() and needle not in q.topic.lower() and needle not in (q.description or "").lower():
                continue

        assigned_items.append({
            "id": q.id,
            "title": q.title,
            "language": q.language,
            "topic": q.topic,
            "difficulty": q.difficulty,
            "short_description": (q.description or "")[:160],
            "assigned_date": assigned_at.isoformat() if assigned_at else (q.published_at.isoformat() if q.published_at else None),
            "completion_status": st_status,
            "attempts_count": att.attempts_count if att else 0,
            "best_passed_tests": att.best_passed_tests if att else 0,
            "total_tests": len(q.test_cases or []),
        })

    return {
        "summary": {
            "total_assigned": not_started + in_progress + completed,
            "not_started": not_started,
            "in_progress": in_progress,
            "completed": completed,
            "total_submissions": total_submissions,
        },
        "questions": assigned_items,
    }


def _require_student_question(db: Session, question_id: str, student: Student) -> PracticeQuestion:
    q = db.query(PracticeQuestion).filter(PracticeQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Practice question not found.")
    has_access, _ = _student_has_access(db, q, student)
    if not has_access:
        raise HTTPException(status_code=403, detail="You are not assigned to this practice question.")
    return q


@router.get("/student/practice/questions/{question_id}")
def student_get_practice_question(
    question_id: str,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    q = _require_student_question(db, question_id, student)
    attempt = (
        db.query(PracticeAttempt)
        .filter(PracticeAttempt.question_id == q.id, PracticeAttempt.student_id == student.id)
        .first()
    )
    hints_revealed = attempt.hints_revealed if attempt else 0
    all_hints = q.hints or []
    visible_hints = [
        {"hint_order": h.hint_order, "hint_text": h.hint_text}
        for h in all_hints[:hints_revealed]
    ]
    # STRICT SECURITY: Only return non-hidden test cases to frontend
    public_test_cases = [
        {
            "case_number": idx,
            "input_data": tc.input_data,
            "expected_output": tc.expected_output,
        }
        for idx, tc in enumerate([t for t in (q.test_cases or []) if not t.is_hidden], start=1)
    ]

    recent_subs = (
        db.query(PracticeSubmission)
        .filter(PracticeSubmission.question_id == q.id, PracticeSubmission.student_id == student.id)
        .order_by(PracticeSubmission.submitted_at.desc())
        .limit(10)
        .all()
    )

    return {
        "question": {
            "id": q.id,
            "title": q.title,
            "language": q.language,
            "topic": q.topic,
            "difficulty": q.difficulty,
            "description": q.description,
            "input_format": q.input_format,
            "output_format": q.output_format,
            "constraints": q.constraints,
            "example_input": q.example_input,
            "example_output": q.example_output,
            "explanation": q.explanation,
            "starter_code": q.starter_code,
            "curriculum_topics": list(getattr(q, "curriculum_topics", None) or []),
            "public_test_cases": public_test_cases,
            "total_test_cases": len(q.test_cases or []),
            "hidden_test_cases_count": sum(1 for t in (q.test_cases or []) if t.is_hidden),
            "total_hints": len(all_hints),
            "revealed_hints": visible_hints,
        },
        "attempt": {
            "status": attempt.status if attempt else "not_started",
            "saved_code": (attempt.last_code if (attempt and attempt.last_code) else q.starter_code),
            "attempts_count": attempt.attempts_count if attempt else 0,
            "hints_revealed": hints_revealed,
            "best_passed_tests": attempt.best_passed_tests if attempt else 0,
        },
        "submissions": [
            {
                "id": s.id,
                "submission_status": s.submission_status,
                "passed_test_cases": s.passed_test_cases,
                "total_test_cases": s.total_test_cases,
                "execution_time_ms": s.execution_time_ms,
                "submitted_code": s.submitted_code,
                "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
            }
            for s in recent_subs
        ],
    }


@router.post("/student/practice/questions/{question_id}/hints/reveal")
def student_reveal_next_hint(
    question_id: str,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    q = _require_student_question(db, question_id, student)
    attempt = _get_or_create_attempt(db, q, student)
    all_hints = q.hints or []
    if attempt.hints_revealed < len(all_hints):
        attempt.hints_revealed += 1
        if attempt.status == "not_started":
            attempt.status = "in_progress"
        db.commit()
    revealed = [
        {"hint_order": h.hint_order, "hint_text": h.hint_text}
        for h in all_hints[: attempt.hints_revealed]
    ]
    return {
        "hints_revealed": attempt.hints_revealed,
        "total_hints": len(all_hints),
        "revealed_hints": revealed,
    }


@router.post(
    "/student/practice/questions/{question_id}/run",
    dependencies=[Depends(enforce_rate_limit("practice_run", 120))],
)
def student_run_practice_code(
    question_id: str,
    payload: PracticeRunRequest,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    q = _require_student_question(db, question_id, student)
    attempt = _get_or_create_attempt(db, q, student)
    attempt.last_code = payload.code
    if attempt.status == "not_started":
        attempt.status = "in_progress"

    res = execute_python_code(
        payload.code,
        payload.stdin_input,
        timeout_sec=q.execution_timeout_sec,
        memory_limit_mb=q.memory_limit_mb,
    )
    attempt.last_execution_status = res.status
    db.commit()

    return {
        "status": res.status,
        "stdout": res.stdout,
        "stderr": res.stderr,
        "execution_time_ms": res.execution_time_ms,
        "completion_status": attempt.status,
    }


@router.post(
    "/student/practice/questions/{question_id}/test",
    dependencies=[Depends(enforce_rate_limit("practice_test", 120))],
)
def student_run_practice_test_cases(
    question_id: str,
    payload: PracticeSubmitRequest,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    q = _require_student_question(db, question_id, student)
    attempt = _get_or_create_attempt(db, q, student)
    attempt.last_code = payload.code
    if attempt.status == "not_started":
        attempt.status = "in_progress"

    public_cases = [tc for tc in (q.test_cases or []) if not tc.is_hidden]
    eval_cases = public_cases if public_cases else list(q.test_cases or [])
    evaluation = _evaluate_test_cases(
        payload.code,
        eval_cases,
        timeout_sec=q.execution_timeout_sec,
        memory_mb=q.memory_limit_mb,
        reveal_hidden=False,
    )
    attempt.last_execution_status = evaluation["submission_status"]
    db.commit()

    return {
        "status": evaluation["submission_status"],
        "passed_test_cases": evaluation["passed"],
        "total_test_cases": evaluation["total"],
        "execution_time_ms": evaluation["total_time_ms"],
        "error_message": evaluation["error_message"],
        "results": evaluation["results"],
        "completion_status": attempt.status,
    }


@router.post(
    "/student/practice/questions/{question_id}/submit",
    dependencies=[Depends(enforce_rate_limit("practice_submit", 60))],
)
def student_submit_practice_solution(
    question_id: str,
    payload: PracticeSubmitRequest,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    q = _require_student_question(db, question_id, student)
    attempt = _get_or_create_attempt(db, q, student)
    attempt.last_code = payload.code
    attempt.attempts_count = int(attempt.attempts_count or 0) + 1

    all_cases = list(q.test_cases or [])
    evaluation = _evaluate_test_cases(
        payload.code,
        all_cases,
        timeout_sec=q.execution_timeout_sec,
        memory_mb=q.memory_limit_mb,
        reveal_hidden=False,
    )

    sub_status = evaluation["submission_status"]
    passed_cnt = evaluation["passed"]
    total_cnt = evaluation["total"]

    attempt.best_passed_tests = max(int(attempt.best_passed_tests or 0), passed_cnt)
    attempt.total_tests = total_cnt
    attempt.last_execution_status = sub_status
    if sub_status == "Accepted":
        attempt.status = "completed"
        attempt.completed_at = attempt.completed_at or _utcnow()
    elif attempt.status == "not_started":
        attempt.status = "in_progress"

    submission = PracticeSubmission(
        question_id=q.id,
        student_id=student.id,
        attempt_id=attempt.id,
        language=(payload.language or "python").strip().lower(),
        submitted_code=payload.code,
        submission_status=sub_status,
        passed_test_cases=passed_cnt,
        total_test_cases=total_cnt,
        execution_time_ms=evaluation["total_time_ms"],
        error_message=evaluation["error_message"],
        test_results=evaluation["results"],
    )
    db.add(submission)
    db.commit()
    db.refresh(submission)

    return {
        "submission_id": submission.id,
        "submission_status": sub_status,
        "passed_test_cases": passed_cnt,
        "total_test_cases": total_cnt,
        "execution_time_ms": evaluation["total_time_ms"],
        "error_message": evaluation["error_message"],
        "results": evaluation["results"],
        "completion_status": attempt.status,
        "attempts_count": attempt.attempts_count,
        "submitted_at": submission.submitted_at.isoformat() if submission.submitted_at else None,
    }


@router.get("/student/practice/submissions")
def student_list_practice_submissions(
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    subs = (
        db.query(PracticeSubmission)
        .filter(PracticeSubmission.student_id == student.id)
        .order_by(PracticeSubmission.submitted_at.desc())
        .all()
    )
    q_ids = list({s.question_id for s in subs})
    q_map = {q.id: q for q in db.query(PracticeQuestion).filter(PracticeQuestion.id.in_(q_ids)).all()} if q_ids else {}
    att_map = {
        a.question_id: a
        for a in db.query(PracticeAttempt).filter(PracticeAttempt.student_id == student.id).all()
    }
    return [
        {
            "id": s.id,
            "question_id": s.question_id,
            "question_title": q_map[s.question_id].title if s.question_id in q_map else "Practice Question",
            "topic": q_map[s.question_id].topic if s.question_id in q_map else "",
            "submission_status": s.submission_status,
            "passed_test_cases": s.passed_test_cases,
            "total_test_cases": s.total_test_cases,
            "language": s.language,
            "execution_time_ms": s.execution_time_ms,
            "attempts_count": att_map[s.question_id].attempts_count if s.question_id in att_map else 1,
            "submitted_code": s.submitted_code,
            "error_message": s.error_message,
            "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
        }
        for s in subs
    ]


@router.post("/student/practice/questions/{question_id}/feedback", status_code=status.HTTP_201_CREATED)
def student_submit_practice_feedback(
    question_id: str,
    payload: PracticeFeedbackCreate,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    q = db.query(PracticeQuestion).filter(PracticeQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Practice question not found.")
    allowed, _ = _student_has_access(db, q, student)
    if not allowed:
        raise HTTPException(status_code=403, detail="You do not have access to this practice question.")
    fb = PracticeFeedback(
        question_id=q.id,
        student_id=student.id,
        category=payload.category,
        comment=(payload.comment or "").strip(),
        status="open",
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return {
        "id": fb.id,
        "question_id": fb.question_id,
        "category": fb.category,
        "comment": fb.comment,
        "status": fb.status,
        "created_at": fb.created_at.isoformat() if fb.created_at else None,
    }
