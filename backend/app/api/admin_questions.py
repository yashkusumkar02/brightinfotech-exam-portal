"""Admin Question Bank and AI Syllabus Question Generator endpoints."""

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai.question_generator import (
    AIProviderError,
    generate_questions_from_syllabus,
    parse_syllabus_prompt,
    regenerate_single_question,
    test_ai_provider_connection,
)
from app.core.database import get_db
from app.models.models import Admin, InstituteSettings, QuestionBank
from app.schemas.schemas import (
    AIApproveRequest,
    AIGenerateRequest,
    AIRegenerateSingleRequest,
    AITestConnectionRequest,
    AdminQuestionOut,
    QuestionCreate,
    QuestionUpdate,
)
from app.security.auth import get_current_admin
from app.security.crypto import decrypt_secret

router = APIRouter(prefix="/admin/questions", tags=["Admin Questions & AI"])


class PromptParseRequest(BaseModel):
    syllabus_prompt: str


@router.get("", response_model=List[AdminQuestionOut])
def list_questions(
    course_name: Optional[str] = Query(default=None),
    topic: Optional[str] = Query(default=None),
    difficulty: Optional[str] = Query(default=None),
    question_type: Optional[str] = Query(default=None),
    approved_only: bool = Query(default=False),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    query = db.query(QuestionBank)
    if course_name:
        query = query.filter(QuestionBank.course_name == course_name)
    if topic:
        query = query.filter(QuestionBank.topic.ilike(f"%{topic}%"))
    if difficulty:
        query = query.filter(QuestionBank.difficulty == difficulty)
    if question_type:
        query = query.filter(QuestionBank.question_type == question_type)
    if approved_only:
        query = query.filter(QuestionBank.is_approved.is_(True))
    return query.order_by(QuestionBank.created_at.desc()).all()


@router.post("", response_model=AdminQuestionOut, status_code=status.HTTP_201_CREATED)
def create_question(
    payload: QuestionCreate,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = QuestionBank(
        course_name=(payload.course_name or "Python Programming").strip()[:150],
        topic=payload.topic.strip()[:150],
        difficulty=payload.difficulty,
        question_type=payload.question_type,
        question_text=payload.question_text,
        code_snippet=payload.code_snippet,
        marks=payload.marks,
        options=payload.options,
        correct_answer=payload.correct_answer,
        explanation=payload.explanation,
        starter_code=payload.starter_code,
        public_test_cases=[tc.model_dump() for tc in payload.public_test_cases],
        hidden_test_cases=[tc.model_dump() for tc in payload.hidden_test_cases],
        execution_timeout_sec=payload.execution_timeout_sec,
        memory_limit_mb=payload.memory_limit_mb,
        is_ai_generated=payload.is_ai_generated,
        is_approved=payload.is_approved,
        created_by=admin.id,
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return q


@router.put("/{question_id}", response_model=AdminQuestionOut)
def update_question(
    question_id: str,
    payload: QuestionUpdate,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(QuestionBank).filter(QuestionBank.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found.")

    data = payload.model_dump(exclude_unset=True)
    if "public_test_cases" in data and data["public_test_cases"] is not None:
        data["public_test_cases"] = [tc.model_dump() if hasattr(tc, "model_dump") else tc for tc in payload.public_test_cases or []]
    if "hidden_test_cases" in data and data["hidden_test_cases"] is not None:
        data["hidden_test_cases"] = [tc.model_dump() if hasattr(tc, "model_dump") else tc for tc in payload.hidden_test_cases or []]

    for field, val in data.items():
        setattr(q, field, val)
    db.commit()
    db.refresh(q)
    return q


@router.delete("/{question_id}")
def delete_question(
    question_id: str,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    q = db.query(QuestionBank).filter(QuestionBank.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found.")
    db.delete(q)
    db.commit()
    return {"message": "Question deleted successfully."}


@router.post("/import")
def import_questions_json(
    questions: List[QuestionCreate],
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    created_ids = []
    for item in questions:
        q = QuestionBank(
            course_name=(item.course_name or "Python Programming").strip()[:150],
            topic=item.topic.strip()[:150],
            difficulty=item.difficulty,
            question_type=item.question_type,
            question_text=item.question_text,
            code_snippet=item.code_snippet,
            marks=item.marks,
            options=item.options,
            correct_answer=item.correct_answer,
            explanation=item.explanation,
            starter_code=item.starter_code,
            public_test_cases=[tc.model_dump() for tc in item.public_test_cases],
            hidden_test_cases=[tc.model_dump() for tc in item.hidden_test_cases],
            execution_timeout_sec=item.execution_timeout_sec,
            memory_limit_mb=item.memory_limit_mb,
            is_ai_generated=item.is_ai_generated,
            is_approved=item.is_approved,
            created_by=admin.id,
        )
        db.add(q)
        db.flush()
        created_ids.append(q.id)
    db.commit()
    return {"imported_count": len(created_ids), "question_ids": created_ids}


@router.get("/export", response_model=List[AdminQuestionOut])
def export_questions_json(
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return db.query(QuestionBank).order_by(QuestionBank.topic, QuestionBank.question_type).all()


# --- AI Question Generator ---

@router.post("/ai/parse-prompt")
def parse_prompt_endpoint(
    payload: PromptParseRequest,
    _admin: Admin = Depends(get_current_admin),
):
    return parse_syllabus_prompt(payload.syllabus_prompt)


def _get_saved_ai_config(
    db: Session,
    target: str = "primary",
) -> tuple[InstituteSettings, str | None, str | None, str | None, str]:
    inst = db.query(InstituteSettings).first()
    if not inst:
        inst = InstituteSettings()
        db.add(inst)
        db.commit()
        db.refresh(inst)
    if target == "fallback":
        api_key = decrypt_secret(inst.fallback_ai_api_key_encrypted)
        return inst, inst.fallback_ai_provider, inst.fallback_ai_model, inst.fallback_ai_base_url, api_key
    api_key = decrypt_secret(inst.ai_api_key_encrypted)
    return inst, inst.default_ai_provider, inst.ai_model, inst.ai_base_url, api_key


@router.post("/ai/test-connection")
def ai_test_connection(
    payload: AITestConnectionRequest = Body(default=AITestConnectionRequest()),
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    target = payload.target or "primary"
    inst, saved_provider, saved_model, saved_base_url, saved_key = _get_saved_ai_config(db, target=target)
    using_unsaved_candidate = bool(payload.api_key and payload.api_key.strip())
    provider = payload.provider or saved_provider
    model = payload.model if payload.model is not None else saved_model
    base_url = payload.base_url if payload.base_url is not None else saved_base_url
    api_key = payload.api_key.strip() if using_unsaved_candidate and payload.api_key else saved_key

    try:
        res = test_ai_provider_connection(
            provider_override=provider,
            api_key_override=api_key,
            model_override=model,
            base_url_override=base_url,
        )
        if not using_unsaved_candidate:
            now = datetime.now(timezone.utc)
            if target == "fallback":
                inst.fallback_ai_verified = True
                inst.fallback_ai_last_verified_at = now
            else:
                inst.ai_connection_verified = True
                inst.ai_last_verified_at = now
            db.commit()
        return {**res, "target": target, "saved_key_verified": not using_unsaved_candidate}
    except AIProviderError as exc:
        if not using_unsaved_candidate:
            if target == "fallback":
                inst.fallback_ai_verified = False
            else:
                inst.ai_connection_verified = False
            db.commit()
        raise HTTPException(status_code=exc.status_code, detail=exc.user_message) from exc
    except Exception as exc:
        if not using_unsaved_candidate:
            if target == "fallback":
                inst.fallback_ai_verified = False
            else:
                inst.ai_connection_verified = False
            db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"AI connection check failed: {exc}") from exc


@router.post("/ai/generate")
def ai_generate_questions(
    payload: AIGenerateRequest,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _inst, provider, model, base_url, api_key = _get_saved_ai_config(db)
    try:
        return generate_questions_from_syllabus(
            payload,
            provider_override=provider,
            api_key_override=api_key,
            model_override=model,
            base_url_override=base_url,
        )
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.user_message) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"AI generation failed: {exc}") from exc


@router.post("/ai/regenerate-single")
def ai_regenerate_single(
    payload: AIRegenerateSingleRequest,
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    _inst, provider, model, base_url, api_key = _get_saved_ai_config(db)
    try:
        return regenerate_single_question(
            payload,
            provider_override=provider,
            api_key_override=api_key,
            model_override=model,
            base_url_override=base_url,
        )
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.user_message) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Regeneration failed: {exc}") from exc


@router.post("/ai/approve", response_model=List[AdminQuestionOut])
def ai_approve_and_save(
    payload: AIApproveRequest,
    admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Persist only Admin-approved AI questions into the reusable Question Bank."""
    saved: List[QuestionBank] = []
    for item in payload.questions:
        q = QuestionBank(
            course_name=(item.course_name or "Python Programming").strip()[:150],
            topic=item.topic.strip()[:150],
            difficulty=item.difficulty,
            question_type=item.question_type,
            question_text=item.question_text,
            code_snippet=item.code_snippet,
            marks=item.marks,
            options=item.options,
            correct_answer=item.correct_answer,
            explanation=item.explanation,
            starter_code=item.starter_code,
            public_test_cases=[tc.model_dump() for tc in item.public_test_cases],
            hidden_test_cases=[tc.model_dump() for tc in item.hidden_test_cases],
            execution_timeout_sec=item.execution_timeout_sec,
            memory_limit_mb=item.memory_limit_mb,
            is_ai_generated=True,
            is_approved=True,
            created_by=admin.id,
        )
        db.add(q)
        saved.append(q)
    db.commit()
    for q in saved:
        db.refresh(q)
    return saved
