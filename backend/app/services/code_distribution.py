"""Idempotent cryptographic exam access code service, Excel workbook generator, and Student Instructions PDF."""

from datetime import datetime, timedelta, timezone
from io import BytesIO
import re
import threading
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape as xml_escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.models import (
    Batch,
    Exam,
    ExamAccessCode,
    ExamAssignment,
    ExamAttempt,
    SecurityAuditLog,
    Student,
)
from app.security.auth import generate_access_code, hash_access_code
from app.security.crypto import decrypt_secret, encrypt_secret

_exam_code_locks: Dict[str, threading.Lock] = {}
_exam_code_locks_guard = threading.Lock()


def _get_exam_code_lock(exam_id: str) -> threading.Lock:
    with _exam_code_locks_guard:
        if exam_id not in _exam_code_locks:
            _exam_code_locks[exam_id] = threading.Lock()
        return _exam_code_locks[exam_id]


def sanitize_exam_filename(title: str) -> str:
    """Return safe filesystem token preserving alphanumeric characters and underscores."""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", (title or "Exam").strip()).strip("_")
    return cleaned[:60] or "Exam"


def _compute_code_expiry(exam: Exam) -> datetime:
    start_dt = datetime.combine(exam.exam_date, exam.start_time, tzinfo=timezone.utc)
    end_dt = datetime.combine(exam.exam_date, exam.end_time, tzinfo=timezone.utc)
    if end_dt <= start_dt:
        end_dt += timedelta(days=1)
    return end_dt + timedelta(hours=2)


def _student_batch_info(exam: Exam, student: Student, exam_batch: Batch | None) -> tuple[str | None, str]:
    if exam_batch is not None:
        return exam_batch.id, exam_batch.name
    for link in student.batch_links or []:
        if link.batch is not None:
            return link.batch.id, link.batch.name
    return exam.batch_id, "Individual Assignment"


def ensure_exam_access_codes(
    db: Session,
    exam: Exam,
    *,
    student_ids: Optional[List[str]] = None,
    force_regenerate: bool = False,
    actor_id: Optional[str] = None,
    actor_email: Optional[str] = None,
) -> Dict[str, Any]:
    """Ensure every eligible assigned student has a unique access code for `exam`.

    - Strictly idempotent when `force_regenerate=False`: existing active, used, or revoked
      codes are preserved and never overwritten when re-publishing or reopening an exam.
    - Enforces collision-free generation using both DB unique constraints and in-exam
      plaintext/hash tracking under a per-exam lock.
    """
    lock = _get_exam_code_lock(exam.id)
    with lock:
        assignments = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).all()
        target_sids = [a.student_id for a in assignments]
        if student_ids:
            wanted = set(student_ids)
            target_sids = [sid for sid in target_sids if sid in wanted]

        if not target_sids:
            return {
                "exam_id": exam.id,
                "total_eligible": 0,
                "newly_generated": 0,
                "reused_existing": 0,
                "regenerated": 0,
                "results": [],
            }

        exam_batch = db.query(Batch).filter(Batch.id == exam.batch_id).first() if exam.batch_id else None
        existing_rows = db.query(ExamAccessCode).filter(ExamAccessCode.exam_id == exam.id).all()
        existing_by_student: Dict[str, ExamAccessCode] = {r.student_id: r for r in existing_rows}

        used_hashes: set[str] = {r.code_hash for r in existing_rows}
        used_raw_codes: set[str] = set()
        for r in existing_rows:
            if r.code_encrypted:
                dec = decrypt_secret(r.code_encrypted)
                if dec:
                    used_raw_codes.add(dec.strip().upper())

        now_utc = datetime.now(timezone.utc)
        expires_at = _compute_code_expiry(exam)

        newly_generated = 0
        reused_existing = 0
        regenerated = 0
        results: List[Dict[str, Any]] = []

        for sid in target_sids:
            student = db.query(Student).filter(Student.id == sid, Student.is_active.is_(True)).first()
            if not student:
                continue

            batch_id, batch_name = _student_batch_info(exam, student, exam_batch)
            existing = existing_by_student.get(sid)

            # Reuse existing code whenever not explicitly forcing regeneration
            if existing is not None and not force_regenerate:
                reused_existing += 1
                raw_existing = decrypt_secret(existing.code_encrypted) if existing.code_encrypted else ""
                results.append({
                    "student_id": student.id,
                    "student_name": student.full_name,
                    "student_code": student.student_code,
                    "email": student.email,
                    "batch_id": existing.batch_id or batch_id,
                    "batch_name": batch_name,
                    "access_code": "(already used)" if existing.is_used else (raw_existing or "(issued)"),
                    "status": "used" if existing.is_used else ("revoked" if not existing.is_active else "active"),
                    "action": "reused",
                })
                continue

            if existing is not None and existing.is_used:
                reused_existing += 1
                results.append({
                    "student_id": student.id,
                    "student_name": student.full_name,
                    "student_code": student.student_code,
                    "email": student.email,
                    "batch_id": existing.batch_id or batch_id,
                    "batch_name": batch_name,
                    "access_code": "(already used)",
                    "status": "used",
                    "action": "skipped_already_used",
                })
                continue

            # Generate cryptographically unique code for this student with DB collision handling
            created_raw: Optional[str] = None
            for _attempt in range(12):
                candidate_raw = generate_access_code("BT")
                if candidate_raw in used_raw_codes:
                    continue
                candidate_hash = hash_access_code(candidate_raw, exam.id, student.id)
                if candidate_hash in used_hashes:
                    continue

                enc = encrypt_secret(candidate_raw)
                try:
                    if existing is not None:
                        existing.code_hash = candidate_hash
                        existing.code_encrypted = enc
                        existing.batch_id = batch_id
                        existing.is_active = True
                        existing.revoked_at = None
                        existing.failed_attempts = 0
                        existing.locked_until = None
                        existing.is_used = False
                        existing.used_at = None
                        existing.expires_at = expires_at
                        existing.issued_at = now_utc
                        db.flush()
                    else:
                        rec = ExamAccessCode(
                            exam_id=exam.id,
                            student_id=student.id,
                            batch_id=batch_id,
                            code_hash=candidate_hash,
                            code_encrypted=enc,
                            expires_at=expires_at,
                            is_active=True,
                            failed_attempts=0,
                            issued_at=now_utc,
                            created_at=now_utc,
                        )
                        db.add(rec)
                        db.flush()
                        existing_by_student[student.id] = rec
                    db.commit()
                    used_hashes.add(candidate_hash)
                    used_raw_codes.add(candidate_raw)
                    created_raw = candidate_raw
                    break
                except IntegrityError:
                    db.rollback()
                    existing = (
                        db.query(ExamAccessCode)
                        .filter(ExamAccessCode.exam_id == exam.id, ExamAccessCode.student_id == student.id)
                        .first()
                    )

            if not created_raw:
                raise RuntimeError("Failed to generate collision-free examination access code.")

            if existing is not None and force_regenerate:
                regenerated += 1
                action = "regenerated"
                db.add(
                    SecurityAuditLog(
                        actor_role="admin",
                        actor_id=actor_id,
                        actor_identifier=actor_email,
                        event_type="code_regenerated",
                        exam_id=exam.id,
                        details={"student_id": student.id, "method": "excel_distribution"},
                    )
                )
                db.commit()
            else:
                newly_generated += 1
                action = "generated"

            results.append({
                "student_id": student.id,
                "student_name": student.full_name,
                "student_code": student.student_code,
                "email": student.email,
                "batch_id": batch_id,
                "batch_name": batch_name,
                "access_code": created_raw,
                "status": "active",
                "action": action,
            })

        return {
            "exam_id": exam.id,
            "total_eligible": len(results),
            "newly_generated": newly_generated,
            "reused_existing": reused_existing,
            "regenerated": regenerated,
            "results": results,
        }


def get_exam_access_codes_summary(db: Session, exam: Exam) -> Dict[str, Any]:
    """Read-only summary and student-level access code table for Admin management & Excel export."""
    assignments = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).all()
    exam_batch = db.query(Batch).filter(Batch.id == exam.batch_id).first() if exam.batch_id else None
    now_utc = datetime.now(timezone.utc)

    rows: List[Dict[str, Any]] = []
    counts = {
        "total_eligible": 0,
        "total_generated": 0,
        "not_started": 0,
        "started": 0,
        "completed": 0,
        "revoked": 0,
    }

    eligible_students: List[Student] = []
    for a in assignments:
        st = db.query(Student).filter(Student.id == a.student_id, Student.is_active.is_(True)).first()
        if st:
            eligible_students.append(st)

    eligible_students.sort(key=lambda s: ((s.full_name or "").lower(), s.student_code or ""))

    for idx, student in enumerate(eligible_students, start=1):
        counts["total_eligible"] += 1
        batch_id, batch_name = _student_batch_info(exam, student, exam_batch)

        code_rec = (
            db.query(ExamAccessCode)
            .filter(ExamAccessCode.exam_id == exam.id, ExamAccessCode.student_id == student.id)
            .first()
        )
        attempt = (
            db.query(ExamAttempt)
            .filter(ExamAttempt.exam_id == exam.id, ExamAttempt.student_id == student.id)
            .order_by(ExamAttempt.attempt_number.desc())
            .first()
        )

        if code_rec is not None:
            counts["total_generated"] += 1

        # Determine unified Exam Status for Excel & Admin UI
        if attempt and attempt.status in ("submitted", "auto_submitted"):
            counts["completed"] += 1
            exam_status_label = "Completed"
            attempt_status = attempt.status
        elif attempt and attempt.status == "in_progress":
            counts["started"] += 1
            exam_status_label = "Started"
            attempt_status = "in_progress"
        elif code_rec and not code_rec.is_active:
            counts["revoked"] += 1
            exam_status_label = "Revoked"
            attempt_status = attempt.status if attempt else "revoked"
        else:
            counts["not_started"] += 1
            if code_rec is None:
                exam_status_label = "Code Not Issued"
            else:
                exp = code_rec.expires_at
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
                exam_status_label = "Expired" if now_utc > exp and not code_rec.is_used else "Not Started"
            attempt_status = "not_started"

        if code_rec is None:
            code_status = "not_issued"
            decrypted_code = ""
        elif code_rec.is_used:
            code_status = "used"
            decrypted_code = decrypt_secret(code_rec.code_encrypted) or "(Used)"
        elif not code_rec.is_active:
            code_status = "revoked"
            decrypted_code = decrypt_secret(code_rec.code_encrypted) or "(Revoked)"
        else:
            exp = code_rec.expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            code_status = "expired" if now_utc > exp else "active"
            decrypted_code = decrypt_secret(code_rec.code_encrypted) or "(Legacy hashed - regenerate)"

        rows.append({
            "sr_no": idx,
            "student_id": student.id,
            "student_name": student.full_name,
            "student_code": student.student_code,
            "student_email": student.email,
            "batch_id": (code_rec.batch_id if code_rec and code_rec.batch_id else batch_id),
            "batch_name": batch_name,
            "exam_name": exam.title,
            "exam_date": str(exam.exam_date),
            "access_code": decrypted_code,
            "code_status": code_status,
            "attempt_status": attempt_status,
            "exam_status_label": exam_status_label,
            "is_active": bool(code_rec and code_rec.is_active),
            "is_used": bool(code_rec and code_rec.is_used),
            "issued_at": code_rec.issued_at if code_rec else None,
            "used_at": code_rec.used_at if code_rec else None,
            "revoked_at": code_rec.revoked_at if code_rec else None,
            "created_at": code_rec.created_at if code_rec else None,
        })

    return {
        "exam_id": exam.id,
        "exam_title": exam.title,
        "exam_date": str(exam.exam_date),
        "start_time": str(exam.start_time)[:5],
        "end_time": str(exam.end_time)[:5],
        "exam_status": exam.status,
        **counts,
        "codes": rows,
    }


def build_student_codes_excel(
    db: Session,
    exam: Exam,
    *,
    institute_name: str = "BrightInfoTech",
    portal_url: Optional[str] = None,
) -> bytes:
    """Build a professionally formatted .xlsx workbook with student codes + instructions sheet.

    Strictly read-only: NEVER generates or modifies existing access codes on download.
    """
    summary = get_exam_access_codes_summary(db, exam)
    rows = summary["codes"]
    if summary["total_generated"] == 0:
        raise ValueError("No access codes have been generated for this exam yet. Publish or click Generate Codes first.")

    base_url = (portal_url or get_settings().FRONTEND_URL or "http://localhost:5173").rstrip("/")
    login_url = f"{base_url}/login"

    wb = Workbook()
    ws = wb.active
    ws.title = "Student Exam Codes"

    navy_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    indigo_fill = PatternFill(start_color="EEF2FF", end_color="EEF2FF", fill_type="solid")
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    code_fill = PatternFill(start_color="F0FDF4", end_color="F0FDF4", fill_type="solid")
    thin_side = Side(style="thin", color="CBD5E1")
    cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    # Branding & exam metadata banner (Rows 1-3)
    ws.merge_cells("A1:I1")
    ws["A1"] = f"{institute_name} — Student Examination Access Codes"
    ws["A1"].font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    ws["A1"].fill = navy_fill
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:I2")
    ws["A2"] = (
        f"Exam: {exam.title}  |  Subject: {exam.course_name}  |  "
        f"Date: {exam.exam_date} ({str(exam.start_time)[:5]}–{str(exam.end_time)[:5]})  |  "
        f"Portal: {login_url}"
    )
    ws["A2"].font = Font(name="Calibri", size=10, bold=True, color="1E3A8A")
    ws["A2"].fill = indigo_fill
    ws["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 22

    ws.merge_cells("A3:I3")
    ws["A3"] = (
        "Student Instructions: 1) Find your name below  2) Copy your Unique Exam Code  "
        f"3) Open {login_url}  4) Sign in & verify exam details  5) Enter your unique code  6) Start Exam."
    )
    ws["A3"].font = Font(name="Calibri", size=9, italic=True, color="334155")
    ws["A3"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[3].height = 20
    ws.row_dimensions[4].height = 8

    # Header row (Row 5)
    headers = [
        "Sr. No.",
        "Student Name",
        "Student Registration ID",
        "Student Email",
        "Batch Name",
        "Exam Name",
        "Exam Date",
        "Unique Exam Code",
        "Exam Status",
    ]
    ws.append([])  # row 4
    ws.append(headers)  # row 5
    ws.row_dimensions[5].height = 24
    for col_idx in range(1, 10):
        cell = ws.cell(row=5, column=col_idx)
        cell.fill = navy_fill
        cell.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center" if col_idx in (1, 7, 8, 9) else "left", vertical="center")
        cell.border = cell_border

    for r in rows:
        ws.append([
            r["sr_no"],
            r["student_name"],
            r["student_code"],
            r["student_email"],
            r["batch_name"],
            r["exam_name"],
            r["exam_date"],
            r["access_code"],
            r["exam_status_label"],
        ])
        row_num = ws.max_row
        ws.row_dimensions[row_num].height = 20
        is_alt = (row_num % 2) == 0
        for col_idx in range(1, 10):
            c = ws.cell(row=row_num, column=col_idx)
            c.border = cell_border
            c.alignment = Alignment(
                horizontal="center" if col_idx in (1, 7, 8, 9) else "left",
                vertical="center",
            )
            if col_idx == 8:
                c.font = Font(name="Consolas", size=10, bold=True, color="065F46" if r["is_active"] else "9F1239")
                if r["is_active"] and not r["is_used"]:
                    c.fill = code_fill
            else:
                c.font = Font(name="Calibri", size=10, color="0F172A")
                if is_alt:
                    c.fill = zebra_fill

    last_row = max(5, ws.max_row)
    ws.freeze_panes = "A6"
    ws.auto_filter.ref = f"A5:I{last_row}"

    col_widths = {
        1: 9,
        2: 24,
        3: 24,
        4: 28,
        5: 22,
        6: 28,
        7: 14,
        8: 20,
        9: 16,
    }
    for col_idx, width in col_widths.items():
        col_letter = ws.cell(row=5, column=col_idx).column_letter
        max_data_len = max((len(str(ws.cell(row=rn, column=col_idx).value or "")) for rn in range(5, last_row + 1)), default=width)
        ws.column_dimensions[col_letter].width = max(width, min(max_data_len + 4, 42))

    # Sheet 2: Detailed Student Instructions
    ws2 = wb.create_sheet(title="Student Instructions")
    ws2.merge_cells("A1:B1")
    ws2["A1"] = f"{institute_name} — Student Examination Instructions"
    ws2["A1"].font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    ws2["A1"].fill = navy_fill
    ws2["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws2.row_dimensions[1].height = 26

    details_rows = [
        ("Exam Name", exam.title),
        ("Subject / Course", exam.course_name),
        ("Exam Date", str(exam.exam_date)),
        ("Availability Window", f"{str(exam.start_time)[:5]} - {str(exam.end_time)[:5]}"),
        ("Duration", f"{exam.duration_minutes} Minutes"),
        ("Total Marks", str(exam.total_marks)),
        ("Exam Portal URL", login_url),
        ("Step 1", "Find your name in the 'Student Exam Codes' sheet."),
        ("Step 2", "Copy your assigned unique exam code (format: BT-XXXX-XXXX)."),
        ("Step 3", f"Open the examination portal link: {login_url}"),
        ("Step 4", "Sign in and enter your unique exam code on the pre-exam check page."),
        ("Step 5", "Verify the exam details, camera preview (video only), and fullscreen requirement."),
        ("Step 6", "Click Start Examination Now to begin."),
        ("Important Instructions", exam.instructions or "Do not switch tabs, exit fullscreen, copy/paste, or share your code."),
    ]
    for label, val in details_rows:
        ws2.append([label, val])
        rn = ws2.max_row
        ws2.cell(row=rn, column=1).font = Font(name="Calibri", size=10, bold=True, color="1E3A8A")
        ws2.cell(row=rn, column=1).border = cell_border
        ws2.cell(row=rn, column=2).font = Font(name="Calibri", size=10, color="0F172A")
        ws2.cell(row=rn, column=2).alignment = Alignment(wrap_text=True, vertical="top")
        ws2.cell(row=rn, column=2).border = cell_border
    ws2.column_dimensions["A"].width = 26
    ws2.column_dimensions["B"].width = 80

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def build_student_instructions_pdf(
    exam: Exam,
    *,
    institute_name: str = "BrightInfoTech",
    portal_url: Optional[str] = None,
) -> bytes:
    """Generate a clean downloadable Student Instructions PDF for WhatsApp/batch sharing."""
    base_url = (portal_url or get_settings().FRONTEND_URL or "http://localhost:5173").rstrip("/")
    login_url = f"{base_url}/login"

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"<b>{xml_escape(institute_name)} — Student Examination Instructions</b>", styles["Title"]))
    elements.append(Spacer(1, 10))

    meta = [
        ["Exam Name:", exam.title],
        ["Subject / Course:", exam.course_name],
        ["Exam Date & Time:", f"{exam.exam_date} ({str(exam.start_time)[:5]} - {str(exam.end_time)[:5]})"],
        ["Duration:", f"{exam.duration_minutes} Minutes"],
        ["Total Marks:", f"{exam.total_marks} (Passing: {exam.passing_percentage}%)"],
        ["Exam Portal URL:", login_url],
    ]
    t = Table(meta, colWidths=[140, 360])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2FF")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 7),
    ]))
    elements.append(t)
    elements.append(Spacer(1, 16))

    elements.append(Paragraph("<b>How to Start Your Examination</b>", styles["Heading2"]))
    steps = [
        "1. Find your name in the Excel sheet shared by your administrator.",
        "2. Copy your assigned unique exam code (each code is linked strictly to your student account).",
        f"3. Open the examination portal link: {login_url}",
        "4. Sign in with your student credentials and enter your unique exam code.",
        "5. Verify the exam details, camera preview (video only, no microphone), and fullscreen prompt.",
        "6. Click Start Examination Now to begin.",
    ]
    for s in steps:
        elements.append(Paragraph(xml_escape(s), styles["Normal"]))
        elements.append(Spacer(1, 5))

    elements.append(Spacer(1, 12))
    elements.append(Paragraph("<b>Important Examination Rules</b>", styles["Heading2"]))
    rules_text = exam.instructions or (
        "1. Your unique exam code is single-use and valid only for your account.\n"
        "2. Fullscreen mode and webcam preview (video only) must remain active during the exam.\n"
        "3. Switching tabs, exiting fullscreen, or attempting to copy/print content is recorded."
    )
    for line in rules_text.splitlines():
        if line.strip():
            elements.append(Paragraph(xml_escape(line.strip()), styles["Normal"]))
            elements.append(Spacer(1, 4))

    doc.build(elements)
    return buf.getvalue()
