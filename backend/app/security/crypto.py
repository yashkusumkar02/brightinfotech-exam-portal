"""Symmetric encryption and masking helpers for Admin-uploaded integration secrets."""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def _get_fernet() -> Fernet:
    settings = get_settings()
    # Derive a 32-byte Fernet key from server secret material
    material = f"{settings.JWT_SECRET_KEY}:{settings.ACCESS_CODE_HMAC_SECRET}".encode("utf-8")
    digest = hashlib.sha256(material).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a secret string at rest using Fernet."""
    return _get_fernet().encrypt(plaintext.strip().encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str | None) -> str:
    """Decrypt a stored secret string; returns empty string if missing or invalid."""
    if not ciphertext:
        return ""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError):
        return ""


def mask_secret(plaintext: str) -> str:
    """Return a non-sensitive masked preview (e.g., AIza••••1234)."""
    val = plaintext.strip()
    if not val:
        return ""
    if len(val) <= 8:
        return "••••"
    return f"{val[:4]}••••{val[-4:]}"
