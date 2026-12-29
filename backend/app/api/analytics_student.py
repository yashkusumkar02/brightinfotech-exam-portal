"""DRISHTI Data Analytics Student Learning, Visual Execution, Guided Workspace & Adaptive Mastery API."""

from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.analytics_generator import ask_analytics_ai_tutor
from app.code_execution.analytics_sandbox import (
    compare_analytics_output,
    execute_analytics_python,
    trace_analytics_python,
)
from app.core.database import get_db
from app.models.models import (
    AnalyticsAssignmentBatch,
    AnalyticsAssignmentStudent,
    AnalyticsAttempt,
    AnalyticsCourse,
    AnalyticsDataset,
    AnalyticsFeedback,
    AnalyticsLesson,
    AnalyticsModule,
    AnalyticsPracticeSet,
    AnalyticsQuestion,
    AnalyticsStudentMastery,
    AnalyticsSubmission,
    AnalyticsTopic,
    AnalyticsTopicProgress,
    BatchStudent,
    Student,
)
from app.security.auth import get_current_student
from app.security.rate_limit import enforce_rate_limit
from app.services.ai_provider_manager import get_ordered_provider_chain
from app.services.analytics_access_service import require_student_analytics_access, resolve_student_analytics_access
from app.services.analytics_seed_service import seed_default_analytics_curriculum

router = APIRouter(prefix="/student/analytics", tags=["Student Data Analytics"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _student_batch_ids(db: Session, student_id: str) -> set[str]:
    return {r[0] for r in db.query(BatchStudent.batch_id).filter(BatchStudent.student_id == student_id).all()}


def _is_set_assigned_and_open(db: Session, pset: AnalyticsPracticeSet, student_id: str, batch_ids: set[str]) -> bool:
    if pset.status != "published":
        return False
    now_utc = _utcnow()
    if pset.available_from:
        af = pset.available_from if pset.available_from.tzinfo else pset.available_from.replace(tzinfo=timezone.utc)
        if now_utc < af:
            return False
    if pset.deadline_at:
        dl = pset.deadline_at if pset.deadline_at.tzinfo else pset.deadline_at.replace(tzinfo=timezone.utc)
        if now_utc > dl:
            return False
    if pset.assign_all:
        return True
    if db.query(AnalyticsAssignmentStudent).filter(
        AnalyticsAssignmentStudent.practice_set_id == pset.id,
        AnalyticsAssignmentStudent.student_id == student_id,
    ).first():
        return True
    if batch_ids and db.query(AnalyticsAssignmentBatch).filter(
        AnalyticsAssignmentBatch.practice_set_id == pset.id,
        AnalyticsAssignmentBatch.batch_id.in_(list(batch_ids)),
    ).first():
        return True
    return False


def _accessible_practice_sets(
    db: Session,
    student_id: str,
    allowed_libraries: Optional[set[str]] = None,
) -> List[AnalyticsPracticeSet]:
    batch_ids = _student_batch_ids(db, student_id)
    published_sets = (
        db.query(AnalyticsPracticeSet)
        .filter(AnalyticsPracticeSet.status == "published")
        .order_by(AnalyticsPracticeSet.created_at.desc())
        .all()
    )
    out = []
    for ps in published_sets:
        if allowed_libraries is not None and (ps.library or "").strip().lower() not in allowed_libraries:
            continue
        if _is_set_assigned_and_open(db, ps, student_id, batch_ids):
            out.append(ps)
    return out


def _accessible_module_ids(
    db: Session,
    student_id: str,
    assigned_sets: List[AnalyticsPracticeSet],
    allowed_libraries: Optional[set[str]] = None,
) -> set[str]:
    mod_ids = {ps.module_id for ps in assigned_sets if ps.module_id}
    published_mods = db.query(AnalyticsModule).filter(AnalyticsModule.is_published.is_(True), AnalyticsModule.is_archived.is_(False)).all()
    for m in published_mods:
        if allowed_libraries is not None and (m.library or "").strip().lower() not in allowed_libraries:
            continue
        total_sets_for_mod = db.query(AnalyticsPracticeSet).filter(AnalyticsPracticeSet.module_id == m.id, AnalyticsPracticeSet.status == "published").count()
        if total_sets_for_mod == 0 or m.id in mod_ids:
            mod_ids.add(m.id)
    return mod_ids


def _student_can_access_question(db: Session, q: AnalyticsQuestion, student_id: str) -> tuple[bool, Optional[AnalyticsPracticeSet]]:
    if q.status != "published" or not q.is_approved:
        return False, None
    if not q.practice_set_id:
        return False, None
    pset = db.query(AnalyticsPracticeSet).filter(AnalyticsPracticeSet.id == q.practice_set_id).first()
    if not pset:
        return False, None
    eff_mod_id = pset.module_id or q.module_id
    eff_lib = (q.library or pset.library or "").strip().lower()
    if eff_mod_id:
        mod = db.query(AnalyticsModule).filter(AnalyticsModule.id == eff_mod_id).first()
        if not mod or not mod.is_published or mod.is_archived:
            return False, None
        eff_lib = (mod.library or eff_lib or "").strip().lower()

    stu = db.query(Student).filter(Student.id == student_id).first()
    access = resolve_student_analytics_access(db, stu)
    if not access["has_access"]:
        return False, None
    if eff_lib and eff_lib not in set(access.get("enabled_libraries") or []):
        return False, None

    batch_ids = _student_batch_ids(db, student_id)
    if not _is_set_assigned_and_open(db, pset, student_id, batch_ids):
        return False, None
    return True, pset


def _update_topic_progress_and_mastery(
    db: Session,
    *,
    topic_id: Optional[str],
    student_id: str,
    is_correct: bool,
    is_coding: bool,
    hints_delta: int = 0,
    error_type: Optional[str] = None,
) -> Optional[AnalyticsStudentMastery]:
    if not topic_id:
        return None
    prog = (
        db.query(AnalyticsTopicProgress)
        .filter(AnalyticsTopicProgress.topic_id == topic_id, AnalyticsTopicProgress.student_id == student_id)
        .first()
    )
    if not prog:
        prog = AnalyticsTopicProgress(topic_id=topic_id, student_id=student_id, common_errors={})
        db.add(prog)
        db.flush()

    prog.questions_attempted += 1
    if is_correct:
        prog.correct_answers += 1
    else:
        prog.incorrect_answers += 1
    if is_coding:
        prog.coding_attempts += 1
        if is_correct:
            prog.successful_submissions += 1
        else:
            prog.failed_submissions += 1
    if hints_delta > 0:
        prog.hints_used += hints_delta
    if error_type and not is_correct:
        errs = dict(prog.common_errors or {})
        errs[error_type] = int(errs.get(error_type, 0)) + 1
        prog.common_errors = errs

    mastery = (
        db.query(AnalyticsStudentMastery)
        .filter(AnalyticsStudentMastery.topic_id == topic_id, AnalyticsStudentMastery.student_id == student_id)
        .first()
    )
    if not mastery:
        mastery = AnalyticsStudentMastery(topic_id=topic_id, student_id=student_id)
        db.add(mastery)
        db.flush()

    total_att = max(1, prog.questions_attempted)
    acc = round((prog.correct_answers / total_att) * 100.0, 1)
    mastery.accuracy_pct = acc
    mastery.streak_count = (mastery.streak_count + 1) if is_correct else 0

    # Transparent multi-attempt mastery calculation (Rule: one correct answer never grants Proficient)
    if prog.correct_answers >= 2 and acc >= 75.0:
        mastery.mastery_status = "proficient"
        mastery.recommended_action = "Ready for a slightly more challenging exercise within your taught curriculum."
    elif prog.incorrect_answers >= 2 and acc < 50.0:
        mastery.mastery_status = "needs_improvement"
        mastery.recommended_action = "Review the visual example and retry simpler practice exercises in this topic."
    elif prog.questions_attempted >= 2 and prog.correct_answers >= 1:
        mastery.mastery_status = "practicing"
        mastery.recommended_action = "Keep practicing to reach Proficient (75%+ accuracy across multiple exercises)."
    else:
        mastery.mastery_status = "learning"
        mastery.recommended_action = "Complete more guided examples and exercises in this topic."

    return mastery


# --- Request Schemas ---


class VisualizeExecuteIn(BaseModel):
    code: str = Field(..., min_length=1, max_length=30000)
    dataset_id: Optional[str] = None


class PredictCheckIn(BaseModel):
    selected_answer: str = Field(..., min_length=1)


class AnalyticsRunIn(BaseModel):
    code: str = Field(..., min_length=1, max_length=50000)
    stdin_input: str = ""


class AnalyticsSubmitIn(BaseModel):
    code: str = ""
    selected_answer: str = ""


class AnalyticsTutorIn(BaseModel):
    message: str = Field(..., min_length=1, max_length=1500)
    code: str = ""
    last_stdout: str = ""
    last_stderr: str = ""


class AnalyticsFeedbackIn(BaseModel):
    question_id: Optional[str] = None
    practice_set_id: Optional[str] = None
    category: Literal[
        "question_easy",
        "question_difficult",
        "unclear_instructions",
        "need_more_examples",
        "error_in_question",
        "other",
    ]
    comment: str = Field(default="", max_length=2000)


# --- Endpoints ---


@router.get("/dashboard")
def student_analytics_dashboard(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    access = require_student_analytics_access(db, student)
    allowed_libs = set(access.get("enabled_libraries") or [])

    if not db.query(AnalyticsCourse.id).first():
        seed_default_analytics_curriculum(db)
    assigned_sets = _accessible_practice_sets(db, student.id, allowed_libs)
    set_ids = [s.id for s in assigned_sets]
    open_mod_ids = _accessible_module_ids(db, student.id, assigned_sets, allowed_libs)

    # All published/assigned questions ONLY
    all_questions = (
        db.query(AnalyticsQuestion)
        .filter(
            AnalyticsQuestion.practice_set_id.in_(set_ids) if set_ids else False,
            AnalyticsQuestion.status == "published",
            AnalyticsQuestion.is_approved.is_(True),
        )
        .order_by(AnalyticsQuestion.sort_order.asc())
        .all()
        if set_ids
        else []
    )
    attempts = {
        a.question_id: a
        for a in db.query(AnalyticsAttempt).filter(AnalyticsAttempt.student_id == student.id).all()
    }
    submissions = db.query(AnalyticsSubmission).filter(AnalyticsSubmission.student_id == student.id).all()
    masteries = db.query(AnalyticsStudentMastery).filter(AnalyticsStudentMastery.student_id == student.id).all()
    mastery_by_topic = {m.topic_id: m for m in masteries}

    courses = db.query(AnalyticsCourse).filter(AnalyticsCourse.is_archived.is_(False)).all()
    all_topics = db.query(AnalyticsTopic).all()
    topic_by_id = {t.id: t for t in all_topics}

    # Build module cards (only published+assigned modules open; others shown strictly as locked milestone headers without questions/lessons)
    module_cards = []
    for c in courses:
        mods = db.query(AnalyticsModule).filter(AnalyticsModule.course_id == c.id, AnalyticsModule.is_archived.is_(False)).order_by(AnalyticsModule.sort_order.asc()).all()
        for m in mods:
            if (m.library or "").strip().lower() not in allowed_libs:
                continue
            is_open = m.is_published and (m.id in open_mod_ids)
            mod_qs = [q for q in all_questions if q.module_id == m.id] if is_open else []
            done_cnt = sum(1 for q in mod_qs if attempts.get(q.id) and attempts[q.id].status == "completed")
            in_prog_cnt = sum(1 for q in mod_qs if attempts.get(q.id) and attempts[q.id].status == "in_progress")
            mod_topics = [t for t in all_topics if t.module_id == m.id]
            needs_imp = any(
                mastery_by_topic.get(t.id) and mastery_by_topic[t.id].mastery_status == "needs_improvement"
                for t in mod_topics
            )
            if not is_open:
                mod_status = "locked"
            elif needs_imp:
                mod_status = "needs_improvement"
            elif mod_qs and done_cnt == len(mod_qs):
                mod_status = "completed"
            elif done_cnt > 0 or in_prog_cnt > 0:
                mod_status = "in_progress"
            else:
                mod_status = "available"

            module_cards.append({
                "id": m.id,
                "course_id": c.id,
                "course_title": c.title,
                "title": m.title,
                "library": m.library,
                "stage_number": m.stage_number,
                "description": m.description if is_open else "Locked until published and assigned by your instructor.",
                "status": mod_status,
                "is_accessible": is_open,
                "published_levels": (m.published_levels or []) if is_open else [],
                "total_questions": len(mod_qs),
                "completed_questions": done_cnt,
                "progress_pct": round((done_cnt / len(mod_qs)) * 100) if mod_qs else 0,
            })

    set_cards = []
    for ps in assigned_sets:
        ps_qs = [q for q in all_questions if q.practice_set_id == ps.id]
        done_cnt = sum(1 for q in ps_qs if attempts.get(q.id) and attempts[q.id].status == "completed")
        set_cards.append({
            "id": ps.id,
            "title": ps.title,
            "description": ps.description,
            "module_id": ps.module_id,
            "library": ps.library,
            "practice_level": ps.practice_level,
            "difficulty": ps.difficulty,
            "total_questions": len(ps_qs),
            "completed_questions": done_cnt,
            "progress_pct": round((done_cnt / len(ps_qs)) * 100) if ps_qs else 0,
            "deadline_at": ps.deadline_at.isoformat() if ps.deadline_at else None,
            "ai_assistant_enabled": ps.ai_assistant_enabled,
            "questions": [
                {
                    "id": q.id,
                    "title": q.title,
                    "question_type": q.question_type,
                    "difficulty": q.difficulty,
                    "topic_name": q.topic_name,
                    "practice_level": q.practice_level,
                    "completion_status": attempts[q.id].status if q.id in attempts else "not_started",
                }
                for q in ps_qs
            ],
        })

    completed_q_total = sum(1 for q in all_questions if attempts.get(q.id) and attempts[q.id].status == "completed")
    correct_total = sum(1 for s in submissions if s.is_correct)
    incorrect_total = sum(1 for s in submissions if not s.is_correct)
    max_streak = max((m.streak_count for m in masteries), default=0)

    # Adaptive Recommendations strictly within taught & assigned modules ONLY
    recommendations: List[Dict[str, Any]] = []
    for m in masteries:
        t = topic_by_id.get(m.topic_id)
        if not t or t.module_id not in open_mod_ids:
            continue
        if m.mastery_status == "needs_improvement":
            easier_q = next(
                (
                    q for q in all_questions
                    if q.topic_id == t.id and q.difficulty == "easy"
                    and (q.id not in attempts or attempts[q.id].status != "completed")
                ),
                next((q for q in all_questions if q.topic_id == t.id), None),
            )
            recommendations.append({
                "type": "remediation",
                "topic_id": t.id,
                "topic_name": t.name,
                "module_id": t.module_id,
                "message": f"Strengthen '{t.name}': open the visual demonstration and practice a guided easy exercise.",
                "recommended_question_id": easier_q.id if easier_q else None,
                "recommended_question_title": easier_q.title if easier_q else None,
                "show_visual_guide": True,
            })
        elif m.mastery_status == "proficient":
            next_q = next(
                (
                    q for q in all_questions
                    if q.topic_id == t.id and q.difficulty in ("medium", "hard")
                    and (q.id not in attempts or attempts[q.id].status != "completed")
                ),
                None,
            )
            if next_q:
                recommendations.append({
                    "type": "challenge",
                    "topic_id": t.id,
                    "topic_name": t.name,
                    "module_id": t.module_id,
                    "message": f"Strong mastery in '{t.name}'! Try a higher-challenge problem using the same taught concepts.",
                    "recommended_question_id": next_q.id,
                    "recommended_question_title": next_q.title,
                    "show_visual_guide": False,
                })

    if not recommendations and all_questions:
        first_pending = next((q for q in all_questions if q.id not in attempts or attempts[q.id].status != "completed"), all_questions[0])
        recommendations.append({
            "type": "next_step",
            "topic_id": first_pending.topic_id,
            "topic_name": first_pending.topic_name,
            "module_id": first_pending.module_id,
            "message": f"Continue your assigned practice: {first_pending.title}",
            "recommended_question_id": first_pending.id,
            "recommended_question_title": first_pending.title,
            "show_visual_guide": True,
        })

    return {
        "access": access,
        "summary": {
            "total_assigned_questions": len(all_questions),
            "completed_questions": completed_q_total,
            "pending_questions": max(0, len(all_questions) - completed_q_total),
            "correct_answers": correct_total,
            "incorrect_answers": incorrect_total,
            "practice_streak": max_streak,
        },
        "modules": module_cards,
        "practice_sets": set_cards,
        "topic_mastery": [
            {
                "topic_id": m.topic_id,
                "topic_name": topic_by_id[m.topic_id].name if m.topic_id in topic_by_id else "Topic",
                "mastery_status": m.mastery_status,
                "accuracy_pct": m.accuracy_pct,
                "streak_count": m.streak_count,
                "recommended_action": m.recommended_action,
            }
            for m in masteries
            if m.topic_id in topic_by_id
        ],
        "recommendations": recommendations,
    }


@router.get("/modules/{module_id}")
def student_get_analytics_module(module_id: str, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    access = require_student_analytics_access(db, student)
    mod = db.query(AnalyticsModule).filter(AnalyticsModule.id == module_id).first()
    if not mod or not mod.is_published or mod.is_archived:
        raise HTTPException(status_code=403, detail="This module is currently locked by your instructor.")
    require_student_analytics_access(db, student, library=mod.library)
    allowed_libs = set(access.get("enabled_libraries") or [])

    all_open_sets = _accessible_practice_sets(db, student.id, allowed_libs)
    assigned_sets = [ps for ps in all_open_sets if ps.module_id == module_id]
    open_mod_ids = _accessible_module_ids(db, student.id, all_open_sets, allowed_libs)
    if module_id not in open_mod_ids:
        raise HTTPException(status_code=403, detail="You do not have an assigned published practice set for this module.")

    lessons = (
        db.query(AnalyticsLesson)
        .filter(AnalyticsLesson.module_id == mod.id)
        .order_by(AnalyticsLesson.sort_order.asc())
        .all()
    )
    topics = (
        db.query(AnalyticsTopic)
        .filter(AnalyticsTopic.module_id == mod.id, AnalyticsTopic.status.in_(["taught", "available_for_practice"]))
        .order_by(AnalyticsTopic.sort_order.asc())
        .all()
    )
    set_ids = [ps.id for ps in assigned_sets]
    questions = (
        db.query(AnalyticsQuestion)
        .filter(
            AnalyticsQuestion.module_id == mod.id,
            AnalyticsQuestion.practice_set_id.in_(set_ids) if set_ids else False,
            AnalyticsQuestion.status == "published",
            AnalyticsQuestion.is_approved.is_(True),
        )
        .order_by(AnalyticsQuestion.sort_order.asc())
        .all()
        if set_ids
        else []
    )
    attempts = {a.question_id: a for a in db.query(AnalyticsAttempt).filter(AnalyticsAttempt.student_id == student.id).all()}

    return {
        "module": {
            "id": mod.id,
            "title": mod.title,
            "library": mod.library,
            "stage_number": mod.stage_number,
            "description": mod.description,
            "published_levels": mod.published_levels or [],
        },
        "lessons": [
            {
                "id": l.id,
                "title": l.title,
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
                "summary_takeaways": l.summary_takeaways or [],
                "common_mistakes": l.common_mistakes or [],
            }
            for l in lessons
        ],
        "taught_topics": [{"id": t.id, "name": t.name, "allowed_functions": t.allowed_functions or []} for t in topics],
        "questions": [
            {
                "id": q.id,
                "title": q.title,
                "practice_set_id": q.practice_set_id,
                "practice_level": q.practice_level,
                "question_type": q.question_type,
                "difficulty": q.difficulty,
                "topic_name": q.topic_name,
                "completion_status": attempts[q.id].status if q.id in attempts else "not_started",
            }
            for q in questions
        ],
    }


@router.post("/lessons/{lesson_id}/predict-check")
def student_check_lesson_predict(lesson_id: str, payload: PredictCheckIn, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    l = db.query(AnalyticsLesson).filter(AnalyticsLesson.id == lesson_id).first()
    if not l:
        raise HTTPException(status_code=404, detail="Lesson not found.")
    mod = db.query(AnalyticsModule).filter(AnalyticsModule.id == l.module_id).first()
    if not mod or not mod.is_published:
        raise HTTPException(status_code=403, detail="Module is locked.")
    require_student_analytics_access(db, student, library=mod.library)
    correct = payload.selected_answer.strip() == (l.predict_answer or "").strip()
    return {
        "is_correct": correct,
        "correct_answer": l.predict_answer,
        "explanation": l.predict_explanation,
    }


@router.post("/visualize", dependencies=[Depends(enforce_rate_limit("analytics_viz", 40))])
def student_visualize_analytics_code(payload: VisualizeExecuteIn, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    """Execute real Python/NumPy/Pandas snippet and return real 1D/2D ndarray, DataFrame & chart visual structures."""
    require_student_analytics_access(db, student)
    ds_map = None
    if payload.dataset_id:
        ds = db.query(AnalyticsDataset).filter(AnalyticsDataset.id == payload.dataset_id, AnalyticsDataset.is_published.is_(True)).first()
        if ds:
            ds_map = {ds.filename: ds.csv_content}

    res = trace_analytics_python(
        payload.code,
        datasets=ds_map,
        timeout_sec=12,
        memory_limit_mb=512,
    )
    return {
        "status": res.status,
        "stdout": res.stdout,
        "stderr": res.stderr,
        "friendly_error": res.friendly_error,
        "execution_time_ms": res.execution_time_ms,
        "visual_objects": res.visual_objects,
        "charts": res.charts,
        "steps": res.steps,
    }


@router.get("/questions/{question_id}")
def student_get_analytics_question(question_id: str, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    q = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Exercise not found.")
    ok, pset = _student_can_access_question(db, q, student.id)
    if not ok or not pset:
        raise HTTPException(status_code=403, detail="This exercise is locked or not assigned to your batch.")

    attempt = (
        db.query(AnalyticsAttempt)
        .filter(AnalyticsAttempt.question_id == q.id, AnalyticsAttempt.student_id == student.id)
        .first()
    )
    if not attempt:
        attempt = AnalyticsAttempt(
            question_id=q.id,
            practice_set_id=pset.id,
            student_id=student.id,
            status="not_started",
            last_code=q.starter_code or "",
            total_tests=len(q.test_cases or []),
        )
        db.add(attempt)
        db.commit()
        db.refresh(attempt)

    ds_info = None
    if q.dataset_id:
        ds = db.query(AnalyticsDataset).filter(AnalyticsDataset.id == q.dataset_id).first()
        if ds:
            ds_info = {
                "id": ds.id,
                "name": ds.name,
                "filename": ds.filename,
                "row_count": ds.row_count,
                "column_count": ds.column_count,
                "columns_meta": ds.columns_meta or [],
                "sample_rows": (ds.sample_rows or [])[:6],
            }

    all_hints = list(q.hints or [])
    revealed_cnt = min(len(all_hints), attempt.hints_revealed or 0)
    public_tcs = [
        {"case_number": idx + 1, "input_data": tc.input_data, "expected_output": tc.expected_output}
        for idx, tc in enumerate(q.test_cases or [])
        if not tc.is_hidden
    ]
    subs = (
        db.query(AnalyticsSubmission)
        .filter(AnalyticsSubmission.question_id == q.id, AnalyticsSubmission.student_id == student.id)
        .order_by(AnalyticsSubmission.submitted_at.desc())
        .limit(10)
        .all()
    )

    return {
        "question": {
            "id": q.id,
            "practice_set_id": pset.id,
            "module_id": q.module_id,
            "topic_id": q.topic_id,
            "library": q.library,
            "topic_name": q.topic_name,
            "practice_level": q.practice_level,
            "question_type": q.question_type,
            "difficulty": q.difficulty,
            "title": q.title,
            "question_text": q.question_text,
            "learning_objective": q.learning_objective,
            "instructions": q.instructions,
            "code_snippet": q.code_snippet,
            "starter_code": q.starter_code,
            "input_format": q.input_format,
            "output_format": q.output_format,
            "constraints": q.constraints,
            "example_input": q.example_input,
            "example_output": q.example_output,
            "options": q.options or [],
            "allowed_functions": q.required_functions or [],
            "public_test_cases": public_tcs,
            "hidden_test_cases_count": sum(1 for tc in (q.test_cases or []) if tc.is_hidden),
            "total_hints": len(all_hints),
            "revealed_hints": [{"hint_order": h.hint_order, "hint_text": h.hint_text} for h in all_hints[:revealed_cnt]],
            "dataset": ds_info,
            "ai_assistant_enabled": bool(pset.ai_assistant_enabled),
        },
        "attempt": {
            "status": attempt.status,
            "saved_code": attempt.last_code or q.starter_code or "",
            "selected_answer": attempt.selected_answer or "",
            "attempts_count": attempt.attempts_count,
            "hints_revealed": attempt.hints_revealed,
            "best_passed_tests": attempt.best_passed_tests,
            "total_tests": len(q.test_cases or []),
        },
        "submissions": [
            {
                "id": s.id,
                "submission_status": s.submission_status,
                "is_correct": s.is_correct,
                "passed_test_cases": s.passed_test_cases,
                "total_test_cases": s.total_test_cases,
                "execution_time_ms": s.execution_time_ms,
                "chart_images": s.chart_images or [],
                "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
            }
            for s in subs
        ],
    }


@router.get("/datasets/{dataset_id}/download")
def student_download_dataset(dataset_id: str, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    require_student_analytics_access(db, student)
    ds = db.query(AnalyticsDataset).filter(AnalyticsDataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    # Verify student has at least one accessible published question attached to this dataset
    attached_qs = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.dataset_id == dataset_id).all()
    if not any(_student_can_access_question(db, q, student.id)[0] for q in attached_qs):
        raise HTTPException(status_code=403, detail="Dataset access requires an assigned published exercise.")
    return Response(
        content=ds.csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{ds.filename}"'},
    )


@router.post("/questions/{question_id}/hint")
def student_reveal_analytics_hint(question_id: str, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    q = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Exercise not found.")
    ok, pset = _student_can_access_question(db, q, student.id)
    if not ok or not pset:
        raise HTTPException(status_code=403, detail="Access denied.")
    attempt = db.query(AnalyticsAttempt).filter(AnalyticsAttempt.question_id == q.id, AnalyticsAttempt.student_id == student.id).first()
    if not attempt:
        attempt = AnalyticsAttempt(question_id=q.id, practice_set_id=pset.id, student_id=student.id, status="in_progress")
        db.add(attempt)
        db.flush()

    all_hints = list(q.hints or [])
    if attempt.hints_revealed < len(all_hints):
        attempt.hints_revealed += 1
        if q.topic_id:
            prog = db.query(AnalyticsTopicProgress).filter(AnalyticsTopicProgress.topic_id == q.topic_id, AnalyticsTopicProgress.student_id == student.id).first()
            if prog:
                prog.hints_used += 1
        db.commit()
    return {
        "hints_revealed": attempt.hints_revealed,
        "total_hints": len(all_hints),
        "revealed_hints": [{"hint_order": h.hint_order, "hint_text": h.hint_text} for h in all_hints[: attempt.hints_revealed]],
    }


def _question_datasets_map(db: Session, q: AnalyticsQuestion) -> Optional[Dict[str, str]]:
    if not q.dataset_id:
        return None
    ds = db.query(AnalyticsDataset).filter(AnalyticsDataset.id == q.dataset_id).first()
    if not ds:
        return None
    return {ds.filename: ds.csv_content}


@router.post("/questions/{question_id}/run", dependencies=[Depends(enforce_rate_limit("analytics_run", 40))])
def student_run_analytics_code(question_id: str, payload: AnalyticsRunIn, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    q = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Exercise not found.")
    ok, pset = _student_can_access_question(db, q, student.id)
    if not ok or not pset:
        raise HTTPException(status_code=403, detail="Access denied.")

    attempt = db.query(AnalyticsAttempt).filter(AnalyticsAttempt.question_id == q.id, AnalyticsAttempt.student_id == student.id).first()
    if attempt:
        attempt.last_code = payload.code
        # Business Rule 18: clicking Run Code NEVER marks a question completed
        if attempt.status == "not_started":
            attempt.status = "in_progress"
        db.commit()

    ds_map = _question_datasets_map(db, q)
    res = execute_analytics_python(
        payload.code,
        stdin_input=payload.stdin_input,
        datasets=ds_map,
        timeout_sec=q.execution_timeout_sec,
        memory_limit_mb=max(512, q.memory_limit_mb),
        capture_charts=True,
        capture_visual_objects=True,
    )
    return {
        "status": res.status,
        "stdout": res.stdout,
        "stderr": res.stderr,
        "friendly_error": res.friendly_error,
        "execution_time_ms": res.execution_time_ms,
        "charts": res.charts,
        "visual_objects": res.visual_objects,
        "completion_status": attempt.status if attempt else "in_progress",
    }


def _run_question_tests(db: Session, q: AnalyticsQuestion, code: str, *, reveal_hidden: bool = False) -> Dict[str, Any]:
    ds_map = _question_datasets_map(db, q)
    tcs = list(q.test_cases or [])
    if not tcs:
        res = execute_analytics_python(code, datasets=ds_map, timeout_sec=q.execution_timeout_sec, memory_limit_mb=max(512, q.memory_limit_mb), capture_charts=True)
        passed_flag = res.exit_code == 0 and (q.question_type != "visualization" or len(res.charts) > 0)
        return {
            "submission_status": "Accepted" if passed_flag else ("Runtime Error" if res.status != "blocked" else "Blocked"),
            "is_correct": passed_flag,
            "passed": 1 if passed_flag else 0,
            "total": 1,
            "execution_time_ms": res.execution_time_ms,
            "error_message": res.stderr or None,
            "friendly_error": res.friendly_error,
            "charts": res.charts,
            "results": [],
        }

    results: List[Dict[str, Any]] = []
    all_charts: List[str] = []
    passed = 0
    total_ms = 0
    first_err = None
    first_friendly = None

    for idx, tc in enumerate(tcs, start=1):
        res = execute_analytics_python(
            code,
            stdin_input=tc.input_data or "",
            datasets=ds_map,
            timeout_sec=q.execution_timeout_sec,
            memory_limit_mb=max(512, q.memory_limit_mb),
            capture_charts=True,
        )
        total_ms += res.execution_time_ms
        if res.charts:
            all_charts = res.charts

        if res.status != "completed" or res.exit_code != 0:
            if first_err is None:
                first_err = res.stderr
                first_friendly = res.friendly_error
            item: Dict[str, Any] = {
                "case_number": idx,
                "is_hidden": bool(tc.is_hidden),
                "passed": False,
                "status": "Error",
                "error_message": res.stderr if (not tc.is_hidden or reveal_hidden) else "Runtime or syntax error on hidden test.",
            }
            if not tc.is_hidden or reveal_hidden:
                item["input_data"] = tc.input_data
                item["expected_output"] = tc.expected_output
                item["actual_output"] = res.stdout
            results.append(item)
            if res.status in ("syntax_error", "blocked"):
                break
            continue

        ok = compare_analytics_output(
            actual_stdout=res.stdout,
            expected_output=tc.expected_output,
            eval_mode=q.eval_mode,
            charts=res.charts,
            exit_code=res.exit_code,
        )
        if ok:
            passed += 1
        item = {
            "case_number": idx,
            "is_hidden": bool(tc.is_hidden),
            "passed": ok,
            "status": "Passed" if ok else "Failed",
        }
        if not tc.is_hidden:
            item["input_data"] = tc.input_data
            item["expected_output"] = tc.expected_output
            item["actual_output"] = res.stdout.rstrip("\n")
        results.append(item)

    total = len(tcs)
    is_ok = passed == total
    sub_status = "Accepted" if is_ok else ("Runtime Error" if first_err else "Wrong Answer")
    return {
        "submission_status": sub_status,
        "is_correct": is_ok,
        "passed": passed,
        "total": total,
        "execution_time_ms": total_ms,
        "error_message": first_err,
        "friendly_error": first_friendly,
        "charts": all_charts,
        "results": results,
    }


@router.post("/questions/{question_id}/test", dependencies=[Depends(enforce_rate_limit("analytics_test", 30))])
def student_test_analytics_code(question_id: str, payload: AnalyticsRunIn, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    q = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Exercise not found.")
    ok, _pset = _student_can_access_question(db, q, student.id)
    if not ok:
        raise HTTPException(status_code=403, detail="Access denied.")

    eval_res = _run_question_tests(db, q, payload.code, reveal_hidden=False)
    public_only = [r for r in eval_res["results"] if not r.get("is_hidden")]
    hidden_rows = [r for r in eval_res["results"] if r.get("is_hidden")]
    return {
        "status": eval_res["submission_status"],
        "passed_tests": sum(1 for r in public_only if r["passed"]),
        "total_tests": len(public_only),
        "hidden_passed": sum(1 for r in hidden_rows if r["passed"]),
        "hidden_total": len(hidden_rows),
        "execution_time_ms": eval_res["execution_time_ms"],
        "friendly_error": eval_res["friendly_error"],
        "charts": eval_res["charts"],
        "results": public_only,
    }


@router.post("/questions/{question_id}/submit", dependencies=[Depends(enforce_rate_limit("analytics_submit", 30))])
def student_submit_analytics_solution(question_id: str, payload: AnalyticsSubmitIn, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    q = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Exercise not found.")
    ok, pset = _student_can_access_question(db, q, student.id)
    if not ok or not pset:
        raise HTTPException(status_code=403, detail="Access denied.")

    attempt = db.query(AnalyticsAttempt).filter(AnalyticsAttempt.question_id == q.id, AnalyticsAttempt.student_id == student.id).first()
    if not attempt:
        attempt = AnalyticsAttempt(question_id=q.id, practice_set_id=pset.id, student_id=student.id, status="in_progress")
        db.add(attempt)
        db.flush()

    is_objective = q.question_type in ("mcq", "output_prediction", "identify_code")
    if is_objective:
        if not payload.selected_answer.strip():
            raise HTTPException(status_code=400, detail="Select an answer before submitting.")
        is_ok = payload.selected_answer.strip() == (q.correct_answer or "").strip()
        sub = AnalyticsSubmission(
            question_id=q.id,
            attempt_id=attempt.id,
            student_id=student.id,
            submitted_answer=payload.selected_answer.strip(),
            submission_status="Accepted" if is_ok else "Incorrect Answer",
            is_correct=is_ok,
            passed_test_cases=1 if is_ok else 0,
            total_test_cases=1,
            execution_time_ms=0,
        )
        db.add(sub)
        attempt.selected_answer = payload.selected_answer.strip()
        attempt.attempts_count += 1
        if is_ok:
            attempt.correct_count += 1
            attempt.best_passed_tests = 1
            attempt.status = "completed"
            attempt.completed_at = _utcnow()
        elif attempt.status != "completed":
            attempt.status = "in_progress"
        mastery = _update_topic_progress_and_mastery(db, topic_id=q.topic_id, student_id=student.id, is_correct=is_ok, is_coding=False, error_type=None if is_ok else "ConceptMismatch")
        db.commit()
        return {
            "submission_id": sub.id,
            "submission_status": sub.submission_status,
            "is_correct": is_ok,
            "explanation": q.explanation,
            "completion_status": attempt.status,
            "mastery_status": mastery.mastery_status if mastery else None,
        }

    # Coding / Debugging / Fill-in-blanks / Dataset Analysis / Visualization
    if not payload.code.strip():
        raise HTTPException(status_code=400, detail="Write your Python code before submitting.")
    eval_res = _run_question_tests(db, q, payload.code, reveal_hidden=False)
    is_ok = eval_res["is_correct"]
    err_kind = None
    if eval_res["error_message"]:
        m_err = re.search(r"([A-Za-z]+Error)", eval_res["error_message"])
        err_kind = m_err.group(1) if m_err else "RuntimeError"
    elif not is_ok:
        err_kind = "WrongAnswer"

    sub = AnalyticsSubmission(
        question_id=q.id,
        attempt_id=attempt.id,
        student_id=student.id,
        submitted_code=payload.code,
        submission_status=eval_res["submission_status"],
        is_correct=is_ok,
        passed_test_cases=eval_res["passed"],
        total_test_cases=eval_res["total"],
        execution_time_ms=eval_res["execution_time_ms"],
        error_message=eval_res["error_message"],
        friendly_error=eval_res["friendly_error"],
        chart_images=eval_res["charts"],
        test_results=eval_res["results"],
    )
    db.add(sub)
    attempt.last_code = payload.code
    attempt.attempts_count += 1
    attempt.best_passed_tests = max(attempt.best_passed_tests or 0, eval_res["passed"])
    attempt.total_tests = eval_res["total"]
    attempt.last_error_type = err_kind
    if is_ok:
        attempt.correct_count += 1
        attempt.status = "completed"
        attempt.completed_at = _utcnow()
    elif attempt.status != "completed":
        attempt.status = "in_progress"

    mastery = _update_topic_progress_and_mastery(
        db, topic_id=q.topic_id, student_id=student.id, is_correct=is_ok, is_coding=True, error_type=err_kind
    )
    db.commit()
    return {
        "submission_id": sub.id,
        "submission_status": eval_res["submission_status"],
        "is_correct": is_ok,
        "passed_test_cases": eval_res["passed"],
        "total_test_cases": eval_res["total"],
        "execution_time_ms": eval_res["execution_time_ms"],
        "friendly_error": eval_res["friendly_error"],
        "charts": eval_res["charts"],
        "results": eval_res["results"],
        "completion_status": attempt.status,
        "mastery_status": mastery.mastery_status if mastery else None,
        "recommended_action": mastery.recommended_action if mastery else None,
    }


@router.post("/questions/{question_id}/tutor", dependencies=[Depends(enforce_rate_limit("analytics_tutor", 20))])
def student_analytics_ai_tutor(question_id: str, payload: AnalyticsTutorIn, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    q = db.query(AnalyticsQuestion).filter(AnalyticsQuestion.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Exercise not found.")
    ok, pset = _student_can_access_question(db, q, student.id)
    if not ok or not pset:
        raise HTTPException(status_code=403, detail="Access denied.")
    if not pset.ai_assistant_enabled:
        raise HTTPException(status_code=403, detail="AI Teaching Assistant is disabled for this practice set.")

    topics_q = db.query(AnalyticsTopic).filter(AnalyticsTopic.module_id == q.module_id, AnalyticsTopic.status.in_(["taught", "available_for_practice"])).all() if q.module_id else []
    approved_topics = [
        {"id": t.id, "name": t.name, "allowed_functions": t.allowed_functions or [], "allowed_concepts": t.allowed_concepts or []}
        for t in topics_q
    ] or [{"name": q.topic_name, "allowed_functions": q.required_functions or [], "allowed_concepts": q.required_concepts or []}]

    chain = get_ordered_provider_chain(db)
    return ask_analytics_ai_tutor(
        student_question=payload.message,
        question_title=q.title,
        question_text=q.question_text,
        library=q.library,
        approved_topics=approved_topics,
        student_code=payload.code,
        execution_stdout=payload.last_stdout,
        execution_stderr=payload.last_stderr,
        allow_full_solution=bool(pset.ai_reveal_solution_enabled),
        provider_chain=chain,
    )


@router.post("/feedback", status_code=201)
def student_submit_analytics_feedback(payload: AnalyticsFeedbackIn, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    require_student_analytics_access(db, student)
    fb = AnalyticsFeedback(
        question_id=payload.question_id,
        practice_set_id=payload.practice_set_id,
        student_id=student.id,
        category=payload.category,
        comment=payload.comment.strip(),
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return {"id": fb.id, "status": fb.status, "message": "Thank you! Your feedback helps your instructor improve this exercise."}
