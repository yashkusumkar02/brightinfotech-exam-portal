"""Main FastAPI entrypoint for BrightInfoTech Python Examination Portal."""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging

import anyio
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import admin_exams, admin_management, admin_questions, analytics_admin, analytics_student, auth, practice, student_exam, visualizer
from app.api.visualizer import seed_default_visualization_templates
from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.models.models import Admin, ExamGenerationJob, ExamGenerationLog, InstituteSettings, QuestionBank
from app.security.auth import hash_password
from app.services.ai_provider_manager import ensure_default_ai_providers
from app.services.analytics_seed_service import seed_default_analytics_curriculum
from app.services.exam_lifecycle import sync_expired_exams

logger = logging.getLogger(__name__)


def bootstrap_initial_data() -> None:
    """Initialize DB tables, default institute settings, AI providers, and optional initial Admin."""
    settings = get_settings()
    settings.validate_production_secrets()
    init_db()

    db = SessionLocal()
    try:
        if not db.query(InstituteSettings).first():
            db.add(InstituteSettings(default_email_provider="manual"))
            db.commit()
        ensure_default_ai_providers(db)
        seed_default_visualization_templates(db)
        seed_default_analytics_curriculum(db)

        if settings.INITIAL_ADMIN_EMAIL and settings.INITIAL_ADMIN_PASSWORD:
            email = settings.INITIAL_ADMIN_EMAIL.strip().lower()
            existing = db.query(Admin).filter(Admin.email == email).first()
            if not existing:
                db.add(
                    Admin(
                        email=email,
                        full_name=settings.INITIAL_ADMIN_NAME,
                        password_hash=hash_password(settings.INITIAL_ADMIN_PASSWORD),
                        is_active=True,
                    )
                )
                db.commit()

        # Recover any generation jobs left in 'running' state by a previous crashed/restarted worker
        stale_jobs = db.query(ExamGenerationJob).filter(ExamGenerationJob.status == "running").all()
        now_utc = datetime.now(timezone.utc)
        for job in stale_jobs:
            last_ts = job.updated_at or job.started_at or job.created_at
            if last_ts is not None:
                if last_ts.tzinfo is None:
                    last_ts = last_ts.replace(tzinfo=timezone.utc)
                if (now_utc - last_ts).total_seconds() < 10:
                    continue
            valid_cnt = (
                db.query(QuestionBank)
                .filter(
                    QuestionBank.exam_id == job.exam_id,
                    QuestionBank.question_bank_version == job.question_bank_version,
                    QuestionBank.is_approved.is_(True),
                    QuestionBank.validation_status == "valid",
                )
                .count()
            )
            job.status = "partial_failed" if valid_cnt > 0 else "failed"
            job.completed_at = now_utc
            if not job.error_message:
                job.error_message = (
                    "Previous generation worker was interrupted by server restart. "
                    "Click 'Generate Missing Questions' to resume."
                )
        if stale_jobs:
            db.commit()
        sync_expired_exams(db)
    finally:
        db.close()


async def _exam_expiry_scheduler() -> None:
    """Periodically auto-complete exams whose scheduled IST end_time has passed."""
    while True:
        await asyncio.sleep(30)
        db = SessionLocal()
        try:
            sync_expired_exams(db)
        except Exception:  # noqa: BLE001
            logger.exception("Error while running periodic exam expiry sync")
        finally:
            db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        limiter = anyio.to_thread.current_default_thread_limiter()
        limiter.total_tokens = max(int(limiter.total_tokens), 128)
    except Exception:  # noqa: BLE001
        pass
    bootstrap_initial_data()
    expiry_task = None
    if get_settings().APP_ENV != "test":
        expiry_task = asyncio.create_task(_exam_expiry_scheduler())
    try:
        yield
    finally:
        if expiry_task is not None:
            expiry_task.cancel()
            try:
                await expiry_task
            except asyncio.CancelledError:
                pass


settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Exam-Session-Token",
    ],
)


@app.exception_handler(Exception)
async def global_safe_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled server exception sanitized from client response: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=()"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": settings.APP_NAME, "env": settings.APP_ENV}


app.include_router(auth.router, prefix="/api/v1")
app.include_router(admin_management.router, prefix="/api/v1")
app.include_router(admin_questions.router, prefix="/api/v1")
app.include_router(admin_exams.router, prefix="/api/v1")
app.include_router(student_exam.router, prefix="/api/v1")
app.include_router(visualizer.router, prefix="/api/v1")
app.include_router(practice.router, prefix="/api/v1")
app.include_router(analytics_admin.router, prefix="/api/v1")
app.include_router(analytics_student.router, prefix="/api/v1")
