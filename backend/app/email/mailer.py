"""Resend transactional email service with strict credential validation,
persistent EmailOutbox queue, automatic retry, and Svix webhook verification.
"""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import logging
from typing import Any, Dict, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.models import EmailLog, EmailOutbox, Exam, InstituteSettings, Student
from app.security.crypto import decrypt_secret

logger = logging.getLogger(__name__)

PLACEHOLDER_PATTERNS = ("re_your_", "your-resend", "yourdomain.com", "example.com")


def is_placeholder_resend_value(value: str | None) -> bool:
    val = (value or "").strip().lower()
    if not val:
        return True
    return any(p in val for p in PLACEHOLDER_PATTERNS)


def resolve_resend_config(db: Session) -> Tuple[str, str, bool]:
    """Return (api_key, from_email, is_real_key_present) prioritizing Admin Settings over env."""
    settings = get_settings()
    inst = db.query(InstituteSettings).first()

    db_key = decrypt_secret(inst.resend_api_key_encrypted) if inst and inst.resend_api_key_encrypted else ""
    db_from = (inst.resend_from_email or "").strip() if inst else ""

    env_key = settings.RESEND_API_KEY.strip()
    env_from = settings.EMAIL_FROM.strip()

    api_key = db_key or ("" if is_placeholder_resend_value(env_key) else env_key)
    from_email = db_from or ("" if is_placeholder_resend_value(env_from) else env_from)

    return api_key, from_email, bool(api_key and from_email)


def _extract_resend_error(resp: httpx.Response) -> Tuple[str, Dict[str, Any]]:
    try:
        data = resp.json()
        msg = data.get("message") or data.get("error") or resp.text
        name = data.get("name") or ""
        return f"Resend HTTP {resp.status_code} ({name}): {msg}".strip(), (data if isinstance(data, dict) else {"raw": str(data)})
    except Exception:
        return f"Resend HTTP {resp.status_code}: {resp.text[:240]}", {"status_code": resp.status_code, "raw": resp.text[:240]}


def test_resend_connection(
    api_key: str,
    from_email: str,
    test_recipient: Optional[str] = None,
) -> dict:
    """Verify Resend API authentication, sender domain status, and optionally send a test email."""
    clean_key = (api_key or "").strip()
    clean_from = (from_email or "").strip()

    if not clean_key or is_placeholder_resend_value(clean_key):
        raise ValueError("Resend API key is missing or still set to a placeholder.")
    if not clean_from or is_placeholder_resend_value(clean_from):
        raise ValueError("Sender email (EMAIL_FROM) must be a valid email/domain, not a placeholder.")

    headers = {"Authorization": f"Bearer {clean_key}", "Content-Type": "application/json"}
    with httpx.Client(timeout=20) as client:
        dom_resp = client.get("https://api.resend.com/domains", headers=headers)
        if dom_resp.status_code >= 400:
            err_msg, _ = _extract_resend_error(dom_resp)
            raise RuntimeError(err_msg)
        domains_data = (dom_resp.json() or {}).get("data") or []

        addr_part = clean_from.split("<")[-1].rstrip(">").strip()
        sender_domain = addr_part.split("@")[-1].lower() if "@" in addr_part else ""
        verified_domains = [
            d.get("name", "").lower() for d in domains_data if d.get("status") == "verified"
        ]

        domain_warning = None
        if sender_domain and sender_domain != "resend.dev" and sender_domain not in verified_domains:
            domain_warning = (
                f"Sender domain '{sender_domain}' is not verified in Resend yet "
                f"(verified domains: {verified_domains or 'none'}). Resend will reject emails to external recipients until verified."
            )

        test_message_id = None
        if test_recipient:
            send_resp = client.post(
                "https://api.resend.com/emails",
                headers=headers,
                json={
                    "from": clean_from,
                    "to": [test_recipient],
                    "subject": "BrightInfoTech Exam Portal - Resend Connection Test",
                    "html": "<p>Resend transactional email configuration is working.</p>",
                },
            )
            if send_resp.status_code >= 400:
                err_msg, _ = _extract_resend_error(send_resp)
                raise RuntimeError(err_msg)
            test_message_id = (send_resp.json() or {}).get("id")

    return {
        "ok": True,
        "connected": True,
        "verified": domain_warning is None,
        "verified_domains": verified_domains,
        "domain_count": len(verified_domains),
        "warning": domain_warning,
        "test_message_id": test_message_id,
        "test_email_id": test_message_id,
    }


def render_exam_invitation_html(
    institute_name: str,
    student: Student,
    exam: Exam,
    exam_link: str,
    access_code: str,
    heading: str = "Examination Invitation",
    support_email: str = "support@brightinfotech.edu",
) -> str:
    instructions_html = (exam.instructions or "Ensure webcam access and fullscreen are enabled before starting.").replace("\n", "<br/>")
    total_q = (
        exam.mcq_count
        + exam.multiple_select_count
        + exam.output_count
        + exam.debugging_count
        + exam.coding_count
        + exam.conceptual_count
    )
    return f"""
    <div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 620px; margin: 0 auto; border: 1px solid #E2E8F0; border-radius: 12px; overflow: hidden;">
      <div style="background: #1E3A8A; color: #FFFFFF; padding: 24px 28px;">
        <h1 style="margin: 0; font-size: 20px;">{institute_name}</h1>
        <p style="margin: 4px 0 0; opacity: 0.9; font-size: 13px;">{heading}</p>
      </div>
      <div style="padding: 28px; color: #0F172A; line-height: 1.6;">
        <p>Dear <strong>{student.full_name}</strong> ({student.student_code}),</p>
        <p>You are invited to attend your online examination on the {institute_name} Examination Portal.</p>
        <div style="background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 8px; padding: 16px; margin: 18px 0;">
          <p style="margin: 4px 0;"><strong>Examination:</strong> {exam.title}</p>
          <p style="margin: 4px 0;"><strong>Subject:</strong> {exam.course_name}</p>
          <p style="margin: 4px 0;"><strong>Date:</strong> {exam.exam_date}</p>
          <p style="margin: 4px 0;"><strong>Start Time:</strong> {exam.start_time} – {exam.end_time}</p>
          <p style="margin: 4px 0;"><strong>Duration:</strong> {exam.duration_minutes} Minutes</p>
          <p style="margin: 4px 0;"><strong>Total Marks:</strong> {exam.total_marks} ({total_q} Questions)</p>
        </div>
        <div style="background: #EEF2FF; border: 1px dashed #4F46E5; border-radius: 8px; padding: 16px; text-align: center; margin: 18px 0;">
          <p style="margin: 0 0 6px; font-size: 12px; color: #3730A3; text-transform: uppercase; letter-spacing: 0.08em;">Your Unique Single-Use Exam Access Code</p>
          <p style="margin: 0; font-size: 24px; font-weight: 700; letter-spacing: 0.12em; color: #1E3A8A;">{access_code}</p>
        </div>
        <p style="text-align: center; margin: 22px 0;">
          <a href="{exam_link}" style="background: #4F46E5; color: #FFFFFF; padding: 12px 24px; border-radius: 8px; text-decoration: none; font-weight: 600; display: inline-block;">Open Examination Portal</a>
        </p>
        <p style="font-size: 13px; color: #475569;"><strong>Exam Instructions:</strong><br/>{instructions_html}</p>
        <p style="font-size: 12px; color: #64748B; margin-top: 24px;">
          Need help? Contact <a href="mailto:{support_email}">{support_email}</a>. Your personalized question set is generated when you click Start Exam.
        </p>
      </div>
    </div>
    """


def enqueue_exam_invitation(
    db: Session,
    exam: Exam,
    student: Student,
    access_code: str,
    institute_name: str = "BrightInfoTech",
    *,
    invitation_type: str = "invitation",
    force_resend: bool = False,
) -> Tuple[Optional[EmailOutbox], str]:
    """Transactionally enqueue an invitation email into persistent EmailOutbox + EmailLog."""
    settings = get_settings()
    inst = db.query(InstituteSettings).first()
    support_email = (inst.support_email if inst and inst.support_email else None) or settings.SUPPORT_EMAIL

    exam_link = f"{settings.FRONTEND_URL.rstrip('/')}/student/exams/{exam.id}"
    subject = (
        f"{institute_name} – Examination Reminder: {exam.title}"
        if invitation_type != "invitation"
        else f"{institute_name} – Examination Invitation: {exam.title}"
    )

    if not force_resend:
        existing_sent = (
            db.query(EmailLog)
            .filter(
                EmailLog.exam_id == exam.id,
                EmailLog.student_id == student.id,
                EmailLog.invitation_type == invitation_type,
                EmailLog.status.in_(["pending", "queued", "sending", "sent", "delivered"]),
            )
            .first()
        )
        if existing_sent:
            return None, existing_sent.status

    heading = "Examination Reminder" if invitation_type != "invitation" else "Examination Invitation"
    html_body = render_exam_invitation_html(
        institute_name,
        student,
        exam,
        exam_link,
        access_code,
        heading=heading,
        support_email=support_email,
    )

    log = EmailLog(
        exam_id=exam.id,
        student_id=student.id,
        recipient_email=student.email,
        subject=subject,
        invitation_type=invitation_type,
        status="queued",
    )
    db.add(log)
    db.flush()

    outbox = EmailOutbox(
        exam_id=exam.id,
        student_id=student.id,
        email_log_id=log.id,
        recipient_email=student.email,
        subject=subject,
        html_body=html_body,
        invitation_type=invitation_type,
        status="queued",
        attempts=0,
        max_attempts=3,
        next_retry_at=datetime.now(timezone.utc),
    )
    db.add(outbox)
    db.flush()
    log.outbox_id = outbox.id
    db.commit()
    db.refresh(outbox)
    return outbox, "queued"


def _dispatch_outbox_item(db: Session, outbox: EmailOutbox) -> Tuple[str, Optional[str]]:
    """Send a single EmailOutbox job through Resend and update EmailLog & retry state."""
    log = db.query(EmailLog).filter(EmailLog.id == outbox.email_log_id).first() if outbox.email_log_id else None
    api_key, from_email, ready = resolve_resend_config(db)

    if not ready:
        err_msg = (
            "Resend API key or verified sender email is not configured (placeholder values rejected). "
            "Configure Resend in Admin Settings or use manual code distribution."
        )
        outbox.status = "skipped_no_credentials"
        outbox.last_error = err_msg
        outbox.html_body = "[SKIPPED_NO_CREDENTIALS]"
        outbox.locked_at = None
        if log:
            log.status = "skipped_no_credentials"
            log.error_message = err_msg
        db.commit()
        return "skipped_no_credentials", err_msg

    now = datetime.now(timezone.utc)
    outbox.status = "sending"
    outbox.locked_at = now
    outbox.attempts = (outbox.attempts or 0) + 1
    if log:
        log.status = "sending"
        log.retry_count = max(0, outbox.attempts - 1)
    db.commit()

    try:
        with httpx.Client(timeout=20) as client:
            resp = client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": from_email,
                    "to": [outbox.recipient_email],
                    "subject": outbox.subject,
                    "html": outbox.html_body,
                },
            )
            if resp.status_code >= 400:
                detail, resp_json = _extract_resend_error(resp)
                outbox.provider_response = resp_json
                raise RuntimeError(detail)
            data = resp.json()

        msg_id = data.get("id")
        outbox.status = "sent"
        outbox.provider_message_id = msg_id
        outbox.provider_response = data if isinstance(data, dict) else {"id": msg_id}
        outbox.last_error = None
        outbox.locked_at = None
        # Clear sensitive email body after accepted dispatch so access code isn't retained at rest
        outbox.html_body = "[DISPATCHED]"
        if log:
            log.status = "sent"
            log.provider_message_id = msg_id
            log.provider_event = "email.sent"
            log.provider_response = outbox.provider_response
            log.error_message = None
        db.commit()
        return "sent", None
    except Exception as exc:
        err_str = str(exc).replace(api_key, "[REDACTED]")
        logger.error("Resend invitation failed for %s: %s", outbox.recipient_email, err_str)
        outbox.status = "failed"
        outbox.last_error = err_str
        outbox.locked_at = None
        if outbox.attempts < (outbox.max_attempts or 3):
            outbox.next_retry_at = datetime.now(timezone.utc) + timedelta(seconds=20 * outbox.attempts)
        if log:
            log.status = "failed"
            log.error_message = err_str
            log.provider_response = outbox.provider_response or {"error": err_str}
            log.retry_count = max(0, outbox.attempts - 1)
        db.commit()
        return "failed", err_str


def process_email_outbox_batch(db: Session, limit: int = 25) -> Dict[str, int]:
    """Process pending/queued/retryable EmailOutbox records cleanly."""
    now = datetime.now(timezone.utc)
    jobs = (
        db.query(EmailOutbox)
        .filter(
            (EmailOutbox.status.in_(["pending", "queued"]))
            | ((EmailOutbox.status == "failed") & (EmailOutbox.attempts < EmailOutbox.max_attempts) & (EmailOutbox.next_retry_at <= now))
        )
        .order_by(EmailOutbox.created_at.asc())
        .limit(limit)
        .all()
    )
    stats = {"processed": 0, "sent": 0, "failed": 0, "skipped": 0}
    for job in jobs:
        st, _ = _dispatch_outbox_item(db, job)
        stats["processed"] += 1
        if st == "sent":
            stats["sent"] += 1
        elif st == "skipped_no_credentials":
            stats["skipped"] += 1
        else:
            stats["failed"] += 1
    return stats


def send_exam_invitation(
    db: Session,
    exam: Exam,
    student: Student,
    access_code: str,
    institute_name: str = "BrightInfoTech",
    *,
    invitation_type: str = "invitation",
    force_resend: bool = False,
) -> Tuple[str, Optional[str]]:
    """Enqueue and dispatch an exam invitation/reminder email via Resend outbox."""
    outbox, initial_status = enqueue_exam_invitation(
        db,
        exam,
        student,
        access_code,
        institute_name=institute_name,
        invitation_type=invitation_type,
        force_resend=force_resend,
    )
    if outbox is None:
        return initial_status, None
    return _dispatch_outbox_item(db, outbox)


def sync_resend_email_status(db: Session, email_log: EmailLog) -> EmailLog:
    """Poll Resend GET /emails/{id} to confirm actual delivery status."""
    if not email_log.provider_message_id:
        return email_log
    api_key, _, ready = resolve_resend_config(db)
    if not ready and not api_key:
        return email_log
    try:
        with httpx.Client(timeout=15) as client:
            resp = client.get(
                f"https://api.resend.com/emails/{email_log.provider_message_id}",
                headers={"Authorization": f"Bearer {api_key}"},
            )
            if resp.status_code == 200:
                data = resp.json() or {}
                last_ev = (data.get("last_event") or "").lower()
                email_log.provider_event = last_ev or email_log.provider_event
                email_log.provider_response = data
                if last_ev == "delivered":
                    email_log.status = "delivered"
                    email_log.delivered_at = email_log.delivered_at or datetime.now(timezone.utc)
                elif last_ev in ("bounced", "complained", "delivery_delayed", "failed"):
                    email_log.status = "bounced" if "bounced" in last_ev else "failed"
                    email_log.error_message = f"Resend status: {last_ev}"
                db.commit()
                db.refresh(email_log)
    except Exception as exc:
        logger.warning("Could not sync Resend status for %s: %s", email_log.provider_message_id, exc)
    return email_log


def verify_resend_webhook_signature(
    raw_body: bytes,
    headers: Dict[str, str],
    secret: str,
) -> bool:
    """Verify Svix-compatible Resend webhook HMAC-SHA256 signature if secret is configured."""
    clean_secret = (secret or "").strip()
    if not clean_secret:
        return True
    svix_id = headers.get("svix-id") or headers.get("Svix-Id") or ""
    svix_ts = headers.get("svix-timestamp") or headers.get("Svix-Timestamp") or ""
    svix_sig = headers.get("svix-signature") or headers.get("Svix-Signature") or ""
    if not (svix_id and svix_ts and svix_sig):
        return False

    secret_b64 = clean_secret.split("_", 1)[1] if clean_secret.startswith("whsec_") else clean_secret
    try:
        key_bytes = base64.b64decode(secret_b64)
    except Exception:
        key_bytes = clean_secret.encode("utf-8")

    signed_content = f"{svix_id}.{svix_ts}.{raw_body.decode('utf-8', errors='replace')}".encode("utf-8")
    expected_b64 = base64.b64encode(hmac.new(key_bytes, signed_content, hashlib.sha256).digest()).decode("ascii")

    for token in svix_sig.split():
        parts = token.split(",", 1)
        sig_val = parts[1] if len(parts) == 2 else parts[0]
        if hmac.compare_digest(sig_val, expected_b64):
            return True
    return False
