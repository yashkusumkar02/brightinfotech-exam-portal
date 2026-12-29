"""DRISHTI Data Analytics Admin Management API: Courses, Modules, Lessons, Topics, AI Generator, Datasets, Sets & Analytics."""

import csv
from datetime import datetime, timezone
import io
import json
from typing import Any, Dict, List, Literal, Optional
import uuid

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.analytics_curriculum import (
    ANALYTICS_LIBRARIES,
    ANALYTICS_PRACTICE_LEVELS,
    ANALYTICS_QUESTION_TYPES,
    TOPIC_STATUSES,
    validate_analytics_question_curriculum,
)
from app.ai.analytics_generator import _verify_coding_question_execution, generate_analytics_questions_with_ai
from app.ai.question_generator import AIProviderError, acquire_ai_generation_slot
from app.code_execution.analytics_sandbox import execute_analytics_python
from app.core.database import get_db
from app.models.models import (
    Admin,
    AnalyticsAssignment,
    AnalyticsAssignmentBatch,
    AnalyticsAssignmentStudent,
    AnalyticsAttempt,
    AnalyticsBatchAccess,
    AnalyticsCourse,
    AnalyticsDataset,
    AnalyticsDatasetVersion,
    AnalyticsFeedback,
    AnalyticsGeneratedQuestion,
    AnalyticsGenerationRequest,
    AnalyticsHint,
    AnalyticsLesson,
    AnalyticsModule,
    AnalyticsPracticeSet,
    AnalyticsQuestion,
    AnalyticsQuestionDataset,
    AnalyticsQuestionOption,
    AnalyticsReferenceSolution,
    AnalyticsStudentAccess,
    AnalyticsStudentMastery,
    AnalyticsSubmission,
    AnalyticsTestCase,
    AnalyticsTopic,
    AnalyticsTopicPermission,
    AnalyticsTopicProgress,
    AnalyticsValidationResult,
    Batch,
    BatchStudent,
    InstituteSettings,
    Student,
)
from app.security.auth import get_current_admin
from app.services.analytics_access_service import (
    build_admin_analytics_access_report,
    normalize_analytics_libraries,
    resolve_student_analytics_access,
)
from app.services.ai_provider_manager import get_ordered_provider_chain, record_provider_health
from app.services.analytics_seed_service import inspect_csv_metadata, seed_default_analytics_curriculum

router = APIRouter(prefix="/admin/analytics", tags=["Admin Data Analytics"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _slugify(val: str) -> str:
    clean = "".join(ch.lower() if ch.isalnum() else "-" for ch in (val or "").strip())
    while "--" in clean:
        clean = clean.replace("--", "-")
    return (clean.strip("-") or "item")[:95] + "-" + uuid.uuid4().hex[:6]


# --- Schemas ---


class CourseUpsert(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    description: str = ""
    is_published: bool = False
    is_archived: bool = False


class ModuleUpsert(BaseModel):
    course_id: str
    title: str = Field(..., min_length=2, max_length=200)
    library: str = "numpy"
    stage_number: int = Field(default=2, ge=1, le=10)
    sort_order: int = Field(default=1, ge=1)
    description: str = ""
    is_published: bool = False
    is_archived: bool = False
    published_levels: List[str] = Field(default_factory=lambda: ["learn_understand", "guided_coding"])


class LessonUpsert(BaseModel):
    module_id: str
    title: str = Field(..., min_length=2, max_length=200)
    sort_order: int = Field(default=1, ge=1)
    learning_objectives: List[str] = Field(default_factory=list)
    concept_what: str = ""
    concept_why: str = ""
    concept_when: str = ""
    analogy: str = ""
    example_code: str = ""
    example_expected_output: str = ""
    line_explanations: List[Dict[str, Any]] = Field(default_factory=list)
    predict_code: str = ""
    predict_options: List[str] = Field(default_factory=list)
    predict_answer: str = ""
    predict_explanation: str = ""
    summary_takeaways: List[str] = Field(default_factory=list)
    common_mistakes: List[str] = Field(default_factory=list)
    reference_material: str = ""
    is_published: bool = False


class TopicUpsert(BaseModel):
    module_id: str
    lesson_id: Optional[str] = None
    name: str = Field(..., min_length=2, max_length=200)
    sort_order: int = Field(default=1, ge=1)
    status: Literal["not_taught", "currently_teaching", "taught", "available_for_practice", "archived"] = "not_taught"
    allowed_functions: List[str] = Field(default_factory=list)
    allowed_concepts: List[str] = Field(default_factory=list)
    prerequisite_topic_ids: List[str] = Field(default_factory=list)


class TopicStatusUpdate(BaseModel):
    status: Literal["not_taught", "currently_teaching", "taught", "available_for_practice", "archived"]


class DatasetCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    filename: str = Field(..., min_length=3, max_length=120)
    category: str = "General"
    difficulty: Literal["easy", "medium", "hard"] = "easy"
    description: str = ""
    csv_content: str = Field(..., min_length=1)
    is_published: bool = True


class DatasetUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    difficulty: Optional[Literal["easy", "medium", "hard"]] = None
    description: Optional[str] = None
    is_published: Optional[bool] = None
    csv_content: Optional[str] = None


class AnalyticsTestCaseIn(BaseModel):
    input_data: str = ""
    expected_output: str = ""
    is_hidden: bool = False


class AnalyticsQuestionUpsert(BaseModel):
    practice_set_id: Optional[str] = None
    course_id: Optional[str] = None
    module_id: Optional[str] = None
    topic_id: Optional[str] = None
    library: str = "numpy"
    topic_name: str = ""
    subtopic: str = ""
    practice_level: Literal["learn_understand", "guided_coding", "independent_coding", "real_world"] = "guided_coding"
    question_type: str = "guided_coding"
    difficulty: Literal["easy", "medium", "hard"] = "easy"
    title: str = Field(..., min_length=2, max_length=255)
    question_text: str = Field(..., min_length=3)
    learning_objective: str = ""
    instructions: str = ""
    code_snippet: Optional[str] = None
    starter_code: str = ""
    reference_solution: Optional[str] = None
    input_format: str = ""
    output_format: str = ""
    constraints: str = ""
    example_input: str = ""
    example_output: str = ""
    explanation: str = ""
    options: List[str] = Field(default_factory=list)
    correct_answer: str = ""
    required_concepts: List[str] = Field(default_factory=list)
    required_functions: List[str] = Field(default_factory=list)
    eval_mode: Literal["exact", "whitespace", "numeric_tolerance", "dataframe", "chart"] = "whitespace"
    dataset_id: Optional[str] = None
    execution_timeout_sec: int = Field(default=8, ge=2, le=20)
    memory_limit_mb: int = Field(default=512, ge=256, le=1024)
    hints: List[str] = Field(default_factory=list)
    test_cases: List[AnalyticsTestCaseIn] = Field(default_factory=list)
    status: Literal["draft", "published", "archived"] = "draft"
    is_approved: bool = False


class AnalyticsAIGenerateIn(BaseModel):
    course_id: str
    library: str = "numpy"
    module_id: str
    topic_ids: List[str] = Field(..., min_length=1)
    practice_level: Literal["learn_understand", "guided_coding", "independent_coding", "real_world"] = "guided_coding"
    difficulty: Literal["easy", "medium", "hard", "mixed"] = "easy"
    count: int = Field(default=5, ge=1, le=20)
    question_types: List[str] = Field(default_factory=list)
    additional_instructions: str = ""
    dataset_id: Optional[str] = None
    practice_set_id: Optional[str] = None
    provider_override: Optional[str] = None


class PracticeSetUpsert(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    description: str = ""
    course_id: Optional[str] = None
    module_id: Optional[str] = None
    library: str = "numpy"
    practice_level: Literal["learn_understand", "guided_coding", "independent_coding", "real_world"] = "guided_coding"
    difficulty: Literal["easy", "medium", "hard"] = "easy"
    topic_ids: List[str] = Field(default_factory=list)
    question_ids: List[str] = Field(default_factory=list)
    status: Literal["draft", "published", "scheduled", "archived"] = "draft"
    assign_all: bool = False
    batch_ids: List[str] = Field(default_factory=list)
    student_ids: List[str] = Field(default_factory=list)
    available_from: Optional[datetime] = None
    deadline_at: Optional[datetime] = None
    ai_assistant_enabled: bool = True
    ai_reveal_solution_enabled: bool = False


class PracticeSetAssignIn(BaseModel):
    assign_all: bool = False
    batch_ids: List[str] = Field(default_factory=list)
    student_ids: List[str] = Field(default_factory=list)
    available_from: Optional[datetime] = None
    deadline_at: Optional[datetime] = None
    status: Optional[Literal["draft", "published", "scheduled", "archived"]] = None


class AnalyticsFeedbackUpdate(BaseModel):
    status: Literal["open", "reviewed", "resolved"]
    admin_notes: Optional[str] = None


# --- Helpers ---


def _eligible_student_ids_for_set(db: Session, pset: AnalyticsPracticeSet) -> set[str]:
    if pset.assign_all:
        return {r[0] for r in db.query(Student.id).filter(Student.is_active.is_(True)).all()}
    batch_ids = [r.batch_id for r in db.query(AnalyticsAssignmentBatch).filter(AnalyticsAssignmentBatch.practice_set_id == pset.id).all()]
    stu_ids = [r.student_id for r in db.query(AnalyticsAssignmentStudent).filter(AnalyticsAssignmentStudent.practice_set_id == pset.id).all()]
    eligible: set[str] = set(stu_ids)
    if batch_ids:
        eligible.update(
            r[0] for r in db.query(BatchStudent.student_id).filter(BatchStudent.batch_id.in_(batch_ids)).all()
        )
    if not eligible:
        return set()
    return {
        r[0] for r in db.query(Student.id).filter(Student.id.in_(list(eligible)), Student.is_active.is_(True)).all()
    }


def _sync_set_assignments(db: Session, pset: AnalyticsPracticeSet, *, admin_id: str, assign_all: bool, batch_ids: List[str], student_ids: List[str]) -> None:
    db.query(AnalyticsAssignment).filter(AnalyticsAssignment.practice_set_id == pset.id).delete()
    db.query(AnalyticsAssignmentBatch).filter(AnalyticsAssignmentBatch.practice_set_id == pset.id).delete()
    db.query(AnalyticsAssignmentStudent).filter(AnalyticsAssignmentStudent.practice_set_id == pset.id).delete()
    pset.assign_all = bool(assign_all)
    if assign_all:
        db.add(AnalyticsAssignment(practice_set_id=pset.id, assignment_scope="all", assigned_by=admin_id))
    for bid in dict.fromkeys(b for b in batch_ids if b):
        db.add(AnalyticsAssignment(practice_set_id=pset.id, assignment_scope="batch", batch_id=bid, assigned_by=admin_id))
        db.add(AnalyticsAssignmentBatch(practice_set_id=pset.id, batch_id=bid))
    for sid in dict.fromkeys(s for s in student_ids if s):
        db.add(AnalyticsAssignment(practice_set_id=pset.id, assignment_scope="student", student_id=sid, assigned_by=admin_id))
        db.add(AnalyticsAssignmentStudent(practice_set_id=pset.id, student_id=sid))


def _serialize_question_admin(db: Session, q: AnalyticsQuestion, include_details: bool = True) -> Dict[str, Any]:
    ds = db.query(AnalyticsDataset).filter(AnalyticsDataset.id == q.dataset_id).first() if q.dataset_id else None
    out: Dict[str, Any] = {
        "id": q.id,
        "practice_set_id": q.practice_set_id,
        "course_id": q.course_id,
        "module_id": q.module_id,
        "topic_id": q.topic_id,
        "library": q.library,
        "topic_name": q.topic_name,
        "subtopic": q.subtopic,
        "practice_level": q.practice_level,
        "question_type": q.question_type,
        "difficulty": q.difficulty,
        "title": q.title,
        "question_text": q.question_text,
        "curriculum_validation_status": q.curriculum_validation_status,
        "validation_notes": q.validation_notes,
        "eval_mode": q.eval_mode,
        "dataset_id": q.dataset_id,
        "dataset_name": ds.name if ds else None,
        "dataset_filename": ds.filename if ds else None,
        "sort_order": q.sort_order,
        "status": q.status,
        "is_approved": q.is_approved,
        "is_ai_generated": q.is_ai_generated,
        "hints_count": len(q.hints or []),
        "test_cases_count": len(q.test_cases or []),
        "created_at": q.created_at.isoformat() if q.created_at else None,
    }
    if include_details:
        out.update({
            "learning_objective": q.learning_objective,
            "instructions": q.instructions,
            "code_snippet": q.code_snippet,
            "starter_code": q.starter_code,
            "reference_solution": q.reference_solution,
            "input_format": q.input_format,
            "output_format": q.output_format,
            "constraints": q.constraints,
            "example_input": q.example_input,
            "example_output": q.example_output,
            "explanation": q.explanation,
            "options": q.options or [],
            "correct_answer": q.correct_answer,
            "required_concepts": q.required_concepts or [],
            "required_functions": q.required_functions or [],
            "prerequisite_topics": q.prerequisite_topics or [],
            "hints": [h.hint_text for h in (q.hints or [])],
            "test_cases": [
                {
                    "id": tc.id,
                    "input_data": tc.input_data,
                    "expected_output": tc.expected_output,
                    "is_hidden": tc.is_hidden,
                }
                for tc in (q.test_cases or [])
            ],
        })
    return out


def _replace_question_children(db: Session, q: AnalyticsQuestion, *, options: List[str], correct_answer: str, hints: List[str], test_cases: List[AnalyticsTestCaseIn], dataset_id: Optional[str], reference_solution: Optional[str]) -> None:
    db.query(AnalyticsQuestionOption).filter(AnalyticsQuestionOption.question_id == q.id).delete()
    db.query(AnalyticsHint).filter(AnalyticsHint.question_id == q.id).delete()
    db.query(AnalyticsTestCase).filter(AnalyticsTestCase.question_id == q.id).delete()
    db.query(AnalyticsQuestionDataset).filter(AnalyticsQuestionDataset.question_id == q.id).delete()

    for idx, opt in enumerate(options or [], start=1):
        txt = (opt or "").strip()
        if txt:
            db.add(AnalyticsQuestionOption(question_id=q.id, option_text=txt, is_correct=(txt == correct_answer), sort_order=idx))
    for idx, h in enumerate(hints or [], start=1):
        ht = (h or "").strip()
        if ht:
            db.add(AnalyticsHint(question_id=q.id, hint_order=idx, hint_text=ht))
    for idx, tc in enumerate(test_cases or [], start=1):
        db.add(AnalyticsTestCase(
            question_id=q.id,
            input_data=tc.input_data or "",
            expected_output=tc.expected_output or "",
            is_hidden=bool(tc.is_hidden),
            sort_order=idx,
        ))
    if dataset_id:
        db.add(AnalyticsQuestionDataset(question_id=q.id, dataset_id=dataset_id))
    if reference_solution and reference_solution.strip():
        existing_ref = db.query(AnalyticsReferenceSolution).filter(AnalyticsReferenceSolution.question_id == q.id).first()
        if existing_ref:
            existing_ref.solution_code = reference_solution
        else:
            db.add(AnalyticsReferenceSolution(question_id=q.id, solution_code=reference_solution))


# --- Overview & Metadata ---


@router.get("/overview")
def admin_analytics_overview(
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    courses = db.query(AnalyticsCourse).filter(AnalyticsCourse.is_archived.is_(False)).all()
    modules = db.query(AnalyticsModule).filter(AnalyticsModule.is_archived.is_(False)).all()
    topics = db.query(AnalyticsTopic).all()
    questions = db.query(AnalyticsQuestion).all()
    sets = db.query(AnalyticsPracticeSet).all()
    datasets = db.query(AnalyticsDataset).all()
    submissions = db.query(AnalyticsSubmission).all()
    open_fb = db.query(AnalyticsFeedback).filter(AnalyticsFeedback.status == "open").count()

    return {
        "metadata": {
            "libraries": ANALYTICS_LIBRARIES,
            "practice_levels": ANALYTICS_PRACTICE_LEVELS,
            "question_types": ANALYTICS_QUESTION_TYPES,
            "topic_statuses": TOPIC_STATUSES,
        },
        "counts": {
            "courses": len(courses),
            "modules_total": len(modules),
            "modules_published": sum(1 for m in modules if m.is_published),
            "topics_total": len(topics),
            "topics_taught": sum(1 for t in topics if t.status in ("taught", "available_for_practice")),
            "questions_total": len(questions),
            "questions_published": sum(1 for q in questions if q.status == "published"),
            "practice_sets_total": len(sets),
            "practice_sets_published": sum(1 for s in sets if s.status == "published"),
            "datasets_total": len(datasets),
            "submissions_total": len(submissions),
            "open_feedback": open_fb,
        },
    }


# --- Courses, Modules, Lessons & Topics ---


@router.get("/courses")
def admin_list_courses(_admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    if not db.query(AnalyticsCourse.id).first():
        seed_default_analytics_curriculum(db)
    courses = db.query(AnalyticsCourse).order_by(AnalyticsCourse.created_at.asc()).all()
    out = []
    for c in courses:
        mods = (
            db.query(AnalyticsModule)
            .filter(AnalyticsModule.course_id == c.id)
            .order_by(AnalyticsModule.sort_order.asc())
            .all()
        )
        mod_list = []
        for m in mods:
            lessons = db.query(AnalyticsLesson).filter(AnalyticsLesson.module_id == m.id).order_by(AnalyticsLesson.sort_order.asc()).all()
            topics = db.query(AnalyticsTopic).filter(AnalyticsTopic.module_id == m.id).order_by(AnalyticsTopic.sort_order.asc()).all()
            mod_list.append({
                "id": m.id,
                "course_id": m.course_id,
                "slug": m.slug,
                "title": m.title,
                "library": m.library,
                "stage_number": m.stage_number,
                "sort_order": m.sort_order,
                "description": m.description,
                "is_published": m.is_published,
                "is_archived": m.is_archived,
                "published_levels": m.published_levels or [],
                "lessons": [
                    {
                        "id": l.id,
                        "module_id": l.module_id,
                        "title": l.title,
                        "sort_order": l.sort_order,
                        "learning_objectives": l.learning_objectives or [],
                        "concept_what": l.concept_what,
                        "concept_why": l.concept_why,
                        "concept_when": l.concept_when,
                        "analogy": l.analogy,
                        "example_code": l.example_code,
                        "example_expected_output": l.example_expected_output,
                        "line_explanations": l.line_explanations or [],
                        "predict_code": l.predict_code,
                        "predict_options": l.predict_options or [],
                        "predict_answer": l.predict_answer,
                        "predict_explanation": l.predict_explanation,
                        "summary_takeaways": l.summary_takeaways or [],
                        "common_mistakes": l.common_mistakes or [],
                        "reference_material": l.reference_material,
                        "is_published": l.is_published,
                    }
                    for l in lessons
                ],
                "topics": [
                    {
                        "id": t.id,
                        "module_id": t.module_id,
                        "lesson_id": t.lesson_id,
                        "name": t.name,
                        "sort_order": t.sort_order,
                        "status": t.status,
                        "allowed_functions": t.allowed_functions or [],
                        "allowed_concepts": t.allowed_concepts or [],
                        "prerequisite_topic_ids": t.prerequisite_topic_ids or [],
                    }
                    for t in topics
                ],
            })
        out.append({
            "id": c.id,
            "slug": c.slug,
            "title": c.title,
            "description": c.description,
            "is_published": c.is_published,
            "is_archived": c.is_archived,
            "modules": mod_list,
        })
    return out


@router.post("/courses", status_code=status.HTTP_201_CREATED)
def admin_create_course(payload: CourseUpsert, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    c = AnalyticsCourse(
        slug=_slugify(payload.title),
        title=payload.title.strip(),
        description=payload.description.strip(),
        is_published=payload.is_published,
        is_archived=payload.is_archived,
        created_by=admin.id,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"id": c.id, "title": c.title, "is_published": c.is_published}


@router.put("/courses/{course_id}")
def admin_update_course(course_id: str, payload: CourseUpsert, _admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    c = db.query(AnalyticsCourse).filter(AnalyticsCourse.id == course_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Course not found.")
    c.title = payload.title.strip()
    c.description = payload.description.strip()
    c.is_published = payload.is_published
    c.is_archived = payload.is_archived
    db.commit()
    return {"id": c.id, "title": c.title, "is_published": c.is_published, "is_archived": c.is_archived}


@router.post("/modules", status_code=status.HTTP_201_CREATED)
def admin_create_module(payload: ModuleUpsert, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    m = AnalyticsModule(
        course_id=payload.course_id,
        slug=_slugify(payload.title),
        title=payload.title.strip(),
        library=payload.library.strip().lower(),
        stage_number=payload.stage_number,
        sort_order=payload.sort_order,
        description=payload.description.strip(),
        is_published=payload.is_published,
        is_archived=payload.is_archived,
        published_levels=payload.published_levels,
        created_by=admin.id,
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    return {"id": m.id, "title": m.title, "is_published": m.is_published}


@router.put("/modules/{module_id}")
def admin_update_module(module_id: str, payload: ModuleUpsert, _admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    m = db.query(AnalyticsModule).filter(AnalyticsModule.id == module_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Module not found.")
    m.title = payload.title.strip()
    m.library = payload.library.strip().lower()
    m.stage_number = payload.stage_number
    m.sort_order = payload.sort_order
    m.description = payload.description.strip()
    m.is_published = payload.is_published
    m.is_archived = payload.is_archived
    m.published_levels = payload.published_levels
    if m.is_published:
        course = db.query(AnalyticsCourse).filter(AnalyticsCourse.id == m.course_id).first()
        if course and not course.is_published:
            course.is_published = True
    db.commit()
    return {"id": m.id, "title": m.title, "is_published": m.is_published, "published_levels": m.published_levels}


class ReorderModulesIn(BaseModel):
    module_ids: List[str] = Field(..., min_length=1)


@router.post("/modules/reorder")
def admin_reorder_modules(payload: ReorderModulesIn, _admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    for idx, mid in enumerate(payload.module_ids, start=1):
        m = db.query(AnalyticsModule).filter(AnalyticsModule.id == mid).first()
        if m:
            m.sort_order = idx
    db.commit()
    return {"reordered": len(payload.module_ids)}


@router.post("/lessons", status_code=status.HTTP_201_CREATED)
def admin_create_lesson(payload: LessonUpsert, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    l = AnalyticsLesson(
        module_id=payload.module_id,
        slug=_slugify(payload.title),
        title=payload.title.strip(),
        sort_order=payload.sort_order,
        learning_objectives=payload.learning_objectives,
        concept_what=payload.concept_what,
        concept_why=payload.concept_why,
        concept_when=payload.concept_when,
        analogy=payload.analogy,
        example_code=payload.example_code,
        example_expected_output=payload.example_expected_output,
        line_explanations=payload.line_explanations,
        predict_code=payload.predict_code,
        predict_options=payload.predict_options,
        predict_answer=payload.predict_answer,
        predict_explanation=payload.predict_explanation,
        summary_takeaways=payload.summary_takeaways,
        common_mistakes=payload.common_mistakes,
        reference_material=payload.reference_material,
        is_published=payload.is_published,
        created_by=admin.id,
    )
    db.add(l)
    db.commit()
    db.refresh(l)
    return {"id": l.id, "title": l.title, "is_published": l.is_published}


@router.put("/lessons/{lesson_id}")
def admin_update_lesson(lesson_id: str, payload: LessonUpsert, _admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    l = db.query(AnalyticsLesson).filter(AnalyticsLesson.id == lesson_id).first()
    if not l:
        raise HTTPException(status_code=404, detail="Lesson not found.")
    for field in (
        "title", "sort_order", "learning_objectives", "concept_what", "concept_why",
        "concept_when", "analogy", "example_code", "example_expected_output", "line_explanations",
        "predict_code", "predict_options", "predict_answer", "predict_explanation",
        "summary_takeaways", "common_mistakes", "reference_material", "is_published",
    ):
        setattr(l, field, getattr(payload, field))
    db.commit()
    return {"id": l.id, "title": l.title, "is_published": l.is_published}


@router.post("/topics", status_code=status.HTTP_201_CREATED)
def admin_create_topic(payload: TopicUpsert, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    t = AnalyticsTopic(
        module_id=payload.module_id,
        lesson_id=payload.lesson_id,
        name=payload.name.strip(),
        sort_order=payload.sort_order,
        status=payload.status,
        allowed_functions=payload.allowed_functions,
        allowed_concepts=payload.allowed_concepts,
        prerequisite_topic_ids=payload.prerequisite_topic_ids,
        updated_by=admin.id,
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return {"id": t.id, "name": t.name, "status": t.status}


@router.put("/topics/{topic_id}")
def admin_update_topic(topic_id: str, payload: TopicUpsert, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    t = db.query(AnalyticsTopic).filter(AnalyticsTopic.id == topic_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Topic not found.")
    t.name = payload.name.strip()
    t.lesson_id = payload.lesson_id
    t.sort_order = payload.sort_order
    t.status = payload.status
    t.allowed_functions = payload.allowed_functions
    t.allowed_concepts = payload.allowed_concepts
    t.prerequisite_topic_ids = payload.prerequisite_topic_ids
    t.updated_by = admin.id
    db.commit()
    return {"id": t.id, "name": t.name, "status": t.status, "allowed_functions": t.allowed_functions}


@router.put("/topics/{topic_id}/status")
def admin_update_topic_status(topic_id: str, payload: TopicStatusUpdate, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    """Toggle individual topic lifecycle status (never auto-publishes practice sets)."""
    t = db.query(AnalyticsTopic).filter(AnalyticsTopic.id == topic_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Topic not found.")
    t.status = payload.status
    t.updated_by = admin.id
    db.commit()
    return {"id": t.id, "name": t.name, "status": t.status}


# --- Dataset Library ---


@router.get("/datasets")
def admin_list_datasets(_admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    if not db.query(AnalyticsDataset.id).first():
        seed_default_analytics_curriculum(db)
    rows = db.query(AnalyticsDataset).order_by(AnalyticsDataset.created_at.desc()).all()
    return [
        {
            "id": d.id,
            "slug": d.slug,
            "name": d.name,
            "filename": d.filename,
            "category": d.category,
            "difficulty": d.difficulty,
            "description": d.description,
            "row_count": d.row_count,
            "column_count": d.column_count,
            "columns_meta": d.columns_meta or [],
            "sample_rows": d.sample_rows or [],
            "file_size_bytes": d.file_size_bytes,
            "is_published": d.is_published,
            "created_at": d.created_at.isoformat() if d.created_at else None,
        }
        for d in rows
    ]


@router.post("/datasets", status_code=status.HTTP_201_CREATED)
def admin_create_dataset(payload: DatasetCreate, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    meta = inspect_csv_metadata(payload.csv_content)
    if meta["column_count"] == 0:
        raise HTTPException(status_code=400, detail="CSV dataset must contain at least a header row.")
    ds = AnalyticsDataset(
        slug=_slugify(payload.name),
        name=payload.name.strip(),
        filename=(payload.filename.strip().replace("/", "_").replace("\\", "_")),
        category=payload.category.strip() or "General",
        difficulty=payload.difficulty,
        description=payload.description.strip(),
        row_count=meta["row_count"],
        column_count=meta["column_count"],
        columns_meta=meta["columns_meta"],
        sample_rows=meta["sample_rows"],
        file_size_bytes=meta["file_size_bytes"],
        csv_content=payload.csv_content,
        is_published=payload.is_published,
        created_by=admin.id,
    )
    db.add(ds)
    db.flush()
    db.add(AnalyticsDatasetVersion(dataset_id=ds.id, version_number=1, csv_content=payload.csv_content, row_count=meta["row_count"], created_by=admin.id))
    db.commit()
    db.refresh(ds)
    return {"id": ds.id, "name": ds.name, "filename": ds.filename, "row_count": ds.row_count, "column_count": ds.column_count}


@router.post("/datasets/upload", status_code=status.HTTP_201_CREATED)
async def admin_upload_dataset_file(
    name: str = Form(...),
    category: str = Form("General"),
    difficulty: str = Form("easy"),
    description: str = Form(""),
    is_published: bool = Form(True),
    file: UploadFile = File(...),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    if len(raw_bytes) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Dataset CSV size must be <= 2 MB.")
    csv_text = raw_bytes.decode("utf-8-sig", errors="replace")
    fname = (file.filename or "dataset.csv").strip()
    if not fname.lower().endswith(".csv"):
        fname += ".csv"
    payload = DatasetCreate(
        name=name,
        filename=fname,
        category=category,
        difficulty=difficulty if difficulty in ("easy", "medium", "hard") else "easy",
        description=description,
        csv_content=csv_text,
        is_published=is_published,
    )
    return admin_create_dataset(payload, admin=admin, db=db)


@router.put("/datasets/{dataset_id}")
def admin_update_dataset(dataset_id: str, payload: DatasetUpdate, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    ds = db.query(AnalyticsDataset).filter(AnalyticsDataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    if payload.name is not None:
        ds.name = payload.name.strip()
    if payload.category is not None:
        ds.category = payload.category.strip()
    if payload.difficulty is not None:
        ds.difficulty = payload.difficulty
    if payload.description is not None:
        ds.description = payload.description.strip()
    if payload.is_published is not None:
        ds.is_published = payload.is_published
    if payload.csv_content is not None and payload.csv_content.strip():
        meta = inspect_csv_metadata(payload.csv_content)
        ds.csv_content = payload.csv_content
        ds.row_count = meta["row_count"]
        ds.column_count = meta["column_count"]
        ds.columns_meta = meta["columns_meta"]
        ds.sample_rows = meta["sample_rows"]
        ds.file_size_bytes = meta["file_size_bytes"]
        ver = db.query(AnalyticsDatasetVersion).filter(AnalyticsDatasetVersion.dataset_id == ds.id).count() + 1
        db.add(AnalyticsDatasetVersion(dataset_id=ds.id, version_number=ver, csv_content=payload.csv_content, row_count=meta["row_count"], created_by=admin.id))
    db.commit()
    return {"id": ds.id, "name": ds.name, "is_published": ds.is_published}


@router.delete("/datasets/{dataset_id}")
def admin_delete_dataset(dataset_id: str, _admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    ds = db.query(AnalyticsDataset).filter(AnalyticsDataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    used = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.dataset_id == dataset_id).count()
    if used > 0:
        raise HTTPException(status_code=400, detail=f"Cannot delete dataset attached to {used} question(s).")
    db.delete(ds)
    db.commit()
    return {"deleted": True}


# --- AI Question Generator & Question Bank ---


@router.post("/questions/ai-generate", status_code=status.HTTP_201_CREATED)
def admin_ai_generate_analytics_questions(
    payload: AnalyticsAIGenerateIn,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    course = db.query(AnalyticsCourse).filter(AnalyticsCourse.id == payload.course_id).first()
    module = db.query(AnalyticsModule).filter(AnalyticsModule.id == payload.module_id).first()
    if not course or not module:
        raise HTTPException(status_code=404, detail="Course or module not found.")

    topics = db.query(AnalyticsTopic).filter(AnalyticsTopic.id.in_(payload.topic_ids), AnalyticsTopic.module_id == module.id).all()
    if not topics:
        raise HTTPException(status_code=400, detail="Select at least one valid topic from the chosen module.")

    untaught = [t.name for t in topics if t.status not in ("taught", "available_for_practice")]
    if untaught:
        raise HTTPException(
            status_code=400,
            detail=f"Only topics marked 'Taught' or 'Available for Practice' can be used for question generation. Untaught: {', '.join(untaught)}",
        )

    provider_chain = get_ordered_provider_chain(
        db,
        preferred_provider=(payload.provider_override.strip().lower() if payload.provider_override else None),
    )
    if not provider_chain:
        raise HTTPException(status_code=400, detail="No active AI provider configured in System Settings.")

    ds_dict = None
    if payload.dataset_id:
        ds = db.query(AnalyticsDataset).filter(AnalyticsDataset.id == payload.dataset_id).first()
        if not ds:
            raise HTTPException(status_code=404, detail="Selected dataset not found.")
        ds_dict = {"id": ds.id, "name": ds.name, "filename": ds.filename, "row_count": ds.row_count, "columns_meta": ds.columns_meta, "csv_content": ds.csv_content}

    topic_specs = [
        {"id": t.id, "name": t.name, "allowed_functions": t.allowed_functions or [], "allowed_concepts": t.allowed_concepts or []}
        for t in topics
    ]
    topic_by_name = {t.name.lower(): t for t in topics}
    existing_titles = [r[0] for r in db.query(AnalyticsQuestion.title).all() if r[0]]
    inst = db.query(InstituteSettings).first()
    max_conc = int(inst.max_ai_concurrency if inst and inst.max_ai_concurrency else 4)

    def _health_cb(prov: str, ok: bool, err: Optional[str], key: str) -> None:
        record_provider_health(db, prov, ok=ok, error_message=err, api_key=key)

    try:
        with acquire_ai_generation_slot(max_concurrency=max_conc):
            res = generate_analytics_questions_with_ai(
                course_title=course.title,
                library=payload.library or module.library,
                module_title=module.title,
                selected_topics=topic_specs,
                practice_level=payload.practice_level,
                difficulty=payload.difficulty,
                count=payload.count,
                question_types=payload.question_types or None,
                additional_instructions=payload.additional_instructions,
                dataset=ds_dict,
                existing_titles=existing_titles,
                provider_chain=provider_chain,
                on_provider_health=_health_cb,
            )
    except AIProviderError as exc:
        db.add(AnalyticsGenerationRequest(
            course_id=course.id,
            module_id=module.id,
            library=payload.library or module.library,
            practice_level=payload.practice_level,
            difficulty=payload.difficulty,
            requested_count=payload.count,
            generated_count=0,
            rejected_count=0,
            status="failed",
            rejection_notes=[exc.user_message],
            created_by=admin.id,
        ))
        db.commit()
        raise HTTPException(status_code=exc.status_code, detail=exc.user_message) from exc

    gen_req = AnalyticsGenerationRequest(
        course_id=course.id,
        module_id=module.id,
        library=payload.library or module.library,
        practice_level=payload.practice_level,
        difficulty=payload.difficulty,
        requested_count=payload.count,
        generated_count=len(res["questions"]),
        rejected_count=len(res["rejected"]),
        provider_used=res["provider_used"],
        model_used=res["model_used"],
        total_tokens=res["total_tokens"],
        status="completed",
        rejection_notes=res["rejected"],
        created_by=admin.id,
    )
    db.add(gen_req)
    db.flush()

    saved_questions: List[Dict[str, Any]] = []
    base_sort = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.module_id == module.id).count()
    for idx, item in enumerate(res["questions"], start=1):
        matched_topic = topic_by_name.get(item["topic_name"].lower()) or topics[0]
        q = AnalyticsQuestion(
            practice_set_id=payload.practice_set_id,
            course_id=course.id,
            module_id=module.id,
            topic_id=matched_topic.id,
            library=item["library"],
            topic_name=matched_topic.name,
            subtopic=item.get("subtopic", ""),
            practice_level=item["practice_level"],
            question_type=item["question_type"],
            difficulty=item["difficulty"],
            title=item["title"],
            question_text=item["question_text"],
            learning_objective=item.get("learning_objective", ""),
            instructions=item.get("instructions", ""),
            code_snippet=item.get("code_snippet"),
            starter_code=item.get("starter_code", ""),
            reference_solution=item.get("reference_solution"),
            input_format=item.get("input_format", ""),
            output_format=item.get("output_format", ""),
            constraints=item.get("constraints", ""),
            example_input=item.get("example_input", ""),
            example_output=item.get("example_output", ""),
            explanation=item.get("explanation", ""),
            options=item.get("options", []),
            correct_answer=item.get("correct_answer", ""),
            required_concepts=item.get("required_concepts", []),
            required_functions=item.get("required_functions", []),
            prerequisite_topics=item.get("prerequisite_topics", []),
            curriculum_validation_status="valid",
            validation_notes=item.get("validation_notes", ""),
            eval_mode=item.get("eval_mode", "whitespace"),
            dataset_id=item.get("dataset_id"),
            sort_order=base_sort + idx,
            status="draft",  # Never auto-published!
            is_approved=False,
            is_ai_generated=True,
            created_by=admin.id,
        )
        db.add(q)
        db.flush()
        tc_objs = [AnalyticsTestCaseIn(**tc) for tc in item.get("test_cases", [])]
        _replace_question_children(
            db,
            q,
            options=item.get("options", []),
            correct_answer=item.get("correct_answer", ""),
            hints=item.get("hints", []),
            test_cases=tc_objs,
            dataset_id=item.get("dataset_id"),
            reference_solution=item.get("reference_solution"),
        )
        db.add(AnalyticsGeneratedQuestion(generation_request_id=gen_req.id, question_id=q.id, raw_title=q.title, accepted=True))
        db.add(AnalyticsValidationResult(question_id=q.id, is_valid=True, validation_summary={"notes": q.validation_notes}))
        db.flush()
        db.refresh(q)
        saved_questions.append(_serialize_question_admin(db, q, include_details=True))

    for rej in res["rejected"]:
        db.add(AnalyticsGeneratedQuestion(
            generation_request_id=gen_req.id,
            raw_title=str(rej.get("title") or "Rejected Item")[:250],
            accepted=False,
            rejection_reason=str(rej.get("reason") or ""),
        ))

    db.commit()
    return {
        "generation_request_id": gen_req.id,
        "generated_count": len(saved_questions),
        "rejected_count": len(res["rejected"]),
        "rejected": res["rejected"],
        "provider_used": res["provider_used"],
        "model_used": res["model_used"],
        "questions": saved_questions,
    }


@router.get("/generation-logs")
def admin_analytics_generation_logs(_admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    rows = db.query(AnalyticsGenerationRequest).order_by(AnalyticsGenerationRequest.created_at.desc()).limit(30).all()
    return [
        {
            "id": r.id,
            "library": r.library,
            "practice_level": r.practice_level,
            "difficulty": r.difficulty,
            "requested_count": r.requested_count,
            "generated_count": r.generated_count,
            "rejected_count": r.rejected_count,
            "provider_used": r.provider_used,
            "model_used": r.model_used,
            "total_tokens": r.total_tokens,
            "status": r.status,
            "rejection_notes": r.rejection_notes or [],
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.get("/questions")
def admin_list_analytics_questions(
    library: Optional[str] = Query(default=None),
    module_id: Optional[str] = Query(default=None),
    practice_set_id: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    difficulty: Optional[str] = Query(default=None),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(AnalyticsQuestion)
    if library:
        q = q.filter(AnalyticsQuestion.library == library)
    if module_id:
        q = q.filter(AnalyticsQuestion.module_id == module_id)
    if practice_set_id:
        q = q.filter(AnalyticsQuestion.practice_set_id == practice_set_id)
    if status_filter:
        q = q.filter(AnalyticsQuestion.status == status_filter)
    if difficulty:
        q = q.filter(AnalyticsQuestion.difficulty == difficulty)
    rows = q.order_by(AnalyticsQuestion.sort_order.asc(), AnalyticsQuestion.created_at.desc()).all()
    return [_serialize_question_admin(db, row, include_details=True) for row in rows]


def _resolve_coding_test_cases(db: Session, payload: AnalyticsQuestionUpsert) -> List[AnalyticsTestCaseIn]:
    tcs_resolved = [
        AnalyticsTestCaseIn(input_data=tc.input_data, expected_output=tc.expected_output, is_hidden=tc.is_hidden)
        for tc in (payload.test_cases or [])
    ]
    if payload.reference_solution and payload.reference_solution.strip() and payload.eval_mode != "chart":
        ds_row = db.query(AnalyticsDataset).filter(AnalyticsDataset.id == payload.dataset_id).first() if payload.dataset_id else None
        ds_map = {ds_row.filename: ds_row.csv_content} if ds_row else None
        if not tcs_resolved:
            tcs_resolved = [AnalyticsTestCaseIn(input_data=payload.example_input or "", expected_output=payload.example_output or "", is_hidden=False)]
        for tc in tcs_resolved:
            if not (tc.expected_output or "").strip():
                exec_r = execute_analytics_python(payload.reference_solution, stdin_input=tc.input_data or "", datasets=ds_map, capture_charts=False)
                if exec_r.status != "completed" or exec_r.exit_code != 0:
                    raise HTTPException(status_code=400, detail=f"Reference solution error: {exec_r.stderr or exec_r.status}")
                tc.expected_output = (exec_r.stdout or "").rstrip("\n")
        if not (payload.example_output or "").strip() and tcs_resolved:
            payload.example_output = tcs_resolved[0].expected_output
    return tcs_resolved


@router.post("/questions", status_code=status.HTTP_201_CREATED)
def admin_create_analytics_question(payload: AnalyticsQuestionUpsert, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    topic_specs: List[Dict[str, Any]] = []
    topic_name = payload.topic_name.strip()
    if payload.topic_id:
        t = db.query(AnalyticsTopic).filter(AnalyticsTopic.id == payload.topic_id).first()
        if t:
            topic_name = t.name
            topic_specs.append({"id": t.id, "name": t.name, "allowed_functions": t.allowed_functions or [], "allowed_concepts": t.allowed_concepts or []})
    elif topic_name:
        topic_specs.append({"name": topic_name, "allowed_functions": payload.required_functions, "allowed_concepts": payload.required_concepts})

    curr_ok, curr_err, summary = validate_analytics_question_curriculum(
        library=payload.library,
        selected_topics=topic_specs,
        question_type=payload.question_type,
        difficulty=payload.difficulty,
        question_text=payload.question_text,
        code_snippet=payload.code_snippet,
        reference_solution=payload.reference_solution,
        starter_code=payload.starter_code,
    )
    if not curr_ok:
        raise HTTPException(status_code=400, detail=curr_err or "Curriculum validation failed.")

    tcs_resolved = _resolve_coding_test_cases(db, payload)

    q = AnalyticsQuestion(
        practice_set_id=payload.practice_set_id,
        course_id=payload.course_id,
        module_id=payload.module_id,
        topic_id=payload.topic_id,
        library=payload.library,
        topic_name=topic_name or "General",
        subtopic=payload.subtopic,
        practice_level=payload.practice_level,
        question_type=payload.question_type,
        difficulty=payload.difficulty,
        title=payload.title.strip(),
        question_text=payload.question_text.strip(),
        learning_objective=payload.learning_objective,
        instructions=payload.instructions,
        code_snippet=payload.code_snippet,
        starter_code=payload.starter_code,
        reference_solution=payload.reference_solution,
        input_format=payload.input_format,
        output_format=payload.output_format,
        constraints=payload.constraints,
        example_input=payload.example_input,
        example_output=payload.example_output,
        explanation=payload.explanation,
        options=payload.options,
        correct_answer=payload.correct_answer,
        required_concepts=payload.required_concepts,
        required_functions=payload.required_functions,
        curriculum_validation_status="valid",
        validation_notes=summary.get("notes", "Verified."),
        eval_mode=payload.eval_mode,
        dataset_id=payload.dataset_id,
        execution_timeout_sec=payload.execution_timeout_sec,
        memory_limit_mb=payload.memory_limit_mb,
        status=payload.status,
        is_approved=payload.is_approved or payload.status == "published",
        published_at=_utcnow() if payload.status == "published" else None,
        created_by=admin.id,
    )
    db.add(q)
    db.flush()
    _replace_question_children(
        db, q, options=payload.options, correct_answer=payload.correct_answer,
        hints=payload.hints, test_cases=tcs_resolved, dataset_id=payload.dataset_id, reference_solution=payload.reference_solution,
    )
    db.add(AnalyticsValidationResult(question_id=q.id, is_valid=True, validation_summary=summary))
    db.commit()
    db.refresh(q)
    return _serialize_question_admin(db, q, include_details=True)


@router.put("/questions/{question_id}")
def admin_update_analytics_question(question_id: str, payload: AnalyticsQuestionUpsert, _admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    q = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Analytics question not found.")

    topic_specs: List[Dict[str, Any]] = []
    if payload.topic_id:
        t = db.query(AnalyticsTopic).filter(AnalyticsTopic.id == payload.topic_id).first()
        if t:
            topic_specs.append({"id": t.id, "name": t.name, "allowed_functions": t.allowed_functions or [], "allowed_concepts": t.allowed_concepts or []})
    elif payload.topic_name:
        topic_specs.append({"name": payload.topic_name, "allowed_functions": payload.required_functions, "allowed_concepts": payload.required_concepts})

    curr_ok, curr_err, summary = validate_analytics_question_curriculum(
        library=payload.library,
        selected_topics=topic_specs,
        question_type=payload.question_type,
        difficulty=payload.difficulty,
        question_text=payload.question_text,
        code_snippet=payload.code_snippet,
        reference_solution=payload.reference_solution,
        starter_code=payload.starter_code,
    )
    if not curr_ok:
        raise HTTPException(status_code=400, detail=curr_err or "Curriculum validation failed.")

    tcs_resolved = _resolve_coding_test_cases(db, payload)
    for field in (
        "practice_set_id", "course_id", "module_id", "topic_id", "library", "topic_name", "subtopic",
        "practice_level", "question_type", "difficulty", "title", "question_text", "learning_objective",
        "instructions", "code_snippet", "starter_code", "reference_solution", "input_format", "output_format",
        "constraints", "example_input", "example_output", "explanation", "options", "correct_answer",
        "required_concepts", "required_functions", "eval_mode", "dataset_id", "execution_timeout_sec", "memory_limit_mb", "status",
    ):
        setattr(q, field, getattr(payload, field))
    q.is_approved = payload.is_approved or payload.status == "published"
    if payload.status == "published" and not q.published_at:
        q.published_at = _utcnow()
    q.curriculum_validation_status = "valid"
    q.validation_notes = summary.get("notes", "Verified.")

    _replace_question_children(
        db, q, options=payload.options, correct_answer=payload.correct_answer,
        hints=payload.hints, test_cases=tcs_resolved, dataset_id=payload.dataset_id, reference_solution=payload.reference_solution,
    )
    db.add(AnalyticsValidationResult(question_id=q.id, is_valid=True, validation_summary=summary))
    db.commit()
    db.refresh(q)
    return _serialize_question_admin(db, q, include_details=True)


@router.post("/questions/{question_id}/verify-solution")
def admin_verify_analytics_reference_solution(question_id: str, _admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    q = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Analytics question not found.")
    ds = db.query(AnalyticsDataset).filter(AnalyticsDataset.id == q.dataset_id).first() if q.dataset_id else None
    ds_map = {ds.filename: ds.csv_content} if ds else None

    if q.question_type in ("mcq", "output_prediction", "identify_code"):
        if not q.code_snippet:
            return {"verified": True, "stdout": q.correct_answer, "charts": [], "status": "completed"}
        res = execute_analytics_python(q.code_snippet, datasets=ds_map, capture_charts=True)
        return {"verified": res.exit_code == 0, "stdout": res.stdout, "stderr": res.stderr, "charts": res.charts, "status": res.status}

    if not q.reference_solution:
        raise HTTPException(status_code=400, detail="No reference solution stored for this question.")

    cand = {
        "question_type": q.question_type,
        "reference_solution": q.reference_solution,
        "eval_mode": q.eval_mode,
        "test_cases": [
            {"input_data": tc.input_data, "expected_output": tc.expected_output}
            for tc in (q.test_cases or [])
        ],
    }
    ds_dict = {"id": ds.id, "filename": ds.filename, "csv_content": ds.csv_content} if ds else None
    ok, err = _verify_coding_question_execution(cand, dataset=ds_dict)
    res = execute_analytics_python(q.reference_solution, stdin_input=(q.test_cases[0].input_data if q.test_cases else ""), datasets=ds_map, capture_charts=True)
    ref_row = db.query(AnalyticsReferenceSolution).filter(AnalyticsReferenceSolution.question_id == q.id).first()
    if ref_row:
        ref_row.last_verified_status = "verified" if ok else "failed"
        ref_row.last_verified_output = res.stdout[:1000]
        ref_row.verified_at = _utcnow()
        db.commit()
    return {"verified": ok, "error": err, "stdout": res.stdout, "stderr": res.stderr, "charts": res.charts, "execution_time_ms": res.execution_time_ms}


@router.post("/questions/{question_id}/regenerate")
def admin_regenerate_analytics_question(question_id: str, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    q = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Analytics question not found.")
    module = db.query(AnalyticsModule).filter(AnalyticsModule.id == q.module_id).first() if q.module_id else None
    course = db.query(AnalyticsCourse).filter(AnalyticsCourse.id == q.course_id).first() if q.course_id else None
    topic = db.query(AnalyticsTopic).filter(AnalyticsTopic.id == q.topic_id).first() if q.topic_id else None
    provider_chain = get_ordered_provider_chain(db)
    if not provider_chain:
        raise HTTPException(status_code=400, detail="No active AI provider configured.")

    ds = db.query(AnalyticsDataset).filter(AnalyticsDataset.id == q.dataset_id).first() if q.dataset_id else None
    ds_dict = {"id": ds.id, "name": ds.name, "filename": ds.filename, "row_count": ds.row_count, "columns_meta": ds.columns_meta, "csv_content": ds.csv_content} if ds else None
    topic_specs = [
        {"id": topic.id, "name": topic.name, "allowed_functions": topic.allowed_functions or [], "allowed_concepts": topic.allowed_concepts or []}
    ] if topic else [{"name": q.topic_name, "allowed_functions": q.required_functions or [], "allowed_concepts": q.required_concepts or []}]

    res = generate_analytics_questions_with_ai(
        course_title=course.title if course else "Python for Data Analytics",
        library=q.library,
        module_title=module.title if module else q.topic_name,
        selected_topics=topic_specs,
        practice_level=q.practice_level,
        difficulty=q.difficulty,
        count=1,
        question_types=[q.question_type],
        dataset=ds_dict,
        existing_titles=[q.title],
        provider_chain=provider_chain,
    )
    item = res["questions"][0]
    q.title = item["title"]
    q.question_text = item["question_text"]
    q.code_snippet = item.get("code_snippet")
    q.starter_code = item.get("starter_code", "")
    q.reference_solution = item.get("reference_solution")
    q.options = item.get("options", [])
    q.correct_answer = item.get("correct_answer", "")
    q.explanation = item.get("explanation", "")
    q.example_input = item.get("example_input", "")
    q.example_output = item.get("example_output", "")
    q.status = "draft"
    q.is_approved = False
    _replace_question_children(
        db, q, options=q.options, correct_answer=q.correct_answer,
        hints=item.get("hints", []), test_cases=[AnalyticsTestCaseIn(**tc) for tc in item.get("test_cases", [])],
        dataset_id=q.dataset_id, reference_solution=q.reference_solution,
    )
    db.commit()
    db.refresh(q)
    return _serialize_question_admin(db, q, include_details=True)


@router.delete("/questions/{question_id}")
def admin_delete_analytics_question(question_id: str, _admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    q = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Analytics question not found.")
    db.delete(q)
    db.commit()
    return {"deleted": True}


class ReorderQuestionsIn(BaseModel):
    question_ids: List[str] = Field(..., min_length=1)


@router.post("/questions/reorder")
def admin_reorder_analytics_questions(payload: ReorderQuestionsIn, _admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    for idx, qid in enumerate(payload.question_ids, start=1):
        row = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.id == qid).first()
        if row:
            row.sort_order = idx
    db.commit()
    return {"reordered": len(payload.question_ids)}


# --- Practice Sets, Publishing & Assignments ---


@router.get("/practice-sets")
def admin_list_practice_sets(_admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    sets = db.query(AnalyticsPracticeSet).order_by(AnalyticsPracticeSet.created_at.desc()).all()
    out = []
    for s in sets:
        b_ids = [r.batch_id for r in db.query(AnalyticsAssignmentBatch).filter(AnalyticsAssignmentBatch.practice_set_id == s.id).all()]
        s_ids = [r.student_id for r in db.query(AnalyticsAssignmentStudent).filter(AnalyticsAssignmentStudent.practice_set_id == s.id).all()]
        b_names = [b.name for b in db.query(Batch).filter(Batch.id.in_(b_ids)).all()] if b_ids else []
        q_rows = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.practice_set_id == s.id).order_by(AnalyticsQuestion.sort_order.asc()).all()
        out.append({
            "id": s.id,
            "title": s.title,
            "description": s.description,
            "course_id": s.course_id,
            "module_id": s.module_id,
            "library": s.library,
            "practice_level": s.practice_level,
            "difficulty": s.difficulty,
            "topic_ids": s.topic_ids or [],
            "status": s.status,
            "assign_all": s.assign_all,
            "batch_ids": b_ids,
            "batch_names": b_names,
            "student_ids": s_ids,
            "eligible_students": len(_eligible_student_ids_for_set(db, s)),
            "questions_count": len(q_rows),
            "question_ids": [q.id for q in q_rows],
            "ai_assistant_enabled": s.ai_assistant_enabled,
            "ai_reveal_solution_enabled": s.ai_reveal_solution_enabled,
            "available_from": s.available_from.isoformat() if s.available_from else None,
            "deadline_at": s.deadline_at.isoformat() if s.deadline_at else None,
            "published_at": s.published_at.isoformat() if s.published_at else None,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        })
    return out


@router.post("/practice-sets", status_code=status.HTTP_201_CREATED)
def admin_create_practice_set(payload: PracticeSetUpsert, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    pset = AnalyticsPracticeSet(
        title=payload.title.strip(),
        description=payload.description.strip(),
        course_id=payload.course_id,
        module_id=payload.module_id,
        library=payload.library,
        practice_level=payload.practice_level,
        difficulty=payload.difficulty,
        topic_ids=payload.topic_ids,
        status=payload.status,
        assign_all=payload.assign_all,
        available_from=payload.available_from,
        deadline_at=payload.deadline_at,
        ai_assistant_enabled=payload.ai_assistant_enabled,
        ai_reveal_solution_enabled=payload.ai_reveal_solution_enabled,
        published_at=_utcnow() if payload.status == "published" else None,
        created_by=admin.id,
    )
    db.add(pset)
    db.flush()
    _sync_set_assignments(db, pset, admin_id=admin.id, assign_all=payload.assign_all, batch_ids=payload.batch_ids, student_ids=payload.student_ids)

    if payload.question_ids:
        for idx, qid in enumerate(payload.question_ids, start=1):
            q = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.id == qid).first()
            if q:
                q.practice_set_id = pset.id
                q.sort_order = idx
                if payload.status == "published":
                    q.status = "published"
                    q.is_approved = True
                    q.published_at = q.published_at or _utcnow()

    if payload.status == "published" and payload.module_id:
        mod = db.query(AnalyticsModule).filter(AnalyticsModule.id == payload.module_id).first()
        if mod:
            mod.is_published = True
            levels = set(mod.published_levels or [])
            levels.add(payload.practice_level)
            mod.published_levels = sorted(levels)
            course = db.query(AnalyticsCourse).filter(AnalyticsCourse.id == mod.course_id).first()
            if course:
                course.is_published = True

    db.commit()
    db.refresh(pset)
    return {"id": pset.id, "title": pset.title, "status": pset.status}


@router.put("/practice-sets/{set_id}")
def admin_update_practice_set(set_id: str, payload: PracticeSetUpsert, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    pset = db.query(AnalyticsPracticeSet).filter(AnalyticsPracticeSet.id == set_id).first()
    if not pset:
        raise HTTPException(status_code=404, detail="Practice set not found.")
    pset.title = payload.title.strip()
    pset.description = payload.description.strip()
    pset.course_id = payload.course_id
    pset.module_id = payload.module_id
    pset.library = payload.library
    pset.practice_level = payload.practice_level
    pset.difficulty = payload.difficulty
    pset.topic_ids = payload.topic_ids
    pset.status = payload.status
    pset.available_from = payload.available_from
    pset.deadline_at = payload.deadline_at
    pset.ai_assistant_enabled = payload.ai_assistant_enabled
    pset.ai_reveal_solution_enabled = payload.ai_reveal_solution_enabled
    if payload.status == "published" and not pset.published_at:
        pset.published_at = _utcnow()
    _sync_set_assignments(db, pset, admin_id=admin.id, assign_all=payload.assign_all, batch_ids=payload.batch_ids, student_ids=payload.student_ids)

    if payload.question_ids:
        for idx, qid in enumerate(payload.question_ids, start=1):
            q = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.id == qid).first()
            if q:
                q.practice_set_id = pset.id
                q.sort_order = idx
    db.commit()
    return {"id": pset.id, "status": pset.status}


@router.post("/practice-sets/{set_id}/publish")
def admin_publish_or_unpublish_set(
    set_id: str,
    publish: bool = Query(default=True),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    pset = db.query(AnalyticsPracticeSet).filter(AnalyticsPracticeSet.id == set_id).first()
    if not pset:
        raise HTTPException(status_code=404, detail="Practice set not found.")
    q_rows = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.practice_set_id == pset.id).all()
    if publish:
        for q in q_rows:
            if q.curriculum_validation_status != "valid":
                raise HTTPException(status_code=400, detail=f"Question '{q.title}' failed curriculum validation and cannot be published.")
            q.status = "published"
            q.is_approved = True
            q.published_at = q.published_at or _utcnow()
        pset.status = "published"
        pset.published_at = pset.published_at or _utcnow()
        if pset.module_id:
            mod = db.query(AnalyticsModule).filter(AnalyticsModule.id == pset.module_id).first()
            if mod:
                mod.is_published = True
                levels = set(mod.published_levels or [])
                levels.add(pset.practice_level)
                mod.published_levels = sorted(levels)
                course = db.query(AnalyticsCourse).filter(AnalyticsCourse.id == mod.course_id).first()
                if course:
                    course.is_published = True
    else:
        pset.status = "draft"
        for q in q_rows:
            q.status = "draft"
    db.commit()
    return {"id": pset.id, "status": pset.status, "questions_updated": len(q_rows)}


@router.post("/practice-sets/{set_id}/assign")
def admin_assign_practice_set(set_id: str, payload: PracticeSetAssignIn, admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    pset = db.query(AnalyticsPracticeSet).filter(AnalyticsPracticeSet.id == set_id).first()
    if not pset:
        raise HTTPException(status_code=404, detail="Practice set not found.")
    _sync_set_assignments(db, pset, admin_id=admin.id, assign_all=payload.assign_all, batch_ids=payload.batch_ids, student_ids=payload.student_ids)
    if payload.available_from is not None:
        pset.available_from = payload.available_from
    if payload.deadline_at is not None:
        pset.deadline_at = payload.deadline_at
    if payload.status is not None:
        pset.status = payload.status
        if payload.status == "published":
            pset.published_at = pset.published_at or _utcnow()
    db.commit()
    return {"id": pset.id, "eligible_students": len(_eligible_student_ids_for_set(db, pset)), "status": pset.status}


@router.delete("/practice-sets/{set_id}")
def admin_delete_practice_set(set_id: str, _admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    pset = db.query(AnalyticsPracticeSet).filter(AnalyticsPracticeSet.id == set_id).first()
    if not pset:
        raise HTTPException(status_code=404, detail="Practice set not found.")
    db.query(AnalyticsQuestion).filter(AnalyticsQuestion.practice_set_id == set_id).update({AnalyticsQuestion.practice_set_id: None})
    db.delete(pset)
    db.commit()
    return {"deleted": True}


# --- Student Progress, Batch Analytics, Feedback & Export ---


@router.get("/progress")
def admin_analytics_progress(
    batch_id: Optional[str] = Query(default=None),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    students = db.query(Student).filter(Student.is_active.is_(True)).all()
    batches = db.query(Batch).order_by(Batch.name.asc()).all()
    links = db.query(BatchStudent).all()
    batch_stu_map: Dict[str, set[str]] = {}
    stu_batches: Dict[str, List[str]] = {}
    batch_name_map = {b.id: b.name for b in batches}
    for ln in links:
        batch_stu_map.setdefault(ln.batch_id, set()).add(ln.student_id)
        stu_batches.setdefault(ln.student_id, []).append(batch_name_map.get(ln.batch_id, ""))

    filtered_students = students
    if batch_id:
        allowed_ids = batch_stu_map.get(batch_id, set())
        filtered_students = [s for s in students if s.id in allowed_ids]

    allowed_stu_set = {s.id for s in filtered_students}
    subs = [s for s in db.query(AnalyticsSubmission).all() if s.student_id in allowed_stu_set]
    attempts = [a for a in db.query(AnalyticsAttempt).all() if a.student_id in allowed_stu_set]
    masteries = [m for m in db.query(AnalyticsStudentMastery).all() if m.student_id in allowed_stu_set]
    sets = db.query(AnalyticsPracticeSet).filter(AnalyticsPracticeSet.status == "published").all()
    topics = {t.id: t for t in db.query(AnalyticsTopic).all()}
    questions = {q.id: q for q in db.query(AnalyticsQuestion).all()}

    total_correct = sum(1 for s in subs if s.is_correct)
    avg_acc = round((total_correct / len(subs)) * 100, 1) if subs else 0.0

    # Topic-wise performance
    topic_stats: Dict[str, Dict[str, Any]] = {}
    for s in subs:
        q = questions.get(s.question_id)
        tname = q.topic_name if q else "General"
        row = topic_stats.setdefault(tname, {"topic": tname, "submissions": 0, "correct": 0, "failed": 0})
        row["submissions"] += 1
        if s.is_correct:
            row["correct"] += 1
        else:
            row["failed"] += 1
    topic_perf = [
        {**r, "accuracy_pct": round((r["correct"] / r["submissions"]) * 100, 1) if r["submissions"] else 0.0}
        for r in topic_stats.values()
    ]

    # Frequently failed questions
    q_fails: Dict[str, Dict[str, Any]] = {}
    for s in subs:
        if not s.is_correct:
            q = questions.get(s.question_id)
            if not q:
                continue
            item = q_fails.setdefault(q.id, {"question_id": q.id, "title": q.title, "topic": q.topic_name, "difficulty": q.difficulty, "failed_count": 0})
            item["failed_count"] += 1
    frequently_failed = sorted(q_fails.values(), key=lambda x: x["failed_count"], reverse=True)[:10]

    # Batch comparison
    batch_perf = []
    for b in batches:
        mems = batch_stu_map.get(b.id, set())
        b_subs = [s for s in subs if s.student_id in mems]
        b_ok = sum(1 for s in b_subs if s.is_correct)
        b_needs_help = sum(1 for m in masteries if m.student_id in mems and m.mastery_status == "needs_improvement")
        batch_perf.append({
            "batch_id": b.id,
            "batch_name": b.name,
            "students_count": len(mems),
            "submissions": len(b_subs),
            "accuracy_pct": round((b_ok / len(b_subs)) * 100, 1) if b_subs else 0.0,
            "needs_help_topics": b_needs_help,
        })

    # Student directory with summary
    stu_rows = []
    for st in filtered_students:
        st_subs = [s for s in subs if s.student_id == st.id]
        st_att = [a for a in attempts if a.student_id == st.id]
        st_m = [m for m in masteries if m.student_id == st.id]
        st_ok = sum(1 for s in st_subs if s.is_correct)
        completed_q = sum(1 for a in st_att if a.status == "completed")
        needs_help = [topics[m.topic_id].name for m in st_m if m.mastery_status == "needs_improvement" and m.topic_id in topics]
        stu_rows.append({
            "student_id": st.id,
            "full_name": st.full_name,
            "student_code": st.student_code,
            "batches": stu_batches.get(st.id, []),
            "submissions": len(st_subs),
            "completed_questions": completed_q,
            "accuracy_pct": round((st_ok / len(st_subs)) * 100, 1) if st_subs else 0.0,
            "needs_assistance": bool(needs_help),
            "struggling_topics": needs_help,
        })

    return {
        "summary": {
            "total_enrolled_students": len(filtered_students),
            "active_learners": len({s.student_id for s in subs}),
            "assigned_practice_sets": len(sets),
            "total_submissions": len(subs),
            "completed_questions": sum(1 for a in attempts if a.status == "completed"),
            "average_accuracy_pct": avg_acc,
            "students_needing_assistance": sum(1 for r in stu_rows if r["needs_assistance"]),
        },
        "topic_performance": topic_perf,
        "frequently_failed_questions": frequently_failed,
        "batch_performance": batch_perf,
        "student_rows": stu_rows,
    }


@router.get("/students/{student_id}")
def admin_student_analytics_detail(student_id: str, _admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    stu = db.query(Student).filter(Student.id == student_id).first()
    if not stu:
        raise HTTPException(status_code=404, detail="Student not found.")
    topics = {t.id: t for t in db.query(AnalyticsTopic).all()}
    progress_rows = db.query(AnalyticsTopicProgress).filter(AnalyticsTopicProgress.student_id == student_id).all()
    mastery_rows = db.query(AnalyticsStudentMastery).filter(AnalyticsStudentMastery.student_id == student_id).all()
    subs = db.query(AnalyticsSubmission).filter(AnalyticsSubmission.student_id == student_id).order_by(AnalyticsSubmission.submitted_at.desc()).limit(30).all()
    q_map = {q.id: q for q in db.query(AnalyticsQuestion).all()}

    mastery_map = {m.topic_id: m for m in mastery_rows}
    topic_details = []
    for pr in progress_rows:
        t = topics.get(pr.topic_id)
        m = mastery_map.get(pr.topic_id)
        topic_details.append({
            "topic_id": pr.topic_id,
            "topic_name": t.name if t else "Topic",
            "questions_attempted": pr.questions_attempted,
            "correct_answers": pr.correct_answers,
            "incorrect_answers": pr.incorrect_answers,
            "hints_used": pr.hints_used,
            "common_errors": pr.common_errors or {},
            "mastery_status": m.mastery_status if m else "learning",
            "accuracy_pct": m.accuracy_pct if m else 0.0,
            "recommended_action": m.recommended_action if m else "",
        })

    return {
        "student": {"id": stu.id, "full_name": stu.full_name, "student_code": stu.student_code, "email": stu.email},
        "data_analytics_access": resolve_student_analytics_access(db, stu),
        "topic_details": topic_details,
        "submissions": [
            {
                "id": s.id,
                "question_id": s.question_id,
                "question_title": q_map[s.question_id].title if s.question_id in q_map else "Question",
                "submission_status": s.submission_status,
                "is_correct": s.is_correct,
                "passed_test_cases": s.passed_test_cases,
                "total_test_cases": s.total_test_cases,
                "friendly_error": s.friendly_error,
                "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
            }
            for s in subs
        ],
    }


class StudentAccessOverrideIn(BaseModel):
    override_mode: Literal["inherit", "grant", "restrict"]
    enabled_libraries: Optional[List[str]] = None
    reason: Optional[str] = Field(default=None, max_length=255)


@router.get("/access-overview")
def admin_analytics_access_overview(_admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    """Batch-wise and individual student Data Analytics visibility report."""
    return build_admin_analytics_access_report(db)


@router.put("/students/{student_id}/access")
def admin_set_student_analytics_access(
    student_id: str,
    payload: StudentAccessOverrideIn,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Set explicit per-student Data Analytics override (inherit, grant, restrict) without losing progress."""
    stu = db.query(Student).filter(Student.id == student_id).first()
    if not stu:
        raise HTTPException(status_code=404, detail="Student not found.")

    row = db.query(AnalyticsStudentAccess).filter(AnalyticsStudentAccess.student_id == student_id).first()
    if payload.override_mode == "inherit":
        if row:
            db.delete(row)
            db.commit()
        return {
            "student_id": stu.id,
            "data_analytics_access": resolve_student_analytics_access(db, stu),
        }

    if not row:
        row = AnalyticsStudentAccess(student_id=stu.id)
        db.add(row)
    row.override_mode = payload.override_mode
    row.enabled_libraries = (
        normalize_analytics_libraries(payload.enabled_libraries)
        if payload.override_mode == "grant" and payload.enabled_libraries is not None
        else (row.enabled_libraries or [])
    )
    row.reason = (payload.reason or "").strip() or None
    row.updated_by = admin.id
    db.commit()
    db.refresh(row)

    return {
        "student_id": stu.id,
        "data_analytics_access": resolve_student_analytics_access(db, stu),
    }


@router.get("/reports/export")
def admin_export_analytics_csv(
    batch_id: Optional[str] = Query(default=None),
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    data = admin_analytics_progress(batch_id=batch_id, _admin=admin, db=db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Student Code", "Student Name", "Batches", "Submissions", "Completed Questions", "Accuracy (%)", "Needs Assistance", "Struggling Topics"])
    for row in data["student_rows"]:
        writer.writerow([
            row["student_code"],
            row["full_name"],
            "; ".join(row["batches"]),
            row["submissions"],
            row["completed_questions"],
            row["accuracy_pct"],
            "Yes" if row["needs_assistance"] else "No",
            "; ".join(row["struggling_topics"]),
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=DRISHTI_Data_Analytics_Progress.csv"},
    )


@router.get("/feedback")
def admin_list_analytics_feedback(_admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    rows = db.query(AnalyticsFeedback).order_by(AnalyticsFeedback.created_at.desc()).all()
    q_map = {q.id: q for q in db.query(AnalyticsQuestion).all()}
    s_map = {s.id: s for s in db.query(Student).all()}
    return [
        {
            "id": r.id,
            "question_id": r.question_id,
            "question_title": q_map[r.question_id].title if r.question_id in q_map else "Practice Set",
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


@router.put("/feedback/{feedback_id}")
def admin_update_analytics_feedback(feedback_id: str, payload: AnalyticsFeedbackUpdate, _admin: Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    fb = db.query(AnalyticsFeedback).filter(AnalyticsFeedback.id == feedback_id).first()
    if not fb:
        raise HTTPException(status_code=404, detail="Feedback not found.")
    fb.status = payload.status
    if payload.admin_notes is not None:
        fb.admin_notes = payload.admin_notes.strip()
    db.commit()
    return {"id": fb.id, "status": fb.status, "admin_notes": fb.admin_notes}
