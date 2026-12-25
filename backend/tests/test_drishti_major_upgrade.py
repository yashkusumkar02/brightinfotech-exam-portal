"""Comprehensive Phase 9 acceptance tests for the DRISHTI Major Upgrade:
1. Practice & Exam Curriculum Checklist + AST Guardrails
2. Admin Practice Review / Approve / Regenerate / Add-to-Bank & Feedback Loop
3. Exam Question Bank Edit / Reorder / Validation Guardrails
4. 11-Student Exam Assignment with 10 Proctored + 1 Non-Proctored Camera Isolation & Event Review
"""

from datetime import datetime
import json
import os
import sys
from unittest.mock import patch
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"
os.environ["SANDBOX_MODE"] = "local_isolated"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import SessionLocal
from app.main import app
from app.models.models import ExamAccessCode
from app.security.crypto import decrypt_secret

client = TestClient(app)


def _admin_headers():
    resp = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "teacher@brightinfotech.example", "password": "AdminSecret!123"},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _student_headers(identifier: str, password: str):
    resp = client.post(
        "/api/v1/auth/student/login",
        json={"identifier": identifier, "password": password},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _configure_dummy_provider(admin_hdrs):
    res = client.put(
        "/api/v1/admin/ai-providers/openrouter",
        headers=admin_hdrs,
        json={
            "is_enabled": True,
            "role": "primary",
            "model_name": "openai/gpt-4o-mini",
            "api_key": "sk-or-v1-test-curriculum-dummy-key-123456",
        },
    )
    assert res.status_code == 200, res.text


def test_curriculum_guardrail_admin_review_and_feedback_loop():
    admin_hdrs = _admin_headers()
    _configure_dummy_provider(admin_hdrs)

    # Create a student & batch for visibility / feedback testing
    b_res = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "DRISHTI Upgrade Batch", "course_name": "Python"},
    )
    assert b_res.status_code in (200, 201), b_res.text
    batch_id = b_res.json()["id"]

    s_res = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Aarav Learner",
            "username": "aarav_upgrade",
            "email": "aarav.upgrade@example.com",
            "password": "PassWord123!",
            "batch_ids": [batch_id],
        },
    )
    assert s_res.status_code in (200, 201), s_res.text

    # AI returns an untaught .split()/list/def question first, then a clean newline-input for-loop question
    calls = {"n": 0}

    def _mock_llm(*_args, **_kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return json.dumps({
                "questions": [
                    {
                        "title": "Bad Untaught List Sum",
                        "topic": "Loops",
                        "difficulty": "easy",
                        "description": "Read space-separated integers and sum them using a function.",
                        "input_format": "Line 1: space-separated integers",
                        "output_format": "Single integer sum",
                        "constraints": "1 <= N <= 10",
                        "example_input": "4 9 2",
                        "example_output": "15",
                        "explanation": "Uses split and list",
                        "starter_code": "# Write your code here\n",
                        "reference_solution": "def solve():\n    nums = list(map(int, input().split()))\n    print(sum(nums))\nsolve()\n",
                        "hints": ["Use input().split()"],
                        "test_cases": [
                            {"input_data": "4 9 2", "expected_output": "15", "is_hidden": False},
                            {"input_data": "1 2 3", "expected_output": "6", "is_hidden": True},
                        ],
                    }
                ]
            })
        return json.dumps({
            "questions": [
                {
                    "title": "Sum of N Numbers Using Loop",
                    "topic": "Loops",
                    "difficulty": "easy",
                    "description": "Read N, then read N integers one per line and print their total.",
                    "input_format": "Line 1: integer N\nNext N lines: one integer per line",
                    "output_format": "Print the integer sum",
                    "constraints": "1 <= N <= 20",
                    "example_input": "3\n4\n9\n2",
                    "example_output": "15",
                    "explanation": "Accumulate sum using a for loop.",
                    "starter_code": "# Write your code here\n",
                    "reference_solution": "n = int(input())\ntotal = 0\nfor i in range(n):\n    x = int(input())\n    total += x\nprint(total)\n",
                    "hints": ["Use total = 0 and add int(input()) inside the loop."],
                    "test_cases": [
                        {"input_data": "3\n4\n9\n2", "expected_output": "15", "is_hidden": False},
                        {"input_data": "2\n10\n20", "expected_output": "30", "is_hidden": True},
                    ],
                }
            ]
        })

    taught = [
        "Print Statements",
        "Variables",
        "Data Types",
        "Type Casting",
        "Input and Output",
        "Operators",
        "if-else",
        "for loop",
        "range()",
    ]
    with patch("app.ai.practice_generator._call_llm_provider", side_effect=_mock_llm):
        gen_res = client.post(
            "/api/v1/admin/practice/questions/ai-generate",
            headers=admin_hdrs,
            json={
                "count": 1,
                "language": "python",
                "question_type": "basic_coding",
                "completed_topics": taught,
                "topic": "Loops",
                "difficulty": "easy",
                "batch_ids": [batch_id],
            },
        )
    assert gen_res.status_code == 201, gen_res.text
    gen_body = gen_res.json()
    assert gen_body["generated_count"] == 1
    q_item = gen_body["questions"][0]
    q_id = q_item["id"]
    assert q_item["status"] == "draft"
    assert q_item["title"] == "Sum of N Numbers Using Loop"
    assert q_item["is_approved"] is False
    assert q_item["validation_summary"]["curriculum_compatible"] is True
    assert ".split()" not in (q_item.get("reference_solution") or "")

    # Unapproved draft MUST NOT appear on student Practice Arena yet
    stu_hdrs = _student_headers("aarav_upgrade", "PassWord123!")
    stu_list_before = client.get("/api/v1/student/practice/questions", headers=stu_hdrs)
    assert stu_list_before.status_code == 200
    assert all(q["id"] != q_id for q in stu_list_before.json()["questions"])

    # Admin approves & publishes -> student can see it (without seeing reference_solution)
    app_res = client.post(f"/api/v1/admin/practice/questions/{q_id}/approve?publish=true", headers=admin_hdrs)
    assert app_res.status_code == 200, app_res.text
    assert app_res.json()["is_approved"] is True
    assert app_res.json()["status"] == "published"

    stu_detail = client.get(f"/api/v1/student/practice/questions/{q_id}", headers=stu_hdrs)
    assert stu_detail.status_code == 200, stu_detail.text
    assert "reference_solution" not in stu_detail.json()["question"]
    assert stu_detail.json()["question"]["curriculum_topics"] == taught

    # Student reports feedback -> Admin reviews and resolves
    fb_res = client.post(
        f"/api/v1/student/practice/questions/{q_id}/feedback",
        headers=stu_hdrs,
        json={"category": "unclear_statement", "comment": "Clarify N constraints please."},
    )
    assert fb_res.status_code == 201, fb_res.text
    fb_id = fb_res.json()["id"]

    admin_fbs = client.get("/api/v1/admin/practice/feedback", headers=admin_hdrs)
    assert admin_fbs.status_code == 200
    assert any(item["id"] == fb_id and item["status"] == "open" for item in admin_fbs.json())

    res_fb = client.put(
        f"/api/v1/admin/practice/feedback/{fb_id}",
        headers=admin_hdrs,
        json={"status": "resolved", "admin_notes": "Updated wording"},
    )
    assert res_fb.status_code == 200
    assert res_fb.json()["status"] == "resolved"

    # Admin adds Practice question cleanly into an Exam Question Bank
    ex_res = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Practice Promotion Exam",
            "course_name": "Python Programming",
            "coding_language": "python",
            "syllabus_topics": taught,
            "exam_date": "2026-12-28",
            "start_time": "09:00:00",
            "end_time": "23:00:00",
            "duration_minutes": 45,
            "total_marks": 10,
            "mcq_count": 0,
            "output_count": 0,
            "coding_count": 1,
            "easy_count": 1,
            "medium_count": 0,
            "hard_count": 0,
            "difficulty": "easy",
            "batch_ids": [batch_id],
        },
    )
    assert ex_res.status_code == 201, ex_res.text
    exam_id = ex_res.json()["id"]

    bank_add = client.post(
        f"/api/v1/admin/practice/questions/{q_id}/add-to-bank",
        headers=admin_hdrs,
        json={"exam_id": exam_id, "marks": 10.0},
    )
    assert bank_add.status_code == 200, bank_add.text
    qb_id = bank_add.json()["question_bank_id"]

    # Exam Question Bank Edit rejects untaught .split() and accepts compliant edits
    bad_edit = client.put(
        f"/api/v1/admin/exams/{exam_id}/questions/{qb_id}",
        headers=admin_hdrs,
        json={
            "reference_solution": "vals = list(map(int, input().split()))\nprint(sum(vals))\n",
        },
    )
    assert bad_edit.status_code == 400
    assert "Curriculum" in bad_edit.text or "split" in bad_edit.text

    good_edit = client.put(
        f"/api/v1/admin/exams/{exam_id}/questions/{qb_id}",
        headers=admin_hdrs,
        json={"question_text": "Updated: Read N and N separate integers, print their sum."},
    )
    assert good_edit.status_code == 200, good_edit.text

    reord = client.post(
        f"/api/v1/admin/exams/{exam_id}/question-bank/reorder",
        headers=admin_hdrs,
        json={"question_ids": [qb_id]},
    )
    assert reord.status_code == 200


def test_eleven_students_ten_proctored_one_non_proctored_runtime_isolation():
    admin_hdrs = _admin_headers()
    _configure_dummy_provider(admin_hdrs)

    b_res = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Cohort Eleven Batch", "course_name": "Python"},
    )
    assert b_res.status_code in (200, 201), b_res.text
    batch_id = b_res.json()["id"]

    student_ids = []
    student_creds = []
    for i in range(1, 12):
        uname = f"cohort11_s{i}"
        pwd = f"Pass!{100 + i}"
        sr = client.post(
            "/api/v1/admin/students",
            headers=admin_hdrs,
            json={
                "full_name": f"Cohort Student {i}",
                "username": uname,
                "email": f"{uname}@example.com",
                "password": pwd,
                "batch_ids": [batch_id],
            },
        )
        assert sr.status_code in (200, 201), sr.text
        student_ids.append(sr.json()["student"]["id"])
        student_creds.append((sr.json()["student"]["id"], uname, pwd))

    # Create Exam enabling Camera Proctoring for first 10 students, disabling for Student #11
    proctored_10 = student_ids[:10]
    disabled_11 = student_ids[10]
    topics = ["Print Statements", "Variables", "Operators", "if-else"]
    ex_res = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Mixed Camera Proctoring Exam",
            "course_name": "Python Programming",
            "coding_language": "python",
            "syllabus_topics": topics,
            "exam_date": datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat(),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 45,
            "total_marks": 4,
            "mcq_count": 2,
            "output_count": 0,
            "coding_count": 0,
            "easy_count": 2,
            "medium_count": 0,
            "hard_count": 0,
            "difficulty": "easy",
            "require_camera_proctoring": True,
            "proctor_copy_paste_restrict": True,
            "proctor_browser_visibility": True,
            "proctor_camera_disconnect_alert": True,
            "proctor_auto_submit_timer": True,
            "batch_ids": [batch_id],
            "student_ids": student_ids,
            "proctoring_student_ids": proctored_10,
        },
    )
    assert ex_res.status_code == 201, ex_res.text
    ex_body = ex_res.json()
    exam_id = ex_body["id"]
    assert len(ex_body["proctoring_enabled_student_ids"]) == 10
    assert ex_body["proctoring_disabled_student_ids"] == [disabled_11]

    # Mock LLM for bank generation and assemble papers + publish
    def _mock_bank_llm(*_args, **_kwargs):
        return json.dumps({
            "questions": [
                {
                    "topic": "Variables",
                    "difficulty": "easy",
                    "question_type": "mcq",
                    "question_text": "What does print(2 + 3) output?",
                    "code_snippet": "x = 2\ny = 3\nprint(x + y)",
                    "marks": 2,
                    "options": ["5", "23", "6", "Error"],
                    "correct_answer": "5",
                    "explanation": "2 + 3 equals 5.",
                },
                {
                    "topic": "Operators",
                    "difficulty": "easy",
                    "question_type": "mcq",
                    "question_text": "What does print(10 // 3) produce in Python?",
                    "code_snippet": "print(10 // 3)",
                    "marks": 2,
                    "options": ["3", "3.33", "1", "4"],
                    "correct_answer": "3",
                    "explanation": "Floor division 10 // 3 equals 3.",
                },
                {
                    "topic": "if-else",
                    "difficulty": "easy",
                    "question_type": "mcq",
                    "question_text": "Which keyword checks an alternate false branch?",
                    "code_snippet": "a = 5\nif a > 10:\n    print('A')\nelse:\n    print('B')",
                    "marks": 2,
                    "options": ["else", "then", "switch", "loop"],
                    "correct_answer": "else",
                    "explanation": "else handles the false branch.",
                },
            ]
        })

    with patch("app.ai.question_generator._call_llm_provider", side_effect=_mock_bank_llm):
        prep = client.post(
            f"/api/v1/admin/exams/{exam_id}/generate-papers",
            headers=admin_hdrs,
            json={"reserve_ratio": 1.0, "background": False},
        )
    assert prep.status_code == 200, prep.text
    assert prep.json()["papers_generated"] == 11

    pub = client.post(f"/api/v1/admin/exams/{exam_id}/status?new_status=scheduled", headers=admin_hdrs)
    assert pub.status_code == 200, pub.text

    # Read decrypted access codes directly for Student #1 (Camera ON) and Student #11 (Camera OFF)
    db = SessionLocal()
    try:
        c1 = db.query(ExamAccessCode).filter(ExamAccessCode.exam_id == exam_id, ExamAccessCode.student_id == student_ids[0]).first()
        c11 = db.query(ExamAccessCode).filter(ExamAccessCode.exam_id == exam_id, ExamAccessCode.student_id == disabled_11).first()
        code_1 = decrypt_secret(c1.code_encrypted)
        code_11 = decrypt_secret(c11.code_encrypted)
    finally:
        db.close()

    # Check Student #1 (Proctored)
    h1 = _student_headers(student_creds[0][1], student_creds[0][2])
    ins1 = client.get(f"/api/v1/student/exams/{exam_id}/instructions", headers=h1).json()
    assert ins1["require_camera_proctoring"] is True
    assert ins1["detect_multiple_faces"] is True

    st1 = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=h1,
        json={"access_code": code_1, "camera_consent_given": True},
    )
    assert st1.status_code == 200, st1.text
    att1_id = st1.json()["attempt_id"]
    assert st1.json()["require_camera_proctoring"] is True

    # Log multiple_faces with confidence_score on Student #1 -> admin reviews and confirms
    m1 = client.post(
        f"/api/v1/student/attempts/{att1_id}/monitoring",
        headers=h1,
        json={"event_type": "multiple_faces", "confidence_score": 0.92, "details": {"face_count": 2}},
    )
    assert m1.status_code == 200
    assert m1.json()["warning_count"] == 1
    assert m1.json()["flagged_for_review"] is True

    # Check Student #11 (Camera OFF — Non-Proctored)
    h11 = _student_headers(student_creds[10][1], student_creds[10][2])
    ins11 = client.get(f"/api/v1/student/exams/{exam_id}/instructions", headers=h11).json()
    assert ins11["require_camera_proctoring"] is False
    assert ins11["detect_no_face"] is False
    assert ins11["detect_multiple_faces"] is False

    st11 = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=h11,
        json={"access_code": code_11, "camera_consent_given": True},
    )
    assert st11.status_code == 200, st11.text
    att11_id = st11.json()["attempt_id"]
    assert st11.json()["require_camera_proctoring"] is False

    # Any accidental camera event for Student #11 MUST NOT record warnings
    m11_cam = client.post(
        f"/api/v1/student/attempts/{att11_id}/monitoring",
        headers=h11,
        json={"event_type": "face_missing", "confidence_score": 0.9},
    )
    assert m11_cam.status_code == 200
    assert m11_cam.json()["recorded"] is False
    assert m11_cam.json()["camera_status"] == "not_applicable"
    assert m11_cam.json()["warning_count"] == 0

    # Admin Proctoring Dashboard verifies 10 Proctored / 1 Non-Proctored split & confirms alert
    mon = client.get(f"/api/v1/admin/exams/{exam_id}/monitoring", headers=admin_hdrs)
    assert mon.status_code == 200, mon.text
    mon_body = mon.json()
    assert mon_body["summary"]["total_assigned"] == 11
    assert mon_body["summary"]["proctored_count"] == 10
    assert mon_body["summary"]["non_proctored_count"] == 1

    stu1_row = next(r for r in mon_body["attempts"] if r["attempt_id"] == att1_id)
    ev_id = stu1_row["events"][0]["id"]
    assert stu1_row["events"][0]["confidence_score"] == 0.92
    rev = client.post(
        f"/api/v1/admin/exams/{exam_id}/monitoring/events/{ev_id}/review",
        headers=admin_hdrs,
        json={"review_status": "confirmed", "review_notes": "Confirmed second face in frame."},
    )
    assert rev.status_code == 200
    assert rev.json()["review_status"] == "confirmed"


def test_curriculum_blocks_sys_stdin_and_untaught_string_indexing_methods():
    from app.ai.curriculum import validate_python_curriculum_ast

    selected = [
        "Print Statements",
        "Variables",
        "Data Types",
        "Type Casting",
        "Input and Output",
        "Operators",
        "if",
        "if-else",
        "for loop",
        "range()",
    ]
    ok_sys, err_sys = validate_python_curriculum_ast(
        "import sys\nn = int(sys.stdin.readline())\nprint(n)\n",
        selected,
    )
    assert ok_sys is False and "input()" in (err_sys or "")

    ok_idx, err_idx = validate_python_curriculum_ast(
        "s = input()\nrev = ''\nfor i in range(len(s) - 1, -1, -1):\n    rev += s[i]\nprint(rev)\n",
        selected,
    )
    assert ok_idx is False and "Strings" in (err_idx or "")

    ok_strip, err_strip = validate_python_curriculum_ast(
        "s = input().rstrip('\\n')\nprint(s)\n",
        selected,
    )
    assert ok_strip is False and "Strings" in (err_strip or "")

    ok_clean, err_clean = validate_python_curriculum_ast(
        "n = int(input())\nfor i in range(n):\n    print('Hello')\n",
        selected,
    )
    assert ok_clean is True and err_clean is None
