"""Comprehensive tests for Excel-Based Unique Exam Code Generation & Distribution (Sections 1-9)."""

from datetime import date, datetime, timedelta, timezone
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
from app.models.models import EmailLog, ExamAccessCode, InstituteSettings

client = TestClient(app)


def _admin_headers():
    r = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "teacher@brightinfotech.example", "password": "AdminSecret!123"},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _student_headers(username: str, password: str):
    r = client.post("/api/v1/auth/student/login", json={"identifier": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _mock_2_questions(counter: int):
    variants = [
        (
            "What integer value is produced by calculating two raised to power three?",
            ["6", "8", "9", "5"],
            "8",
            "Which control structure iterates sequentially across tuple or range collections?",
            ["for", "repeat", "until", "foreach"],
            "for",
        ),
        (
            "Determine the sliced substring returned by indexing word[::-1] on characters?",
            ["reversed", "empty", "sorted", "doubled"],
            "reversed",
            "Select the reserved statement used for defining anonymous inline expressions:",
            ["lambda", "define", "proc", "inline"],
            "lambda",
        ),
    ]
    q1, o1, a1, q2, o2, a2 = variants[(counter - 1) % len(variants)]
    return json.dumps({
        "questions": [
            {
                "course_name": "Python Programming",
                "topic": "Variables",
                "difficulty": "easy",
                "question_type": "mcq",
                "question_text": q1,
                "marks": 5,
                "options": o1,
                "correct_answer": a1,
                "explanation": "Concept verified.",
            },
            {
                "course_name": "Python Programming",
                "topic": "Loops",
                "difficulty": "easy",
                "question_type": "mcq",
                "question_text": q2,
                "marks": 5,
                "options": o2,
                "correct_answer": a2,
                "explanation": "Syntax verified.",
            },
        ]
    })


def test_excel_code_generation_reuse_download_and_security(monkeypatch):
    admin_hdrs = _admin_headers()

    # Configure AI provider -> pre-generate papers -> publish WITHOUT Resend
    client.put(
        "/api/v1/admin/settings",
        headers=admin_hdrs,
        json={
            "default_ai_provider": "groq",
            "ai_model": "llama-3.3-70b-versatile",
            "ai_api_key": "gsk_ExcelDistributionTest12345",
        },
    )
    mock_counter = {"n": 0}

    def _dynamic_mock(*_a, **_kw):
        mock_counter["n"] += 1
        return _mock_2_questions(mock_counter["n"])

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _dynamic_mock)

    batch = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Excel Batch 2026", "course_name": "Python Programming"},
    ).json()

    students = []
    for i in range(1, 4):
        st = client.post(
            "/api/v1/admin/students",
            headers=admin_hdrs,
            json={
                "full_name": f"Excel Student {i}",
                "username": f"excel_stu_{i}",
                "email": f"excel{i}@student.example",
                "password": f"ExcelPass!{i}1",
                "batch_ids": [batch["id"]],
            },
        )
        assert st.status_code == 201, st.text
        students.append(st.json()["student"])

    ex = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Mid Term Python Exam",
            "course_name": "Python Programming",
            "batch_id": batch["id"],
            "syllabus_topics": ["Variables", "Loops"],
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 30,
            "total_marks": 10,
            "passing_percentage": 40,
            "mcq_count": 2,
            "easy_count": 2,
            "difficulty": "easy",
        },
    )
    assert ex.status_code == 201, ex.text
    ex_id = ex.json()["id"]

    # Before generating codes, Excel endpoint returns clear 400
    pre_dl = client.get(f"/api/v1/admin/exams/{ex_id}/codes/excel", headers=admin_hdrs)
    assert pre_dl.status_code == 400

    # Pre-generate papers for all 3 assigned students before publishing
    gen_papers = client.post(
        f"/api/v1/admin/exams/{ex_id}/generate-papers",
        headers=admin_hdrs,
        json={"background": False},
    )
    assert gen_papers.status_code == 200, gen_papers.text

    # 1. Publish exam WITHOUT Resend configured -> generates 3 unique codes, 0 emails sent
    pub = client.post(f"/api/v1/admin/exams/{ex_id}/status?new_status=live", headers=admin_hdrs)
    assert pub.status_code == 200, pub.text
    assert pub.json()["code_summary"]["total_eligible"] == 3
    assert pub.json()["code_summary"]["newly_generated"] == 3
    assert "invitation_summary" not in pub.json()

    db = SessionLocal()
    try:
        assert db.query(EmailLog).filter(EmailLog.exam_id == ex_id).count() == 0
        assert db.query(ExamAccessCode).filter(ExamAccessCode.exam_id == ex_id).count() == 3
    finally:
        db.close()

    codes_resp_1 = client.get(f"/api/v1/admin/exams/{ex_id}/codes", headers=admin_hdrs)
    assert codes_resp_1.status_code == 200
    data1 = codes_resp_1.json()
    assert data1["total_eligible"] == 3
    assert data1["total_generated"] == 3
    assert data1["not_started"] == 3
    assert data1["started"] == 0
    assert data1["completed"] == 0
    assert data1["revoked"] == 0

    code_map_1 = {r["student_id"]: r["access_code"] for r in data1["codes"]}
    assert len(set(code_map_1.values())) == 3
    assert all(c.startswith("BT-") and len(c.split("-")) == 3 for c in code_map_1.values())

    # 2. Repeated publish / reopen / manual generate MUST reuse same codes (no duplicates/overwrites)
    pub_again = client.post(f"/api/v1/admin/exams/{ex_id}/status?new_status=live", headers=admin_hdrs)
    assert pub_again.status_code == 200
    assert pub_again.json()["code_summary"]["newly_generated"] == 0
    assert pub_again.json()["code_summary"]["reused_existing"] == 3

    gen_again = client.post(f"/api/v1/admin/exams/{ex_id}/codes/generate", headers=admin_hdrs)
    assert gen_again.status_code == 200
    assert gen_again.json()["newly_generated"] == 0
    assert gen_again.json()["reused_existing"] == 3

    # 3. Download Excel twice -> exact headers, formatting, frozen panes, filters, AND unchanged codes
    xl1 = client.get(f"/api/v1/admin/exams/{ex_id}/codes/excel", headers=admin_hdrs)
    xl2 = client.get(f"/api/v1/admin/exams/{ex_id}/codes/excel", headers=admin_hdrs)
    assert xl1.status_code == 200 and xl2.status_code == 200
    assert "BrightInfoTech_Mid_Term_Python_Exam_Student_Codes.xlsx" in (xl1.headers.get("content-disposition") or "")

    wb1 = load_workbook(BytesIO(xl1.content))
    wb2 = load_workbook(BytesIO(xl2.content))
    assert "Student Exam Codes" in wb1.sheetnames
    assert "Student Instructions" in wb1.sheetnames

    ws1 = wb1["Student Exam Codes"]
    ws2 = wb2["Student Exam Codes"]
    assert ws1.freeze_panes == "A6"
    assert ws1.auto_filter.ref == "A5:I8"
    expected_headers = [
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
    assert [ws1.cell(row=5, column=c).value for c in range(1, 10)] == expected_headers

    xl_codes_1 = {ws1.cell(row=r, column=4).value: ws1.cell(row=r, column=8).value for r in range(6, 9)}
    xl_codes_2 = {ws2.cell(row=r, column=4).value: ws2.cell(row=r, column=8).value for r in range(6, 9)}
    assert xl_codes_1 == xl_codes_2
    assert set(xl_codes_1.values()) == set(code_map_1.values())

    # 4. Download Student Instructions PDF
    pdf_resp = client.get(f"/api/v1/admin/exams/{ex_id}/instructions-pdf", headers=admin_hdrs)
    assert pdf_resp.status_code == 200
    assert "BrightInfoTech_Mid_Term_Python_Exam_Student_Instructions.pdf" in (pdf_resp.headers.get("content-disposition") or "")
    assert pdf_resp.content.startswith(b"%PDF-")

    # 5. Unauthorized access prevention (unauthenticated & student role blocked from all code APIs)
    s1_hdrs = _student_headers("excel_stu_1", "ExcelPass!11")
    s2_hdrs = _student_headers("excel_stu_2", "ExcelPass!21")
    s3_hdrs = _student_headers("excel_stu_3", "ExcelPass!31")

    for protected in (
        f"/api/v1/admin/exams/{ex_id}/codes",
        f"/api/v1/admin/exams/{ex_id}/codes/excel",
        f"/api/v1/admin/exams/{ex_id}/instructions-pdf",
    ):
        assert client.get(protected).status_code == 401
        assert client.get(protected, headers=s1_hdrs).status_code == 403
    assert client.post(f"/api/v1/admin/exams/{ex_id}/codes/generate", headers=s1_hdrs).status_code == 403

    # 6. Student B cannot use Student A's code; Student A cannot use invalid code
    s1_code = code_map_1[students[0]["id"]]
    s2_code = code_map_1[students[1]["id"]]
    s3_code = code_map_1[students[2]["id"]]

    cross_use = client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=s2_hdrs,
        json={"access_code": s1_code, "camera_consent_given": True},
    )
    assert cross_use.status_code == 403

    bad_code = client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=s1_hdrs,
        json={"access_code": "BT-FAKE-0000", "camera_consent_given": True},
    )
    assert bad_code.status_code == 403

    # 7. Regenerate Student 2's code -> old code revoked & rejected, new code works
    regen = client.post(
        f"/api/v1/admin/exams/{ex_id}/students/{students[1]['id']}/regenerate-code",
        headers=admin_hdrs,
        json={"send_email": False},
    )
    assert regen.status_code == 200
    s2_new_code = regen.json()["dispatches"][0]["access_code"]
    assert s2_new_code != s2_code

    old_try = client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=s2_hdrs,
        json={"access_code": s2_code, "camera_consent_given": True},
    )
    assert old_try.status_code == 403

    # 8. Student 1 starts, answers, logs tab-switch monitoring, and submits -> counts update accurately!
    s1_start = client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=s1_hdrs,
        json={"access_code": s1_code, "camera_consent_given": True},
    )
    assert s1_start.status_code == 200, s1_start.text
    s1_att = s1_start.json()["attempt_id"]
    s1_tok = s1_start.json()["session_token"]
    s1_qs = s1_start.json()["questions"]

    # Check live status counts while S1 is in_progress and S2 starts then waits
    s2_start = client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=s2_hdrs,
        json={"access_code": s2_new_code, "camera_consent_given": True},
    )
    assert s2_start.status_code == 200, s2_start.text

    # Admin revokes Student 3
    rev3 = client.post(f"/api/v1/admin/exams/{ex_id}/students/{students[2]['id']}/revoke-access", headers=admin_hdrs)
    assert rev3.status_code == 200
    assert client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=s3_hdrs,
        json={"access_code": s3_code, "camera_consent_given": True},
    ).status_code == 403

    # Re-publishing must NOT restore Student 3's revoked code!
    client.post(f"/api/v1/admin/exams/{ex_id}/status?new_status=live", headers=admin_hdrs)
    assert client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=s3_hdrs,
        json={"access_code": s3_code, "camera_consent_given": True},
    ).status_code == 403

    # S1 answers & triggers tab switch + submits
    client.post(
        f"/api/v1/student/attempts/{s1_att}/answers",
        headers={**s1_hdrs, "X-Exam-Session-Token": s1_tok},
        json={"question_id": s1_qs[0]["question_id"], "selected_option": s1_qs[0]["options"][0]},
    )
    mon = client.post(
        f"/api/v1/student/attempts/{s1_att}/monitoring",
        headers={**s1_hdrs, "X-Exam-Session-Token": s1_tok},
        json={"event_type": "visibility_hidden"},
    )
    assert mon.status_code == 200 and mon.json()["warning_count"] == 1
    assert client.post(
        f"/api/v1/student/attempts/{s1_att}/submit",
        headers={**s1_hdrs, "X-Exam-Session-Token": s1_tok},
    ).status_code == 200

    final_summary = client.get(f"/api/v1/admin/exams/{ex_id}/codes", headers=admin_hdrs).json()
    assert final_summary["total_eligible"] == 3
    assert final_summary["total_generated"] == 3
    assert final_summary["completed"] == 1
    assert final_summary["started"] == 1
    assert final_summary["revoked"] == 1
    assert final_summary["not_started"] == 0
