"""Authentication endpoints for Admin and Student portals (no public registration)."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.models import Admin, InstituteSettings, SecurityAuditLog, Student
from app.schemas.schemas import AdminLoginRequest, StudentLoginRequest, TokenResponse
from app.security.auth import (
    bearer_scheme,
    create_access_token,
    get_current_admin,
    get_current_student,
    revoke_access_token,
    verify_password,
)
from app.security.rate_limit import enforce_rate_limit, rate_limiter
from app.services.analytics_access_service import resolve_student_analytics_access

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request | None) -> str:
    return request.client.host if request and request.client else "unknown"


@router.get("/branding")
def get_public_branding(db: Session = Depends(get_db)):
    """Return non-sensitive institute branding for login screens."""
    settings = db.query(InstituteSettings).first()
    return {
        "institute_name": settings.institute_name if settings else "DRISHTI",
        "logo_url": settings.logo_url if settings else None,
        "product_name": "Interactive Coding & Learning Platform",
        "tagline": "Learn to Code. Visualize Logic. Practice. Master Programming.",
    }


@router.post("/admin/login", response_model=TokenResponse, dependencies=[Depends(enforce_rate_limit("admin_login", 20))])
def admin_login(payload: AdminLoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    admin = db.query(Admin).filter(Admin.email == payload.email.lower()).first()
    if not admin or not admin.is_active or not verify_password(payload.password, admin.password_hash):
        db.add(SecurityAuditLog(
            actor_role="admin",
            actor_identifier=payload.email.lower(),
            event_type="admin_login_failed",
            ip_address=ip,
            details={"reason": "invalid_credentials_or_inactive"},
        ))
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator email or password.",
        )
    db.add(SecurityAuditLog(
        actor_role="admin",
        actor_id=admin.id,
        actor_identifier=admin.email,
        event_type="admin_login_success",
        ip_address=ip,
    ))
    db.commit()
    token = create_access_token(admin.id, "admin", admin.email)
    return TokenResponse(
        access_token=token,
        role="admin",
        user={"id": admin.id, "email": admin.email, "full_name": admin.full_name},
    )


@router.post("/student/login", response_model=TokenResponse, dependencies=[Depends(enforce_rate_limit("student_login", 600))])
def student_login(payload: StudentLoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = _client_ip(request)
    ident = payload.identifier.strip().lower()
    if get_settings().APP_ENV != "test":
        rate_limiter.check(f"student_login_ident:{ident}", limit_override=12)
    student = (
        db.query(Student)
        .filter(or_(Student.username.ilike(ident), Student.email.ilike(ident)))
        .first()
    )
    if not student or not verify_password(payload.password, student.password_hash):
        db.add(SecurityAuditLog(
            actor_role="student",
            actor_identifier=ident,
            event_type="student_login_failed",
            ip_address=ip,
            details={"reason": "invalid_credentials"},
        ))
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid student username/email or password.",
        )
    if not student.is_active:
        db.add(SecurityAuditLog(
            actor_role="student",
            actor_id=student.id,
            actor_identifier=ident,
            event_type="student_login_failed",
            ip_address=ip,
            details={"reason": "account_deactivated"},
        ))
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your student account has been deactivated. Contact BrightInfoTech Admin.",
        )
    db.add(SecurityAuditLog(
        actor_role="student",
        actor_id=student.id,
        actor_identifier=student.username,
        event_type="student_login_success",
        ip_address=ip,
    ))
    db.commit()
    token = create_access_token(student.id, "student", student.email)
    da_access = resolve_student_analytics_access(db, student)
    return TokenResponse(
        access_token=token,
        role="student",
        user={
            "id": student.id,
            "student_code": student.student_code,
            "username": student.username,
            "email": student.email,
            "full_name": student.full_name,
            "data_analytics_access": da_access,
        },
    )


@router.get("/admin/me")
def get_admin_me(admin: Admin = Depends(get_current_admin)):
    return {"id": admin.id, "email": admin.email, "full_name": admin.full_name, "role": "admin"}


@router.get("/student/me")
def get_student_me(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    batches = [{"id": link.batch.id, "name": link.batch.name} for link in student.batch_links if link.batch]
    da_access = resolve_student_analytics_access(db, student)
    return {
        "id": student.id,
        "student_code": student.student_code,
        "username": student.username,
        "email": student.email,
        "full_name": student.full_name,
        "batches": batches,
        "data_analytics_access": da_access,
        "role": "student",
    }


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    credentials=Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    revoked = False
    if credentials and credentials.credentials:
        revoked = revoke_access_token(db, credentials.credentials)
    response.delete_cookie("bit_exam_session")
    db.add(SecurityAuditLog(
        actor_role="user",
        event_type="auth_logout",
        ip_address=_client_ip(request),
        details={"token_revoked": revoked},
    ))
    db.commit()
    return {"message": "Logged out successfully.", "token_revoked": revoked}
