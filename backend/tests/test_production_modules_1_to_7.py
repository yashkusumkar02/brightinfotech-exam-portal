"""End-to-end automated verification for Modules 1-7 (15 Scenarios + Security & Proctoring)."""

from datetime import date, timedelta
from io import BytesIO
import json
import os
import sys

from fastapi.testclient import TestClient
from openpyxl import load_workbook

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"
os.environ["SANDBOX_MODE"] = "local_isolated"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import SessionLocal
from app.main import app
from app.models.models import Exam, InstituteSettings, ProctoringEvidence
from app.security.crypto import encrypt_secret

client = TestClient(app)


def _admin_headers():
    r = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "teacher@brightinfotech.example", "password": "AdminSecret!123"},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _student_login_headers(identifier: str, password: str):
    r = client.post(
        "/api/v1/auth/student/login",
        json={"identifier": identifier, "password": password},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _configure_ai_mock(monkeypatch):
    db = SessionLocal()
    try:
        inst = db.query(InstituteSettings).first()
        inst.ai_api_key_encrypted = encrypt_secret("gsk_test_mock_key")
        db.commit()
    finally:
        db.close()

    def _fake_llm(*args, **kwargs):
        return json.dumps({
            "questions": [
                {
                    "course_name": "Python",
                    "topic": "Functions",
                    "difficulty": "easy",
                    "question_type": "mcq",
                    "question_text": "What keyword introduces a Python function definition block?",
                    "options": ["def", "func", "lambda", "define"],
                    "correct_answer": "def",
                    "marks": 5,
                    "explanation": "def introduces a function definition.",
                },
                {
                    "course_name": "Python",
                    "topic": "Variables",
                    "difficulty": "easy",
                    "question_type": "mcq",
                    "question_text": "Which structure preserves key-value mappings in Python?",
                    "options": ["dict", "tuple", "set", "int"],
                    "correct_answer": "dict",
                    "marks": 5,
                    "explanation": "Dictionaries store key-value pairs.",
                },
            ]
        })

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _fake_llm)


def _create_batch_and_students(hdr, suffix: str):
    rb1 = client.post("/api/v1/admin/batches", headers=hdr, json={"name": f"Batch Alpha {suffix}", "course_name": "Python"})
    rb2 = client.post("/api/v1/admin/batches", headers=hdr, json={"name": f"Batch Beta {suffix}", "course_name": "Python"})
    assert rb1.status_code == 201 and rb2.status_code == 201
    b1_id = rb1.json()["id"]
    b2_id = rb2.json()["id"]

    students = []
    specs = [
        (f"s1_{suffix}", f"s1_{suffix}@example.com", "Alice Test", [b1_id]),
        (f"s2_{suffix}", f"s2_{suffix}@example.com", "Bob Test", [b1_id]),
        (f"s3_{suffix}", f"s3_{suffix}@example.com", "Charlie Unassigned", [b2_id]),
    ]
    for uname, email, fname, bids in specs:
        rs = client.post(
            "/api/v1/admin/students",
            headers=hdr,
            json={
                "username": uname,
                "email": email,
                "full_name": fname,
                "password": "StudentPass!123",
                "batch_ids": bids,
            },
        )
        assert rs.status_code == 201, rs.text
        body = rs.json()
        students.append(body.get("student", body))
    return b1_id, b2_id, students


def _base_exam_payload(title: str, **overrides):
    data = {
        "title": title,
        "course_name": "Python",
        "syllabus_topics": ["Functions", "Variables"],
        "exam_date": str(date.today()),
        "start_time": "00:01:00",
        "end_time": "23:59:00",
        "duration_minutes": 30,
        "total_marks": 10,
        "passing_percentage": 40,
        "mcq_count": 2,
        "multiple_select_count": 0,
        "output_count": 0,
        "debugging_count": 0,
        "coding_count": 0,
        "conceptual_count": 0,
        "easy_count": 2,
        "medium_count": 0,
        "hard_count": 0,
        "difficulty": "easy",
        "require_camera_proctoring": True,
        "require_fullscreen": True,
        "monitor_tab_switch": True,
        "detect_multiple_faces": True,
        "detect_no_face": True,
        "require_microphone": False,
        "capture_evidence": True,
        "evidence_retention_days": 14,
    }
    data.update(overrides)
    return data


def test_modules_1_to_7_complete_lifecycle(monkeypatch):
    _configure_ai_mock(monkeypatch)
    adm = _admin_headers()
    b1_id, b2_id, [s1, s2, s3] = _create_batch_and_students(adm, "mod17")

    s1_hdr = _student_login_headers(s1["username"], "StudentPass!123")
    s2_hdr = _student_login_headers(s2["username"], "StudentPass!123")
    s3_hdr = _student_login_headers(s3["username"], "StudentPass!123")

    # Scenario 1 & 2: Creating exam with 0 batches/students creates Draft with 0 assigned; invisible to all students; cannot publish unassigned
    r_draft = client.post("/api/v1/admin/exams", headers=adm, json=_base_exam_payload("Zero Assigned Draft"))
    assert r_draft.status_code == 201, r_draft.text
    draft_exam = r_draft.json()
    assert draft_exam["status"] == "draft"
    assert draft_exam["assigned_student_count"] == 0

    for sh in (s1_hdr, s2_hdr, s3_hdr):
        dash = client.get("/api/v1/student/dashboard", headers=sh).json()
        all_ids = {x["id"] for x in dash["available_exams"] + dash["upcoming_exams"] + dash["completed_exams"]}
        assert draft_exam["id"] not in all_ids
        assert client.get(f"/api/v1/student/exams/{draft_exam['id']}/instructions", headers=sh).status_code == 403

    r_pub_fail = client.post(
        f"/api/v1/admin/exams/{draft_exam['id']}/status?new_status=scheduled&send_invitations=false",
        headers=adm,
    )
    assert r_pub_fail.status_code == 400

    # Scenario 3 & 4: Assign Batch Alpha (s1, s2) + publish; verify s3 (Batch Beta) does NOT see it & gets 403 via direct API
    r_upd = client.put(
        f"/api/v1/admin/exams/{draft_exam['id']}",
        headers=adm,
        json={"batch_ids": [b1_id], "title": "Lifecycle Proctored Exam"},
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["assigned_student_count"] == 2

    # Pre-generate papers before publishing (publish must block if papers are not ready)
    r_pub_blocked = client.post(
        f"/api/v1/admin/exams/{draft_exam['id']}/status?new_status=live",
        headers=adm,
    )
    assert r_pub_blocked.status_code == 400
    r_prep = client.post(
        f"/api/v1/admin/exams/{draft_exam['id']}/generate-papers",
        headers=adm,
        json={"background": False},
    )
    assert r_prep.status_code == 200, r_prep.text

    r_pub = client.post(
        f"/api/v1/admin/exams/{draft_exam['id']}/status?new_status=live",
        headers=adm,
    )
    assert r_pub.status_code == 200, r_pub.text
    exam_id = draft_exam["id"]

    assert any(x["id"] == exam_id for x in client.get("/api/v1/student/dashboard", headers=s1_hdr).json()["available_exams"])
    assert any(x["id"] == exam_id for x in client.get("/api/v1/student/dashboard", headers=s2_hdr).json()["available_exams"])
    dash3 = client.get("/api/v1/student/dashboard", headers=s3_hdr).json()
    assert not any(x["id"] == exam_id for x in dash3["available_exams"] + dash3["upcoming_exams"] + dash3["completed_exams"])
    assert client.get(f"/api/v1/student/exams/{exam_id}/instructions", headers=s3_hdr).status_code == 403
    assert client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s3_hdr,
        json={"access_code": "ANY-FAKE", "camera_consent_given": True},
    ).status_code == 403

    # Verify instructions return strict proctoring flags including require_microphone=False
    inst1 = client.get(f"/api/v1/student/exams/{exam_id}/instructions", headers=s1_hdr).json()
    assert inst1["require_microphone"] is False
    assert inst1["monitor_tab_switch"] is True
    assert inst1["capture_evidence"] is True

    # Individual assignment exam check (Scenario 4: single student only)
    r_ind = client.post(
        "/api/v1/admin/exams",
        headers=adm,
        json=_base_exam_payload("Individual Student Exam", student_ids=[s3["id"]]),
    )
    assert r_ind.status_code == 201
    ind_id = r_ind.json()["id"]
    assert client.post(f"/api/v1/admin/exams/{ind_id}/generate-papers", headers=adm, json={"background": False}).status_code == 200
    assert client.post(f"/api/v1/admin/exams/{ind_id}/status?new_status=live", headers=adm).status_code == 200
    assert any(x["id"] == ind_id for x in client.get("/api/v1/student/dashboard", headers=s3_hdr).json()["available_exams"])
    assert not any(x["id"] == ind_id for x in client.get("/api/v1/student/dashboard", headers=s1_hdr).json()["available_exams"])

    # Scenario 5: Unique access codes + cross-student code rejection
    codes = client.get(f"/api/v1/admin/exams/{exam_id}/codes", headers=adm).json()["codes"]
    code_map = {c["student_id"]: c["access_code"] for c in codes}
    assert code_map[s1["id"]] != code_map[s2["id"]]

    r_cross = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s1_hdr,
        json={"access_code": code_map[s2["id"]], "camera_consent_given": True},
    )
    assert r_cross.status_code == 403

    # Start exam for s1 -> triggers AI generation -> record proctoring events & evidence -> submit
    r_start = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s1_hdr,
        json={"access_code": code_map[s1["id"]], "camera_consent_given": True},
    )
    assert r_start.status_code == 200, r_start.text
    start_data = r_start.json()
    attempt_id = start_data["attempt_id"]
    sess_hdr = {**s1_hdr, "X-Exam-Session-Token": start_data["session_token"]}

    assert start_data["require_microphone"] is False

    # Scenario 13: Proctoring event recording + duration + consented evidence snapshot
    for et, dur in [("camera_started", 0), ("multiple_faces", 0), ("tab_switch", 8), ("prolonged_face_absence", 25)]:
        rm = client.post(
            f"/api/v1/student/attempts/{attempt_id}/monitoring",
            headers=sess_hdr,
            json={"event_type": et, "duration_seconds": dur, "details": {"source": "test"}},
        )
        assert rm.status_code == 200, rm.text

    # Consented tiny 1x1 PNG evidence upload
    tiny_png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    rev = client.post(
        f"/api/v1/student/attempts/{attempt_id}/evidence",
        headers=sess_hdr,
        json={"event_type": "multiple_faces", "image_data_url": tiny_png},
    )
    assert rev.status_code == 200, rev.text

    # Answer questions & submit
    for q in start_data["questions"]:
        client.post(
            f"/api/v1/student/attempts/{attempt_id}/answers",
            headers=sess_hdr,
            json={"question_id": q["question_id"], "selected_option": "def"},
        )
    r_sub = client.post(f"/api/v1/student/attempts/{attempt_id}/submit", headers=sess_hdr)
    assert r_sub.status_code == 200, r_sub.text

    # Scenario 6 & 7: Archive exam -> removed from active list & student dashboard, preserved in Archived Exams + reports
    r_arch = client.post(f"/api/v1/admin/exams/{exam_id}/archive", headers=adm)
    assert r_arch.status_code == 200, r_arch.text

    active_ids = {x["id"] for x in client.get("/api/v1/admin/exams", headers=adm).json()}
    assert exam_id not in active_ids

    archived_rows = client.get("/api/v1/admin/exams/archived", headers=adm).json()
    arch_row = next((x for x in archived_rows if x["exam_id"] == exam_id), None)
    assert arch_row is not None
    assert arch_row["assigned_students"] == 2
    assert arch_row["attempted_students"] == 1
    assert arch_row["completed_students"] == 1

    # Archived exam hidden from student dashboard & cannot start s2
    dash1_after = client.get("/api/v1/student/dashboard", headers=s1_hdr).json()
    assert not any(x["id"] == exam_id for x in dash1_after["available_exams"] + dash1_after["upcoming_exams"] + dash1_after["completed_exams"])
    assert client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s2_hdr,
        json={"access_code": code_map[s2["id"]], "camera_consent_given": True},
    ).status_code == 403

    # Scenario 14: Reports + Risk Analysis + Timeline + Evidence Review + Excel + Summary PDF + Student PDF
    rep_res = client.get(f"/api/v1/admin/exams/{exam_id}/reports", headers=adm)
    assert rep_res.status_code == 200, rep_res.text
    rep = rep_res.json()
    assert rep["overall"]["total_assigned"] == 2
    assert rep["overall"]["total_completed"] == 1
    s1_rep = next(s for s in rep["students"] if s["student_id"] == s1["id"])
    assert s1_rep["proctoring"]["risk_score"] > 0
    assert s1_rep["proctoring"]["risk_level"] in ("Low Risk", "Medium Risk", "High Risk")
    assert len(s1_rep["proctoring"]["timeline"]) >= 4
    assert s1_rep["proctoring"]["evidence_count"] == 1

    ev_list = client.get(f"/api/v1/admin/exams/{exam_id}/attempts/{attempt_id}/evidence", headers=adm)
    assert ev_list.status_code == 200 and len(ev_list.json()) == 1

    xlsx_r = client.get(f"/api/v1/admin/exams/{exam_id}/reports/excel", headers=adm)
    assert xlsx_r.status_code == 200
    wb = load_workbook(BytesIO(xlsx_r.content))
    assert set(["Exam Summary", "Student Reports", "Proctoring Timeline"]).issubset(set(wb.sheetnames))

    pdf_sum = client.get(f"/api/v1/admin/exams/{exam_id}/reports/pdf", headers=adm)
    assert pdf_sum.status_code == 200 and pdf_sum.content.startswith(b"%PDF")

    pdf_stu = client.get(f"/api/v1/admin/exams/{exam_id}/students/{s1['id']}/report-pdf", headers=adm)
    assert pdf_stu.status_code == 200 and pdf_stu.content.startswith(b"%PDF")

    # Evidence purge (force_all=true)
    purge_r = client.delete(f"/api/v1/admin/exams/{exam_id}/evidence/purge?force_all=true", headers=adm)
    assert purge_r.status_code == 200 and purge_r.json()["deleted_count"] == 1

    # Scenario 8: Restore exam -> assignments preserved, s3 STILL cannot see/access it
    r_rest = client.post(f"/api/v1/admin/exams/{exam_id}/restore", headers=adm)
    assert r_rest.status_code == 200
    assert client.get(f"/api/v1/student/exams/{exam_id}/instructions", headers=s3_hdr).status_code == 403
    assert any(x["id"] == exam_id for x in client.get("/api/v1/student/dashboard", headers=s2_hdr).json()["available_exams"])

    # Scenario 9: Strongly confirmed permanent delete (reject wrong phrase, reject active unarchived, allow when archived & exact confirm)
    r_del_fail = client.request("DELETE", f"/api/v1/admin/exams/{exam_id}/permanent", headers=adm, json={"confirm_title": "Lifecycle Proctored Exam", "confirm_phrase": "DELETE PERMANENTLY"})
    assert r_del_fail.status_code == 400  # Not archived yet!
    assert client.post(f"/api/v1/admin/exams/{exam_id}/archive", headers=adm).status_code == 200
    r_del_bad_phrase = client.request("DELETE", f"/api/v1/admin/exams/{exam_id}/permanent", headers=adm, json={"confirm_title": "Lifecycle Proctored Exam", "confirm_phrase": "WRONG"})
    assert r_del_bad_phrase.status_code == 400
    r_del_ok = client.request("DELETE", f"/api/v1/admin/exams/{exam_id}/permanent", headers=adm, json={"confirm_title": "Lifecycle Proctored Exam", "confirm_phrase": "DELETE PERMANENTLY"})
    assert r_del_ok.status_code == 200

    # Scenario 15: Centralized audit logs + System security status
    audit_logs = client.get("/api/v1/admin/audit-logs?limit=150", headers=adm).json()
    ev_types = {a["event_type"] for a in audit_logs}
    assert {"exam_created", "exam_updated", "exam_published", "exam_archived", "exam_restored", "exam_deleted_permanently", "report_downloaded", "proctoring_report_viewed"}.issubset(ev_types)

    sec_status = client.get("/api/v1/admin/system/security-status", headers=adm).json()
    assert sec_status["jwt_revocation_enabled"] is True
    assert sec_status["error_sanitization_enabled"] is True
    assert "sqlite" in sec_status["database_engine"]
    assert "DATABASE_URL" not in json.dumps(sec_status)


def test_scenarios_10_to_12_security_logout_and_no_secret_leak():
    adm = _admin_headers()

    # Scenario 10: Unauthenticated admin access & student accessing admin endpoints
    assert client.get("/api/v1/admin/exams").status_code == 401
    assert client.get("/api/v1/admin/audit-logs").status_code == 401
    assert client.get("/api/v1/admin/system/security-status").status_code == 401

    # Scenario 12: Static DB files are NOT served over HTTP
    for p in ("/brightinfotech_local.db", "/backend/brightinfotech_local.db", "/test_brightinfotech.db"):
        r = client.get(p)
        assert r.status_code in (404, 405)

    # Scenario 11: Logout revokes JWT server-side via jti
    r_login = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "teacher@brightinfotech.example", "password": "AdminSecret!123"},
    )
    tok = r_login.json()["access_token"]
    tok_hdr = {"Authorization": f"Bearer {tok}"}
    assert client.get("/api/v1/auth/admin/me", headers=tok_hdr).status_code == 200
    r_out = client.post("/api/v1/auth/logout", headers=tok_hdr)
    assert r_out.status_code == 200
    # Reusing the exact logged-out JWT MUST now be rejected with 401
    assert client.get("/api/v1/auth/admin/me", headers=tok_hdr).status_code == 401
    assert client.get("/api/v1/admin/exams", headers=tok_hdr).status_code == 401
    assert adm["Authorization"] != tok_hdr["Authorization"]
