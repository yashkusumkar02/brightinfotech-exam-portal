"""Authentication, password hashing, JWT RBAC, and cryptographic access codes."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
import string
from typing import Literal

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.models import Admin, RevokedAuthToken, Student

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def generate_secure_temp_password(length: int = 12) -> str:
    """Generate a cryptographically secure temporary password meeting complexity rules."""
    upper = string.ascii_uppercase
    lower = string.ascii_lowercase
    digits = string.digits
    symbols = "!@#$%&*"
    all_chars = upper + lower + digits + symbols
    required = [
        secrets.choice(upper),
        secrets.choice(lower),
        secrets.choice(digits),
        secrets.choice(symbols),
    ]
    rest = [secrets.choice(all_chars) for _ in range(max(length - 4, 4))]
    combined = required + rest
    secrets.SystemRandom().shuffle(combined)
    return "".join(combined)


def generate_access_code(prefix: str = "BT") -> str:
    """Generate a human-readable, cryptographically secure exam access code (BT-XXXX-XXXX)."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    part1 = "".join(secrets.choice(alphabet) for _ in range(4))
    part2 = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"{prefix}-{part1}-{part2}"


def create_exam_session_token(
    attempt_id: str,
    exam_id: str,
    student_id: str,
    nonce: str,
    ttl_minutes: int | None = None,
) -> str:
    """Issue a short-lived, exam-specific HMAC/JWT session token bound to attempt/exam/student."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=ttl_minutes or settings.EXAM_SESSION_TTL_MINUTES)
    payload = {
        "sub": student_id,
        "attempt_id": attempt_id,
        "exam_id": exam_id,
        "nonce": nonce,
        "type": "exam_session",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")


def verify_exam_session_token(
    token: str,
    attempt_id: str,
    exam_id: str,
    student_id: str,
) -> dict | None:
    """Verify signed exam-specific session token; returns claims or None if invalid/mismatched."""
    settings = get_settings()
    try:
        claims = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=["HS256"])
        if claims.get("type") != "exam_session":
            return None
        if claims.get("attempt_id") != attempt_id or claims.get("exam_id") != exam_id or claims.get("sub") != student_id:
            return None
        return claims
    except jwt.InvalidTokenError:
        return None


def inspect_exam_session_cookie(token: str) -> dict | None:
    """Decode signed exam_session JWT if cryptographically authentic; returns None if tampered/expired."""
    settings = get_settings()
    try:
        claims = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=["HS256"])
        if claims.get("type") != "exam_session":
            return None
        return claims
    except jwt.InvalidTokenError:
        return None


def hash_access_code(raw_code: str, exam_id: str, student_id: str) -> str:
    """Compute an HMAC-SHA256 hash bound to (exam_id, student_id)."""
    settings = get_settings()
    normalized = raw_code.strip().upper()
    payload = f"{exam_id}:{student_id}:{normalized}".encode("utf-8")
    return hmac.new(
        settings.ACCESS_CODE_HMAC_SECRET.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()


def verify_access_code_hash(raw_code: str, expected_hash: str, exam_id: str, student_id: str) -> bool:
    """Constant-time verification of a student's exam access code."""
    candidate_hash = hash_access_code(raw_code, exam_id, student_id)
    return hmac.compare_digest(candidate_hash, expected_hash)


def create_access_token(subject_id: str, role: Literal["admin", "student"], email: str) -> str:
    """Create a signed JWT token containing role and unique jti claims."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": subject_id,
        "role": role,
        "email": email,
        "jti": secrets.token_hex(16),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm="HS256")


def revoke_access_token(db: Session, token: str) -> bool:
    """Persist JWT jti into RevokedAuthToken so logout immediately invalidates the session."""
    settings = get_settings()
    try:
        claims = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=["HS256"])
    except jwt.InvalidTokenError:
        return False
    jti = claims.get("jti")
    if not jti:
        return False
    exists = db.query(RevokedAuthToken).filter(RevokedAuthToken.jti == jti).first()
    if exists:
        return True
    exp_ts = claims.get("exp")
    exp_dt = datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else None
    db.add(
        RevokedAuthToken(
            jti=jti,
            subject_id=str(claims.get("sub") or ""),
            role=str(claims.get("role") or "unknown"),
            expires_at=exp_dt,
        )
    )
    db.commit()
    return True


def _assert_not_revoked(db: Session, claims: dict) -> None:
    jti = claims.get("jti")
    if jti:
        revoked = db.query(RevokedAuthToken).filter(RevokedAuthToken.jti == jti).first()
        if revoked:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session has been logged out. Please sign in again.",
            )


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=["HS256"])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please log in again.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc


def get_current_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Admin:
    """FastAPI dependency enforcing strict Admin role access."""
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    claims = decode_access_token(credentials.credentials)
    _assert_not_revoked(db, claims)
    if claims.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required.")
    admin = db.query(Admin).filter(Admin.id == claims.get("sub"), Admin.is_active.is_(True)).first()
    if not admin:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin account inactive or not found.")
    return admin


def get_current_student(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Student:
    """FastAPI dependency enforcing strict Student role access."""
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    claims = decode_access_token(credentials.credentials)
    _assert_not_revoked(db, claims)
    if claims.get("role") != "student":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Student access required.")
    student = db.query(Student).filter(Student.id == claims.get("sub"), Student.is_active.is_(True)).first()
    if not student:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Student account inactive or deactivated.")
    return student
