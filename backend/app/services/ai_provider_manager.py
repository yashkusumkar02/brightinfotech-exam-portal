"""Multi-provider AI configuration manager with encrypted secrets and ordered failover chain."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.ai.question_generator import DEFAULT_MODELS, _sanitize_error_text
from app.models.models import AIProviderConfig, InstituteSettings
from app.security.crypto import decrypt_secret, encrypt_secret, mask_secret

PROVIDER_CATALOG = [
    {"provider": "gemini", "display_name": "Google Gemini", "default_model": DEFAULT_MODELS["gemini"], "default_base_url": ""},
    {"provider": "groq", "display_name": "Groq", "default_model": DEFAULT_MODELS["groq"], "default_base_url": "https://api.groq.com/openai/v1"},
    {"provider": "openai", "display_name": "OpenAI", "default_model": DEFAULT_MODELS["openai"], "default_base_url": "https://api.openai.com/v1"},
    {"provider": "openrouter", "display_name": "OpenRouter", "default_model": DEFAULT_MODELS["openrouter"], "default_base_url": "https://openrouter.ai/api/v1"},
    {"provider": "ollama", "display_name": "Ollama (Local)", "default_model": DEFAULT_MODELS["ollama"], "default_base_url": "http://localhost:11434/v1"},
    {"provider": "grok", "display_name": "xAI Grok", "default_model": DEFAULT_MODELS["grok"], "default_base_url": "https://api.x.ai/v1"},
    {"provider": "anthropic", "display_name": "Anthropic Claude", "default_model": DEFAULT_MODELS["anthropic"], "default_base_url": "https://api.anthropic.com/v1"},
    {"provider": "openai_compatible", "display_name": "Custom OpenAI-Compatible", "default_model": DEFAULT_MODELS["openai_compatible"], "default_base_url": ""},
]


def ensure_default_ai_providers(db: Session) -> List[AIProviderConfig]:
    """Ensure all supported AI provider rows exist and stay synced with legacy InstituteSettings."""
    inst = db.query(InstituteSettings).first()
    if not inst:
        inst = InstituteSettings()
        db.add(inst)
        db.flush()

    existing = {row.provider: row for row in db.query(AIProviderConfig).all()}
    changed = False
    for idx, spec in enumerate(PROVIDER_CATALOG, start=1):
        prov = spec["provider"]
        if prov not in existing:
            row = AIProviderConfig(
                provider=prov,
                display_name=spec["display_name"],
                is_enabled=False,
                priority_order=idx * 10,
                role="alternative",
                model_name=spec["default_model"],
                base_url=spec["default_base_url"] or None,
                connection_status="unverified",
            )
            # Sync legacy primary / fallback keys if upgrading an existing DB
            if inst.default_ai_provider == prov and inst.ai_api_key_encrypted:
                row.is_enabled = True
                row.role = "primary"
                row.priority_order = 1
                row.model_name = inst.ai_model or spec["default_model"]
                row.base_url = inst.ai_base_url or row.base_url
                row.api_key_encrypted = inst.ai_api_key_encrypted
                row.is_verified = bool(inst.ai_connection_verified)
                row.connection_status = "connected" if inst.ai_connection_verified else "unverified"
                row.last_verified_at = inst.ai_last_verified_at
            elif inst.fallback_ai_provider == prov and inst.fallback_ai_api_key_encrypted:
                row.is_enabled = True
                row.role = "fallback"
                row.priority_order = 2
                row.model_name = inst.fallback_ai_model or spec["default_model"]
                row.base_url = inst.fallback_ai_base_url or row.base_url
                row.api_key_encrypted = inst.fallback_ai_api_key_encrypted
                row.is_verified = bool(inst.fallback_ai_verified)
                row.connection_status = "connected" if inst.fallback_ai_verified else "unverified"
                row.last_verified_at = inst.fallback_ai_last_verified_at
            db.add(row)
            existing[prov] = row
            changed = True

    if changed:
        db.commit()

    return (
        db.query(AIProviderConfig)
        .order_by(AIProviderConfig.priority_order.asc(), AIProviderConfig.provider.asc())
        .all()
    )


def serialize_provider_config(row: AIProviderConfig) -> Dict[str, Any]:
    raw_key = decrypt_secret(row.api_key_encrypted)
    return {
        "id": row.id,
        "provider": row.provider,
        "display_name": row.display_name,
        "is_enabled": bool(row.is_enabled),
        "priority_order": int(row.priority_order),
        "role": row.role,
        "model_name": row.model_name,
        "base_url": row.base_url,
        "api_key_present": bool(raw_key) or row.provider == "ollama",
        "api_key_masked": mask_secret(raw_key) if raw_key else ("(Local / Optional)" if row.provider == "ollama" else None),
        "is_verified": bool(row.is_verified),
        "connection_status": row.connection_status,
        "last_error": row.last_error,
        "last_verified_at": row.last_verified_at,
        "updated_at": row.updated_at,
    }


def sync_institute_primary_fallback_from_providers(db: Session) -> None:
    """Keep legacy InstituteSettings primary & fallback columns aligned with AIProviderConfig."""
    inst = db.query(InstituteSettings).first()
    if not inst:
        inst = InstituteSettings()
        db.add(inst)

    rows = ensure_default_ai_providers(db)
    prim = next((r for r in rows if r.role == "primary"), None)
    fb = next((r for r in rows if r.role == "fallback" and r.is_enabled), None)
    if prim:
        inst.default_ai_provider = prim.provider
        inst.ai_model = prim.model_name or DEFAULT_MODELS.get(prim.provider, "")
        inst.ai_base_url = prim.base_url
        inst.ai_api_key_encrypted = prim.api_key_encrypted
        inst.ai_connection_verified = prim.is_verified
        inst.ai_last_verified_at = prim.last_verified_at
    if fb:
        inst.fallback_ai_provider = fb.provider
        inst.fallback_ai_model = fb.model_name
        inst.fallback_ai_base_url = fb.base_url
        inst.fallback_ai_api_key_encrypted = fb.api_key_encrypted
        inst.fallback_ai_verified = fb.is_verified
        inst.fallback_ai_last_verified_at = fb.last_verified_at
    else:
        inst.fallback_ai_provider = None
        inst.fallback_ai_model = None
        inst.fallback_ai_base_url = None
        inst.fallback_ai_api_key_encrypted = None
        inst.fallback_ai_verified = False


def get_ordered_provider_chain(
    db: Session,
    preferred_provider: Optional[str] = None,
    preferred_model: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Build ordered list of runnable enabled AI providers (Primary -> Fallback -> Alternatives)."""
    rows = ensure_default_ai_providers(db)
    role_rank = {"primary": 0, "fallback": 1, "alternative": 2}
    ordered_rows = sorted(
        rows,
        key=lambda r: (
            0 if preferred_provider and r.provider == preferred_provider.lower() else 1,
            role_rank.get(r.role, 3),
            r.priority_order,
        ),
    )

    chain: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for r in ordered_rows:
        # Allow explicitly requested preferred provider even if user hasn't toggled is_enabled when key/ollama exists
        explicitly_chosen = bool(preferred_provider and r.provider == preferred_provider.lower())
        if not r.is_enabled and not explicitly_chosen:
            continue
        api_key = decrypt_secret(r.api_key_encrypted)
        if not api_key and r.provider != "ollama":
            continue
        model = (
            preferred_model.strip()
            if explicitly_chosen and preferred_model and preferred_model.strip()
            else (r.model_name or DEFAULT_MODELS.get(r.provider, ""))
        )
        chain.append({
            "provider": r.provider,
            "model": model,
            "base_url": r.base_url or "",
            "api_key": api_key or "ollama",
            "role": r.role,
        })
        seen.add(r.provider)

    # Also honor legacy InstituteSettings primary/fallback if configured directly there
    inst = db.query(InstituteSettings).first()
    if inst:
        legacy_pairs = [
            (inst.default_ai_provider, inst.ai_model, inst.ai_base_url, inst.ai_api_key_encrypted, "primary"),
            (inst.fallback_ai_provider, inst.fallback_ai_model, inst.fallback_ai_base_url, inst.fallback_ai_api_key_encrypted, "fallback"),
        ]
        for prov, mod, bu, enc, role in legacy_pairs:
            if not prov or prov in seen:
                continue
            key = decrypt_secret(enc)
            if not key and prov != "ollama":
                continue
            item = {
                "provider": prov,
                "model": (preferred_model if preferred_provider == prov and preferred_model else mod) or DEFAULT_MODELS.get(prov, ""),
                "base_url": bu or "",
                "api_key": key or "ollama",
                "role": role,
            }
            if preferred_provider and prov == preferred_provider.lower():
                chain.insert(0, item)
            else:
                chain.append(item)
            seen.add(prov)

    return chain


def record_provider_health(
    db: Session,
    provider: str,
    *,
    ok: bool,
    error_message: Optional[str] = None,
    api_key: str = "",
) -> None:
    row = db.query(AIProviderConfig).filter(AIProviderConfig.provider == provider).first()
    if not row:
        return
    now = datetime.now(timezone.utc)
    if ok:
        row.is_verified = True
        row.connection_status = "connected"
        row.last_error = None
        row.last_verified_at = now
    else:
        row.connection_status = "failed"
        row.last_error = _sanitize_error_text(error_message or "Connection failed", api_key)[:500]
    db.flush()


def update_single_provider_config(
    db: Session,
    provider: str,
    *,
    is_enabled: Optional[bool] = None,
    priority_order: Optional[int] = None,
    role: Optional[str] = None,
    model_name: Optional[str] = None,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    clear_api_key: bool = False,
) -> AIProviderConfig:
    ensure_default_ai_providers(db)
    row = db.query(AIProviderConfig).filter(AIProviderConfig.provider == provider).first()
    if not row:
        raise ValueError(f"Unsupported AI provider '{provider}'.")

    if role == "primary":
        for other in db.query(AIProviderConfig).filter(AIProviderConfig.provider != provider, AIProviderConfig.role == "primary").all():
            other.role = "alternative"
        row.role = "primary"
        row.is_enabled = True
        if priority_order is None:
            row.priority_order = 1
    elif role == "fallback":
        for other in db.query(AIProviderConfig).filter(AIProviderConfig.provider != provider, AIProviderConfig.role == "fallback").all():
            other.role = "alternative"
        row.role = "fallback"
        if is_enabled is None:
            row.is_enabled = True
        if priority_order is None:
            row.priority_order = 2
    elif role == "alternative":
        row.role = "alternative"

    if is_enabled is not None:
        row.is_enabled = bool(is_enabled)
    if priority_order is not None:
        row.priority_order = int(priority_order)
    if model_name is not None:
        row.model_name = model_name.strip() or DEFAULT_MODELS.get(provider, "")
        row.is_verified = False
    if base_url is not None:
        row.base_url = base_url.strip() or None
        row.is_verified = False

    if clear_api_key:
        row.api_key_encrypted = None
        row.is_verified = False
        row.connection_status = "unverified"
        row.last_error = None
    elif api_key is not None and api_key.strip():
        row.api_key_encrypted = encrypt_secret(api_key.strip())
        row.is_verified = False
        row.connection_status = "unverified"
        row.last_error = None
        if is_enabled is None:
            row.is_enabled = True

    db.flush()
    sync_institute_primary_fallback_from_providers(db)
    db.commit()
    db.refresh(row)
    return row
