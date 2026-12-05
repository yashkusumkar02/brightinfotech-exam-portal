"""AI-assisted proctoring risk analyzer, chronological timeline builder, and Exam/Proctoring Excel & PDF reports."""

from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape as xml_escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.models.models import (
    Batch,
    Exam,
    ExamAssignment,
    ExamAttempt,
    ExamMonitoringEvent,
    ExamQuestionAllocation,
    ProctoringEvidence,
    ResultReport,
    Student,
    StudentAnswer,
)

EVENT_LABELS = {
    "camera_started": "Camera monitoring started",
    "camera_stopped": "Camera stream interrupted",
    "camera_denied": "Camera permission denied",
    "camera_obstructed": "Camera obstructed or covered",
    "camera_restored": "Camera access restored",
    "microphone_denied": "Microphone permission denied",
    "face_detected": "Face detected",
    "face_restored": "Face detection restored",
    "face_missing": "Face not detected",
    "prolonged_face_absence": "Prolonged face absence detected",
    "face_off_center": "Face off-center or partially out of frame",
    "multiple_faces": "Multiple faces detected",
    "scene_change": "Significant scene change detected",
    "low_light": "Low camera lighting detected",
    "excessive_darkness": "Excessive camera darkness detected",
    "overexposure": "Camera overexposure detected",
    "lighting_ok": "Camera lighting normalized",
    "tab_switch": "Tab switching detected",
    "visibility_hidden": "Tab switching / hidden page detected",
    "window_blur": "Window focus lost / external app opened",
    "fullscreen_exit": "Exited full-screen mode",
    "fullscreen_entered": "Entered full-screen mode",
    "copy_attempt": "Copy attempt blocked",
    "paste_attempt": "Paste attempt logged",
    "cut_attempt": "Cut attempt logged",
    "print_attempt": "Print attempt blocked",
    "screenshot_shortcut_attempt": "Capture/PrintScreen shortcut pressed in browser",
    "page_navigation": "Attempted page navigation / unload",
    "context_menu": "Context menu blocked",
    "multiple_session_detected": "Concurrent or stale session detected",
}


def _fmt_time(dt: datetime | None) -> str:
    if not dt:
        return "—"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%I:%M %p UTC")


def analyze_attempt_proctoring(
    exam: Exam,
    attempt: Optional[ExamAttempt],
    events: List[ExamMonitoringEvent],
    *,
    evidence_count: int = 0,
) -> Dict[str, Any]:
    """Evaluate recorded events into an advisory AI proctoring risk score, level, and timeline."""
    ordered = sorted(events, key=lambda e: e.occurred_at or datetime.now(timezone.utc))

    face_detected_count = 0
    no_face_count = 0
    prolonged_no_face_count = 0
    multiple_faces_count = 0
    tab_switch_count = 0
    fullscreen_exit_count = 0
    camera_interruption_count = 0
    clipboard_nav_count = 0
    scene_change_count = 0
    multi_session_count = 0

    timeline: List[Dict[str, Any]] = []
    if attempt and attempt.started_at:
        timeline.append({
            "event_type": "exam_started",
            "label": "Examination started",
            "occurred_at": attempt.started_at,
            "time_display": _fmt_time(attempt.started_at),
            "duration_seconds": 0,
            "details": {},
        })

    for ev in ordered:
        et = ev.event_type
        if et in ("face_detected", "face_restored"):
            face_detected_count += 1
        elif et == "face_missing":
            no_face_count += 1
        elif et == "prolonged_face_absence":
            prolonged_no_face_count += 1
            no_face_count += 1
        elif et == "face_off_center":
            no_face_count += 1
        elif et == "multiple_faces":
            multiple_faces_count += 1
        elif et in ("tab_switch", "visibility_hidden", "window_blur"):
            tab_switch_count += 1
        elif et == "fullscreen_exit":
            fullscreen_exit_count += 1
        elif et in ("camera_stopped", "camera_denied", "camera_obstructed"):
            camera_interruption_count += 1
        elif et == "scene_change":
            scene_change_count += 1
        elif et == "multiple_session_detected":
            multi_session_count += 1
        elif et in ("copy_attempt", "paste_attempt", "cut_attempt", "print_attempt", "screenshot_shortcut_attempt", "page_navigation", "context_menu"):
            clipboard_nav_count += 1

        timeline.append({
            "event_type": et,
            "label": EVENT_LABELS.get(et, et.replace("_", " ").title()),
            "occurred_at": ev.occurred_at,
            "timestamp": ev.occurred_at.isoformat() if ev.occurred_at else None,
            "time_display": _fmt_time(ev.occurred_at),
            "duration_seconds": int(getattr(ev, "duration_seconds", 0) or 0),
            "details": ev.details or {},
        })

    if attempt and attempt.submitted_at:
        timeline.append({
            "event_type": "exam_completed",
            "label": "Examination auto-submitted" if attempt.status == "auto_submitted" else "Examination completed",
            "occurred_at": attempt.submitted_at,
            "time_display": _fmt_time(attempt.submitted_at),
            "duration_seconds": 0,
            "details": {},
        })

    # Respect exam proctoring flags and mitigate single-event false positives
    score = 0
    if getattr(exam, "detect_multiple_faces", True) and multiple_faces_count > 0:
        score += 18 if multiple_faces_count == 1 else min(45, multiple_faces_count * 20)
    if getattr(exam, "detect_no_face", True):
        if prolonged_no_face_count > 0:
            score += min(30, prolonged_no_face_count * 15)
        elif no_face_count > 1:
            score += min(24, (no_face_count - 1) * 8)
    if getattr(exam, "monitor_tab_switch", True) and tab_switch_count > 1:
        score += min(28, (tab_switch_count - 1) * 7)
    elif getattr(exam, "monitor_tab_switch", True) and tab_switch_count == 1:
        score += 5
    if getattr(exam, "require_fullscreen", True) and fullscreen_exit_count > 0:
        score += min(25, fullscreen_exit_count * 9)
    if getattr(exam, "require_camera_proctoring", True) and camera_interruption_count > 0:
        score += min(30, camera_interruption_count * 12)
    if multi_session_count > 0:
        score += min(40, multi_session_count * 25)
    if scene_change_count > 1:
        score += min(15, (scene_change_count - 1) * 6)
    if clipboard_nav_count > 1:
        score += min(20, (clipboard_nav_count - 1) * 5)

    risk_score = min(100, int(score))
    if risk_score >= 60:
        risk_level = "High Risk"
    elif risk_score >= 25:
        risk_level = "Medium Risk"
    else:
        risk_level = "Low Risk"

    suspicious_total = (
        no_face_count
        + multiple_faces_count
        + tab_switch_count
        + fullscreen_exit_count
        + camera_interruption_count
        + multi_session_count
        + clipboard_nav_count
        + scene_change_count
    )

    cam_perm = "Not Started"
    cam_mon = "Inactive"
    if attempt:
        cam_perm = "Granted (Video Only)" if attempt.camera_consent_given else "Not Granted"
        if getattr(exam, "require_microphone", False) and attempt.camera_consent_given:
            cam_perm = "Granted (Video + Mic)"
        cam_mon = attempt.camera_status or "active"

    return {
        "camera_permission_status": cam_perm,
        "camera_monitoring_status": cam_mon,
        "camera_status": attempt.camera_status if attempt else "not_started",
        "face_detection_events": face_detected_count,
        "no_face_events": no_face_count,
        "multiple_face_events": multiple_faces_count,
        "tab_switch_events": tab_switch_count,
        "fullscreen_exit_events": fullscreen_exit_count,
        "camera_interruption_events": camera_interruption_count,
        "clipboard_nav_events": clipboard_nav_count,
        "scene_change_events": scene_change_count,
        "total_suspicious_events": suspicious_total,
        "warning_count": int(attempt.warning_count or 0) if attempt else 0,
        "warning_threshold": int(getattr(exam, "warning_threshold", 5) or 5),
        "flagged_for_review": bool(attempt.flagged_for_review) if attempt else False,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "advisory_note": "AI-assisted indicator only. False positives may occur; human administrator review is required for final decisions.",
        "evidence_count": evidence_count,
        "timeline": timeline,
    }


def build_full_exam_report(db: Session, exam: Exam) -> Dict[str, Any]:
    """Build complete Examination Performance + AI Proctoring Report for `exam`."""
    assignments = db.query(ExamAssignment).filter(ExamAssignment.exam_id == exam.id).all()
    exam_batch = db.query(Batch).filter(Batch.id == exam.batch_id).first() if exam.batch_id else None

    total_q_configured = (
        exam.mcq_count
        + exam.multiple_select_count
        + exam.output_count
        + exam.debugging_count
        + exam.coding_count
        + exam.conceptual_count
    )

    student_reports: List[Dict[str, Any]] = []
    started_count = 0
    completed_count = 0
    not_attempted_count = 0
    disqualified_count = 0
    completed_scores: List[float] = []
    completed_times: List[int] = []

    for a in assignments:
        student = db.query(Student).filter(Student.id == a.student_id).first()
        if not student:
            continue
        batch_name = exam_batch.name if exam_batch else ", ".join(
            link.batch.name for link in (student.batch_links or []) if link.batch is not None
        ) or "Individual"

        attempt = (
            db.query(ExamAttempt)
            .filter(ExamAttempt.exam_id == exam.id, ExamAttempt.student_id == student.id)
            .order_by(ExamAttempt.attempt_number.desc())
            .first()
        )
        rep = db.query(ResultReport).filter(ResultReport.attempt_id == attempt.id).first() if attempt else None

        events = (
            db.query(ExamMonitoringEvent)
            .filter(ExamMonitoringEvent.attempt_id == attempt.id)
            .order_by(ExamMonitoringEvent.occurred_at.asc())
            .all()
            if attempt
            else []
        )
        ev_count = (
            db.query(ProctoringEvidence)
            .filter(ProctoringEvidence.attempt_id == attempt.id)
            .count()
            if attempt
            else 0
        )

        if attempt is None:
            not_attempted_count += 1
        else:
            started_count += 1
            if attempt.status == "revoked":
                disqualified_count += 1
            elif attempt.status in ("submitted", "auto_submitted"):
                completed_count += 1

        proctoring = analyze_attempt_proctoring(exam, attempt, events, evidence_count=ev_count)

        alloc_count = (
            db.query(ExamQuestionAllocation)
            .filter(ExamQuestionAllocation.exam_id == exam.id, ExamQuestionAllocation.student_id == student.id)
            .count()
        )
        total_qs = alloc_count or total_q_configured
        correct = rep.correct_count if rep else 0
        incorrect = rep.incorrect_count if rep else 0
        unanswered = rep.unanswered_count if rep else (
            max(0, total_qs - db.query(StudentAnswer).filter(StudentAnswer.attempt_id == attempt.id).count())
            if attempt
            else total_qs
        )
        attempted_q = max(0, total_qs - unanswered) if attempt else 0
        marks_obtained = float(rep.obtained_marks) if rep else (float(attempt.total_score) if attempt else 0.0)
        pct = float(rep.percentage) if rep else (float(attempt.percentage) if attempt else 0.0)
        time_taken = int(rep.time_taken_seconds) if rep else 0
        if attempt and attempt.submitted_at and attempt.started_at and time_taken == 0:
            st_dt = attempt.started_at.replace(tzinfo=timezone.utc) if attempt.started_at.tzinfo is None else attempt.started_at
            sub_dt = attempt.submitted_at.replace(tzinfo=timezone.utc) if attempt.submitted_at.tzinfo is None else attempt.submitted_at
            time_taken = max(0, int((sub_dt - st_dt).total_seconds()))

        if attempt and attempt.status in ("submitted", "auto_submitted"):
            completed_scores.append(pct)
            completed_times.append(time_taken)

        student_reports.append({
            "student_id": student.id,
            "student_name": student.full_name,
            "registration_id": student.student_code,
            "student_email": student.email,
            "batch": batch_name,
            "exam_name": exam.title,
            "exam_date": str(exam.exam_date),
            "attempt_id": attempt.id if attempt else None,
            "attempt_status": attempt.status if attempt else "not_attempted",
            "warning_count": int(attempt.warning_count or 0) if attempt else 0,
            "flagged_for_review": bool(attempt.flagged_for_review) if attempt else False,
            "total_questions": total_qs,
            "questions_attempted": attempted_q,
            "correct_answers": correct,
            "incorrect_answers": incorrect,
            "unanswered_questions": unanswered,
            "total_marks": float(exam.total_marks),
            "marks_obtained": round(marks_obtained, 2),
            "percentage": round(pct, 2),
            "passed": bool(rep.passed) if rep else (attempt.passed if attempt else False),
            "time_taken_seconds": time_taken,
            "proctoring": proctoring,
        })

    student_reports.sort(key=lambda r: (r["student_name"] or "").lower())
    total_assigned = len(student_reports)
    avg_score = round(sum(completed_scores) / len(completed_scores), 2) if completed_scores else 0.0
    high_score = round(max(completed_scores), 2) if completed_scores else 0.0
    low_score = round(min(completed_scores), 2) if completed_scores else 0.0
    completion_pct = round((completed_count / total_assigned) * 100.0, 2) if total_assigned > 0 else 0.0
    avg_time = int(round(sum(completed_times) / len(completed_times))) if completed_times else 0

    return {
        "exam_id": exam.id,
        "exam_name": exam.title,
        "course_name": exam.course_name,
        "exam_date": str(exam.exam_date),
        "start_time": str(exam.start_time)[:5],
        "end_time": str(exam.end_time)[:5],
        "status": exam.status,
        "is_archived": bool(exam.is_archived),
        "overall": {
            "total_assigned": total_assigned,
            "total_started": started_count,
            "total_completed": completed_count,
            "not_attempted": not_attempted_count,
            "disqualified": disqualified_count,
            "average_score_percentage": avg_score,
            "highest_score_percentage": high_score,
            "lowest_score_percentage": low_score,
            "completion_percentage": completion_pct,
            "average_completion_seconds": avg_time,
        },
        "students": student_reports,
    }


def build_exam_report_excel(report_data: Dict[str, Any], *, institute_name: str = "BrightInfoTech") -> bytes:
    """Export branded multi-sheet Exam Performance & AI Proctoring Excel workbook."""
    wb = Workbook()
    navy_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    indigo_fill = PatternFill(start_color="EEF2FF", end_color="EEF2FF", fill_type="solid")
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Sheet 1: Exam Summary
    ws1 = wb.active
    ws1.title = "Exam Summary"
    ws1.merge_cells("A1:B1")
    ws1["A1"] = f"{institute_name} — Examination & AI Proctoring Summary"
    ws1["A1"].font = Font(size=13, bold=True, color="FFFFFF")
    ws1["A1"].fill = navy_fill
    ws1.row_dimensions[1].height = 26

    ov = report_data["overall"]
    summary_rows = [
        ("Examination Name", report_data["exam_name"]),
        ("Course / Subject", report_data["course_name"]),
        ("Exam Date & Window", f"{report_data['exam_date']} ({report_data['start_time']} - {report_data['end_time']})"),
        ("Status", report_data["status"]),
        ("Total Assigned Students", ov["total_assigned"]),
        ("Students Started", ov["total_started"]),
        ("Students Completed", ov["total_completed"]),
        ("Students Not Attempted", ov["not_attempted"]),
        ("Disqualified / Revoked", ov["disqualified"]),
        ("Completion Percentage", f"{ov['completion_percentage']}%"),
        ("Average Score", f"{ov['average_score_percentage']}%"),
        ("Highest Score", f"{ov['highest_score_percentage']}%"),
        ("Lowest Score", f"{ov['lowest_score_percentage']}%"),
        ("Average Completion Time", f"{round(ov['average_completion_seconds'] / 60.0, 1)} min"),
    ]
    for label, val in summary_rows:
        ws1.append([label, val])
        rn = ws1.max_row
        ws1.cell(row=rn, column=1).font = Font(bold=True, color="1E3A8A")
        ws1.cell(row=rn, column=1).fill = indigo_fill
        ws1.cell(row=rn, column=1).border = border
        ws1.cell(row=rn, column=2).border = border
    ws1.column_dimensions["A"].width = 30
    ws1.column_dimensions["B"].width = 45

    # Sheet 2: Individual Student Performance + AI Proctoring
    ws2 = wb.create_sheet("Student Reports")
    headers2 = [
        "Sr. No.",
        "Student Name",
        "Registration ID",
        "Batch",
        "Attempt Status",
        "Attempt ID",
        "Marks Obtained",
        "Total Marks",
        "Percentage %",
        "Time Taken (min)",
        "Camera Status",
        "No-Face Events",
        "Multi-Face Events",
        "Tab Switch Events",
        "Fullscreen Exits",
        "Suspicious Total",
        "Risk Score",
        "AI Risk Level",
    ]
    ws2.append(headers2)
    for ci in range(1, len(headers2) + 1):
        c = ws2.cell(row=1, column=ci)
        c.fill = navy_fill
        c.font = Font(bold=True, color="FFFFFF")
        c.border = border
        c.alignment = Alignment(horizontal="center")

    for idx, s in enumerate(report_data["students"], start=1):
        p = s["proctoring"]
        ws2.append([
            idx,
            s["student_name"],
            s["registration_id"],
            s["batch"],
            s["attempt_status"],
            s["attempt_id"] or "—",
            s["marks_obtained"],
            s["total_marks"],
            s["percentage"],
            round(s["time_taken_seconds"] / 60.0, 1),
            p["camera_monitoring_status"],
            p["no_face_events"],
            p["multiple_face_events"],
            p["tab_switch_events"],
            p["fullscreen_exit_events"],
            p["total_suspicious_events"],
            p["risk_score"],
            p["risk_level"],
        ])
    ws2.freeze_panes = "A2"
    ws2.auto_filter.ref = f"A1:R{max(1, ws2.max_row)}"
    for col in ws2.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws2.column_dimensions[col[0].column_letter].width = max(12, min(max_len + 3, 36))

    # Sheet 3: Proctoring Timeline Events
    ws3 = wb.create_sheet("Proctoring Timeline")
    headers3 = ["Student Name", "Registration ID", "Time", "Event Type", "Description", "Duration (s)"]
    ws3.append(headers3)
    for ci in range(1, len(headers3) + 1):
        c = ws3.cell(row=1, column=ci)
        c.fill = navy_fill
        c.font = Font(bold=True, color="FFFFFF")
        c.border = border
    for s in report_data["students"]:
        for ev in s["proctoring"]["timeline"]:
            ws3.append([
                s["student_name"],
                s["registration_id"],
                ev["time_display"],
                ev["event_type"],
                ev["label"],
                ev.get("duration_seconds", 0),
            ])
    ws3.freeze_panes = "A2"
    ws3.auto_filter.ref = f"A1:F{max(1, ws3.max_row)}"
    for col in ws3.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws3.column_dimensions[col[0].column_letter].width = max(14, min(max_len + 3, 44))

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def build_exam_summary_pdf(report_data: Dict[str, Any], *, institute_name: str = "BrightInfoTech") -> bytes:
    """Export branded BrightInfoTech Overall Examination + Proctoring Summary PDF."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"<b>{xml_escape(institute_name)} — Examination & Proctoring Report</b>", styles["Title"]))
    elements.append(Paragraph(f"{xml_escape(report_data['exam_name'])} ({xml_escape(report_data['exam_date'])})", styles["Heading3"]))
    elements.append(Spacer(1, 10))

    ov = report_data["overall"]
    ov_rows = [
        ["Assigned", str(ov["total_assigned"]), "Started", str(ov["total_started"])],
        ["Completed", str(ov["total_completed"]), "Not Attempted", str(ov["not_attempted"])],
        ["Avg Score %", f"{ov['average_score_percentage']}%", "Completion %", f"{ov['completion_percentage']}%"],
        ["Highest %", f"{ov['highest_score_percentage']}%", "Lowest %", f"{ov['lowest_score_percentage']}%"],
    ]
    t = Table(ov_rows, colWidths=[110, 130, 110, 130])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2FF")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#EEF2FF")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(t)
    elements.append(Spacer(1, 14))

    elements.append(Paragraph("<b>Student Performance & AI Proctoring Summary</b>", styles["Heading2"]))
    s_rows = [["Student", "Reg. ID", "Score %", "Status", "Alerts", "AI Risk"]]
    for s in report_data["students"]:
        p = s["proctoring"]
        s_rows.append([
            s["student_name"][:24],
            s["registration_id"],
            f"{s['percentage']}%",
            s["attempt_status"],
            str(p["total_suspicious_events"]),
            f"{p['risk_level']} ({p['risk_score']})",
        ])
    st = Table(s_rows, colWidths=[125, 85, 55, 75, 45, 95])
    st.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(st)
    elements.append(Spacer(1, 10))
    elements.append(Paragraph(
        "<i>Note: AI proctoring risk scores are advisory indicators requiring human administrator review before final disciplinary action.</i>",
        styles["Normal"],
    ))

    doc.build(elements)
    return buf.getvalue()


def build_individual_student_report_pdf(
    report_data: Dict[str, Any],
    student_row: Dict[str, Any],
    *,
    institute_name: str = "BrightInfoTech",
) -> bytes:
    """Export branded Individual Student Performance + AI Proctoring Event Timeline PDF."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    elements = []

    p = student_row["proctoring"]
    elements.append(Paragraph(f"<b>{xml_escape(institute_name)} — Individual Exam & Proctoring Report</b>", styles["Title"]))
    elements.append(Spacer(1, 8))

    info_rows = [
        ["Student Name:", student_row["student_name"], "Registration ID:", student_row["registration_id"]],
        ["Batch:", student_row["batch"], "Exam Name:", report_data["exam_name"]],
        ["Exam Date:", student_row["exam_date"], "Attempt ID:", student_row["attempt_id"] or "Not Attempted"],
        ["Marks Obtained:", f"{student_row['marks_obtained']} / {student_row['total_marks']}", "Percentage:", f"{student_row['percentage']}%"],
        ["Correct / Incorrect:", f"{student_row['correct_answers']} / {student_row['incorrect_answers']}", "Unanswered:", str(student_row["unanswered_questions"])],
        ["Time Taken:", f"{round(student_row['time_taken_seconds'] / 60.0, 1)} min", "AI Risk Level:", f"{p['risk_level']} ({p['risk_score']}/100)"],
    ]
    t = Table(info_rows, colWidths=[100, 150, 95, 145])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2FF")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#EEF2FF")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(t)
    elements.append(Spacer(1, 14))

    elements.append(Paragraph("<b>Proctoring Summary & Event Timeline</b>", styles["Heading2"]))
    elements.append(Paragraph(
        xml_escape(
            f"Camera Permission: {p['camera_permission_status']} | Monitoring Status: {p['camera_monitoring_status']} | "
            f"Tab Switches: {p['tab_switch_events']} | No-Face: {p['no_face_events']} | Multiple Faces: {p['multiple_face_events']} | "
            f"Fullscreen Exits: {p['fullscreen_exit_events']}"
        ),
        styles["Normal"],
    ))
    elements.append(Spacer(1, 8))

    tl_rows = [["Time", "Event", "Duration (s)"]]
    for ev in p["timeline"]:
        tl_rows.append([ev["time_display"], ev["label"], str(ev.get("duration_seconds", 0))])
    if len(tl_rows) == 1:
        tl_rows.append(["—", "No monitoring events recorded", "0"])

    tl = Table(tl_rows, colWidths=[110, 310, 70])
    tl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(tl)
    elements.append(Spacer(1, 10))
    elements.append(Paragraph(f"<i>{xml_escape(p['advisory_note'])}</i>", styles["Normal"]))

    doc.build(elements)
    return buf.getvalue()
