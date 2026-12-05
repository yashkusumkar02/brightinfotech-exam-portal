"""End-to-end backend, security, AI validation, allocation, sandbox, and evaluation tests."""

from datetime import date, datetime, time, timedelta, timezone
import io
import json
import os
import sys

import pytest
from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"
os.environ["SANDBOX_MODE"] = "local_isolated"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import SessionLocal
from app.main import app
from app.models.models import ExamAttempt

client = TestClient(app)


def _admin_headers():
    resp = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "teacher@brightinfotech.example", "password": "AdminSecret!123"},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_health_and_branding():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"
    b = client.get("/api/v1/auth/branding")
    assert b.status_code == 200
    assert b.json()["institute_name"] == "BrightInfoTech"


def test_full_exam_lifecycle_and_security(monkeypatch):
    admin_hdrs = _admin_headers()

    # 1. Create Batch
    batch_resp = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Python Morning Batch A", "course_name": "Python Programming"},
    )
    assert batch_resp.status_code == 201
    batch_id = batch_resp.json()["id"]

    # 2. Create 2 Students + CSV Import 1 Student
    s1 = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Aarav Sharma",
            "username": "aarav_s",
            "email": "aarav@student.example",
            "password": "StudentPass!1",
            "batch_ids": [batch_id],
        },
    )
    assert s1.status_code == 201
    s1_id = s1.json()["student"]["id"]

    s2 = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Priya Patel",
            "username": "priya_p",
            "email": "priya@student.example",
            "password": "StudentPass!2",
            "batch_ids": [batch_id],
        },
    )
    assert s2.status_code == 201
    s2_id = s2.json()["student"]["id"]

    csv_data = "full_name,username,email,phone\nRohan Verma,rohan_v,rohan@student.example,9999999999\n"
    csv_resp = client.post(
        f"/api/v1/admin/students/import-csv?batch_id={batch_id}",
        headers=admin_hdrs,
        files={"file": ("students.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")},
    )
    assert csv_resp.status_code == 200
    assert csv_resp.json()["created_count"] == 1

    # 3. AI Prompt Parsing & Mocked AI Question Generation + Approval
    sample_prompt = """Course: Python Programming
Completed Topics:
1. Variables
2. Conditional Statements
3. For Loops
Difficulty: Medium
MCQ: 2
Output-Based: 1
Debugging: 1
Coding Questions: 1
Total Marks: 10
Duration: 30 Minutes"""

    parsed = client.post(
        "/api/v1/admin/questions/ai/parse-prompt",
        headers=admin_hdrs,
        json={"syllabus_prompt": sample_prompt},
    )
    assert parsed.status_code == 200
    assert parsed.json()["completed_topics"] == ["Variables", "Conditional Statements", "For Loops"]

    mock_ai_json = {
        "questions": [
            {
                "course_name": "Python Programming",
                "topic": "Variables",
                "difficulty": "medium",
                "question_type": "mcq",
                "question_text": "Which keyword is NOT a valid variable name in Python?",
                "code_snippet": None,
                "marks": 2,
                "options": ["my_var", "_count", "class", "value2"],
                "correct_answer": "class",
                "explanation": "class is a reserved keyword.",
                "starter_code": None,
                "public_test_cases": [],
                "hidden_test_cases": [],
            },
            {
                "course_name": "Python Programming",
                "topic": "For Loops",
                "difficulty": "medium",
                "question_type": "mcq",
                "question_text": "What does range(3) yield?",
                "code_snippet": None,
                "marks": 2,
                "options": ["0, 1, 2", "1, 2, 3", "0, 1, 2, 3", "1, 2"],
                "correct_answer": "0, 1, 2",
                "explanation": "range(3) starts at 0 and stops before 3.",
                "starter_code": None,
                "public_test_cases": [],
                "hidden_test_cases": [],
            },
            {
                "course_name": "Python Programming",
                "topic": "Variables",
                "difficulty": "medium",
                "question_type": "mcq",
                "question_text": "What is the type of 5 / 2 in Python 3?",
                "code_snippet": None,
                "marks": 2,
                "options": ["int", "float", "str", "bool"],
                "correct_answer": "float",
                "explanation": "Single slash division returns float.",
                "starter_code": None,
                "public_test_cases": [],
                "hidden_test_cases": [],
            },
            {
                "course_name": "Python Programming",
                "topic": "Conditional Statements",
                "difficulty": "medium",
                "question_type": "output_based",
                "question_text": "What will this code print?",
                "code_snippet": "x = 7\nprint('A' if x > 5 else 'B')",
                "marks": 2,
                "options": ["A", "B", "7", "Error"],
                "correct_answer": "A",
                "explanation": "7 > 5 is True.",
                "starter_code": None,
                "public_test_cases": [],
                "hidden_test_cases": [],
            },
            {
                "course_name": "Python Programming",
                "topic": "For Loops",
                "difficulty": "medium",
                "question_type": "output_based",
                "question_text": "What output does this range loop snippet produce?",
                "code_snippet": "for i in range(3):\n    print(i, end='')",
                "marks": 2,
                "options": ["012", "123", "0123", "Error"],
                "correct_answer": "012",
                "explanation": "range(3) yields 0, 1, 2.",
                "starter_code": None,
                "public_test_cases": [],
                "hidden_test_cases": [],
            },
            {
                "course_name": "Python Programming",
                "topic": "Conditional Statements",
                "difficulty": "medium",
                "question_type": "coding",
                "question_text": "Read an integer and print Even or Odd.",
                "code_snippet": None,
                "marks": 4,
                "options": [],
                "correct_answer": None,
                "explanation": "Use modulo 2.",
                "starter_code": "n = int(input())\n",
                "public_test_cases": [{"input": "10\n", "expected_output": "Even", "weight": 1.0}],
                "hidden_test_cases": [
                    {"input": "7\n", "expected_output": "Odd", "weight": 1.0},
                    {"input": "0\n", "expected_output": "Even", "weight": 2.0},
                ],
            },
        ]
    }
    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", lambda *_args, **_kw: json.dumps(mock_ai_json))

    gen_resp = client.post(
        "/api/v1/admin/questions/ai/generate",
        headers=admin_hdrs,
        json={
            "course_name": "Python Programming",
            "completed_topics": ["Variables", "Conditional Statements", "For Loops"],
            "difficulty": "medium",
            "mcq_count": 3,
            "output_count": 2,
            "coding_count": 1,
            "total_marks": 14,
        },
    )
    assert gen_resp.status_code == 200, gen_resp.text
    generated = gen_resp.json()["questions"]
    assert len(generated) == 6

    approve_resp = client.post(
        "/api/v1/admin/questions/ai/approve",
        headers=admin_hdrs,
        json={"questions": generated},
    )
    assert approve_resp.status_code == 200, approve_resp.text

    # Save an AI key on Settings for on-demand start exam generation
    client.put(
        "/api/v1/admin/settings",
        headers=admin_hdrs,
        json={"default_ai_provider": "groq", "ai_model": "llama-3.3-70b-versatile", "ai_api_key": "gsk_TestOnDemandKey1234567890"},
    )

    # 4. Create Exam & Publish (On-Demand AI mode - 0 pre-generated questions)
    exam_resp = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Python Midterm Test",
            "course_name": "Python Programming",
            "batch_id": batch_id,
            "syllabus_topics": ["Variables", "Conditional Statements", "For Loops"],
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 45,
            "total_marks": 10,
            "passing_marks": 4,
            "mcq_count": 1,
            "output_count": 2,
            "coding_count": 1,
            "difficulty": "medium",
            "negative_marking_enabled": True,
            "negative_marks_per_wrong": 0.5,
        },
    )
    assert exam_resp.status_code == 201, exam_resp.text
    exam_id = exam_resp.json()["id"]

    # Prepare dynamic mock before calling Admin pre-generation
    call_counter = {"n": 0}

    def _dynamic_ai_mock(*_args, **_kw):
        call_counter["n"] += 1
        idx = call_counter["n"]
        alt_mcqs = [
            ("Which keyword is reserved in Python?", ["my_var", "_count", "class", "value2"], "class"),
            ("Which built-in function returns the length of a list?", ["size()", "len()", "count()", "length()"], "len()"),
            ("How do you start a dictionary literal in Python?", ["{}", "[]", "()", "<>"], "{}"),
        ]
        alt_coding = [
            ("Read an integer and print Even or Odd (case #1).", [{"input": "10\n", "expected_output": "Even", "weight": 1.0}], [{"input": "7\n", "expected_output": "Odd", "weight": 1.0}, {"input": "0\n", "expected_output": "Even", "weight": 2.0}]),
            ("Read an integer and print Even or Odd (case #2).", [{"input": "12\n", "expected_output": "Even", "weight": 1.0}], [{"input": "9\n", "expected_output": "Odd", "weight": 1.0}, {"input": "4\n", "expected_output": "Even", "weight": 2.0}]),
            ("Read an integer and print Even or Odd (case #3).", [{"input": "14\n", "expected_output": "Even", "weight": 1.0}], [{"input": "3\n", "expected_output": "Odd", "weight": 1.0}, {"input": "8\n", "expected_output": "Even", "weight": 2.0}]),
        ]
        mcq_q, mcq_opts, mcq_ans = alt_mcqs[(idx - 1) % len(alt_mcqs)]
        code_q, pub_tc, hid_tc = alt_coding[(idx - 1) % len(alt_coding)]
        return json.dumps({
            "questions": [
                {
                    "course_name": "Python Programming",
                    "topic": "Variables",
                    "difficulty": "medium",
                    "question_type": "mcq",
                    "question_text": mcq_q,
                    "code_snippet": None,
                    "marks": 2,
                    "options": mcq_opts,
                    "correct_answer": mcq_ans,
                    "explanation": "Standard Python semantics.",
                },
                {
                    "course_name": "Python Programming",
                    "topic": "Conditional Statements",
                    "difficulty": "medium",
                    "question_type": "output_based",
                    "question_text": f"Evaluate conditional expression #{idx} and select printed output.",
                    "code_snippet": f"x = {5 + idx * 3}\nprint('ALPHA_{idx}' if x > 5 else 'BETA')",
                    "marks": 2,
                    "options": [f"ALPHA_{idx}", "BETA", "7", "Error"],
                    "correct_answer": f"ALPHA_{idx}",
                    "explanation": "x > 5 evaluates True.",
                },
                {
                    "course_name": "Python Programming",
                    "topic": "For Loops",
                    "difficulty": "medium",
                    "question_type": "output_based",
                    "question_text": f"Trace loop range sum variation #{idx}.",
                    "code_snippet": f"print(sum(range({3 + (idx % 3)})))",
                    "marks": 2,
                    "options": [str(sum(range(3 + (idx % 3)))), "99", "0", "Error"],
                    "correct_answer": str(sum(range(3 + (idx % 3)))),
                    "explanation": "Sum of range values.",
                },
                {
                    "course_name": "Python Programming",
                    "topic": "Conditional Statements",
                    "difficulty": "medium",
                    "question_type": "coding",
                    "question_text": code_q,
                    "marks": 4,
                    "options": [],
                    "starter_code": "n = int(input())\n",
                    "public_test_cases": pub_tc,
                    "hidden_test_cases": hid_tc,
                },
            ]
        })

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _dynamic_ai_mock)

    gen_papers = client.post(
        f"/api/v1/admin/exams/{exam_id}/generate-papers",
        headers=admin_hdrs,
        json={"background": False},
    )
    assert gen_papers.status_code == 200, gen_papers.text

    # Publish Exam as Live & Issue Access Codes
    pub = client.post(f"/api/v1/admin/exams/{exam_id}/status?new_status=live", headers=admin_hdrs)
    assert pub.status_code == 200, pub.text

    codes_resp = client.get(f"/api/v1/admin/exams/{exam_id}/codes", headers=admin_hdrs)
    assert codes_resp.status_code == 200
    dispatches = {d["student_id"]: d for d in codes_resp.json()["codes"]}
    s1_code = dispatches[s1_id]["access_code"]
    s2_code = dispatches[s2_id]["access_code"]
    assert s1_code != s2_code

    # Student start exam MUST make zero external AI calls!
    monkeypatch.setattr(
        "app.ai.question_generator._call_llm_provider",
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("No AI generation allowed on student start")),
    )

    # 5. Student Login & Security Authorization Checks
    s1_login = client.post(
        "/api/v1/auth/student/login",
        json={"identifier": "aarav_s", "password": "StudentPass!1"},
    )
    assert s1_login.status_code == 200
    s1_hdrs = {"Authorization": f"Bearer {s1_login.json()['access_token']}"}

    # Student CANNOT access Admin APIs
    assert client.get("/api/v1/admin/overview", headers=s1_hdrs).status_code == 403
    assert client.get("/api/v1/admin/questions", headers=s1_hdrs).status_code == 403

    # Wrong / another student's access code is rejected
    bad_start = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s1_hdrs,
        json={"access_code": s2_code, "camera_consent_given": True},
    )
    assert bad_start.status_code == 403

    # Camera consent required
    no_cam = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s1_hdrs,
        json={"access_code": s1_code, "camera_consent_given": False},
    )
    assert no_cam.status_code == 400

    # Valid start!
    start_resp = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s1_hdrs,
        json={"access_code": s1_code, "camera_consent_given": True},
    )
    assert start_resp.status_code == 200, start_resp.text
    attempt_id = start_resp.json()["attempt_id"]
    questions = start_resp.json()["questions"]
    assert len(questions) == 4

    # Verify hidden answers & hidden test cases are NOT exposed
    raw_start_text = json.dumps(start_resp.json())
    assert "correct_answer" not in raw_start_text
    assert "hidden_test_cases" not in raw_start_text
    assert "explanation" not in raw_start_text

    # Student 2 cannot access Student 1's attempt
    s2_login = client.post("/api/v1/auth/student/login", json={"identifier": "priya_p", "password": "StudentPass!2"})
    s2_hdrs = {"Authorization": f"Bearer {s2_login.json()['access_token']}"}
    assert client.get(f"/api/v1/student/attempts/{attempt_id}/paper", headers=s2_hdrs).status_code == 404

    # 6. Sandbox Security & Python Code Execution + Weighted Evaluation
    coding_q = next(q for q in questions if q["question_type"] == "coding")

    # Security policy blocks `import os`
    blocked_run = client.post(
        f"/api/v1/student/attempts/{attempt_id}/run-code",
        headers=s1_hdrs,
        json={"question_id": coding_q["question_id"], "source_code": "import os\nprint(os.getcwd())", "stdin_input": ""},
    )
    assert blocked_run.status_code == 200
    assert blocked_run.json()["status"] == "blocked"

    # Valid Python code run with input()
    good_code = "n = int(input())\nprint('Even' if n % 2 == 0 else 'Odd')"
    good_run = client.post(
        f"/api/v1/student/attempts/{attempt_id}/run-code",
        headers=s1_hdrs,
        json={"question_id": coding_q["question_id"], "source_code": good_code, "stdin_input": "10\n"},
    )
    assert good_run.status_code == 200
    assert good_run.json()["stdout"].strip() == "Even"

    # Submit coding answer -> runs 1 public + 2 hidden tests
    submit_code_resp = client.post(
        f"/api/v1/student/attempts/{attempt_id}/submit-code",
        headers=s1_hdrs,
        json={"question_id": coding_q["question_id"], "source_code": good_code},
    )
    assert submit_code_resp.status_code == 200
    assert submit_code_resp.json()["total_tests"] == 3
    assert submit_code_resp.json()["passed_tests"] == 3
    # Only public test case details returned to student
    assert len(submit_code_resp.json()["public_test_results"]) == 1

    # Save objective answers + monitoring event
    for q in questions:
        if q["question_type"] in ("mcq", "output_based"):
            ans_resp = client.post(
                f"/api/v1/student/attempts/{attempt_id}/answers",
                headers=s1_hdrs,
                json={"question_id": q["question_id"], "selected_option": q["options"][0], "visited": True},
            )
            assert ans_resp.status_code == 200

    mon_resp = client.post(
        f"/api/v1/student/attempts/{attempt_id}/monitoring",
        headers=s1_hdrs,
        json={"event_type": "tab_switch", "details": {"count": 1}},
    )
    assert mon_resp.status_code == 200
    assert mon_resp.json()["warning_count"] == 1

    # Submit exam + duplicate submission idempotency
    sub1 = client.post(f"/api/v1/student/attempts/{attempt_id}/submit", headers=s1_hdrs)
    assert sub1.status_code == 200
    assert sub1.json()["already_submitted"] is False

    sub2 = client.post(f"/api/v1/student/attempts/{attempt_id}/submit", headers=s1_hdrs)
    assert sub2.status_code == 200
    assert sub2.json()["already_submitted"] is True

    # Results hidden from student until Admin releases them
    assert client.get(f"/api/v1/student/results/{attempt_id}", headers=s1_hdrs).status_code == 403

    # Admin releases results -> Student can view and download PDF
    rel = client.post(f"/api/v1/admin/exams/{exam_id}/release-results?released=true", headers=admin_hdrs)
    assert rel.status_code == 200

    res_detail = client.get(f"/api/v1/student/results/{attempt_id}", headers=s1_hdrs)
    assert res_detail.status_code == 200
    assert res_detail.json()["coding_score"] > 0

    pdf_resp = client.get(f"/api/v1/student/results/{attempt_id}/pdf", headers=s1_hdrs)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF")

    # Late submission test on Student 2
    s2_start = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s2_hdrs,
        json={"access_code": s2_code, "camera_consent_given": True},
    )
    assert s2_start.status_code == 200
    s2_att_id = s2_start.json()["attempt_id"]

    db = SessionLocal()
    try:
        att2 = db.query(ExamAttempt).filter(ExamAttempt.id == s2_att_id).first()
        att2.expires_at = datetime.now(timezone.utc) - timedelta(minutes=2)
        db.commit()
    finally:
        db.close()

    late_sub = client.post(f"/api/v1/student/attempts/{s2_att_id}/submit", headers=s2_hdrs)
    assert late_sub.status_code == 400
    assert "Late submission rejected" in late_sub.json()["detail"]
