"""End-to-end backend tests for DRISHTI Practice Arena (Admin, Batch Assignments, Sandbox Execution, Hints, Analytics & Isolation)."""

import os
import sys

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


def test_practice_arena_end_to_end_visibility_execution_and_analytics():
    admin_hdrs = _admin_headers()

    # Create two batches and two students in different batches
    b_a = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Practice Batch A", "course_name": "Python"},
    )
    assert b_a.status_code in (200, 201), b_a.text
    batch_a_id = b_a.json()["id"]

    b_b = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Practice Batch B", "course_name": "Python"},
    )
    assert b_b.status_code in (200, 201), b_b.text
    batch_b_id = b_b.json()["id"]

    s_a = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Practice Student A",
            "username": "prac_stu_a",
            "email": "prac.a@example.com",
            "password": "PassWord123!",
            "batch_ids": [batch_a_id],
        },
    )
    assert s_a.status_code in (200, 201), s_a.text

    s_b = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Practice Student B",
            "username": "prac_stu_b",
            "email": "prac.b@example.com",
            "password": "PassWord123!",
            "batch_ids": [batch_b_id],
        },
    )
    assert s_b.status_code in (200, 201), s_b.text

    hdr_a = {
        "Authorization": f"Bearer {client.post('/api/v1/auth/student/login', json={'identifier': 'prac_stu_a', 'password': 'PassWord123!'}).json()['access_token']}"
    }
    hdr_b = {
        "Authorization": f"Bearer {client.post('/api/v1/auth/student/login', json={'identifier': 'prac_stu_b', 'password': 'PassWord123!'}).json()['access_token']}"
    }

    # 1. Admin creates a DRAFT question first -> invisible to students
    draft_res = client.post(
        "/api/v1/admin/practice/questions",
        headers=admin_hdrs,
        json={
            "title": "Even or Odd Checker",
            "language": "python",
            "topic": "Conditional Statements",
            "difficulty": "easy",
            "description": "Read integer n and print Even or Odd.",
            "input_format": "Single integer n",
            "output_format": "Even or Odd",
            "constraints": "-1000 <= n <= 1000",
            "example_input": "4",
            "example_output": "Even",
            "explanation": "4 % 2 == 0 so it prints Even.",
            "starter_code": "n = int(input())\n",
            "status": "draft",
            "batch_ids": [batch_a_id],
            "hints": [
                {"hint_text": "Use the % modulus operator."},
                {"hint_text": "Check if n % 2 == 0."},
            ],
            "test_cases": [
                {"input_data": "4", "expected_output": "Even", "is_hidden": False},
                {"input_data": "7", "expected_output": "Odd", "is_hidden": True},
                {"input_data": "99", "expected_output": "Odd_Secret_Check", "is_hidden": True},
            ],
        },
    )
    assert draft_res.status_code == 201, draft_res.text
    q_id = draft_res.json()["id"]

    # Draft must NOT be visible or accessible to Student A
    list_a_draft = client.get("/api/v1/student/practice/questions", headers=hdr_a).json()
    assert not any(q["id"] == q_id for q in list_a_draft["questions"])
    assert client.get(f"/api/v1/student/practice/questions/{q_id}", headers=hdr_a).status_code == 403

    # Update hidden test #2 back to real expected 'Odd' and publish for Batch A only
    upd = client.put(
        f"/api/v1/admin/practice/questions/{q_id}",
        headers=admin_hdrs,
        json={
            "title": "Even or Odd Checker",
            "language": "python",
            "topic": "Conditional Statements",
            "difficulty": "easy",
            "description": "Read integer n and print Even or Odd.",
            "starter_code": "n = int(input())\n",
            "status": "published",
            "batch_ids": [batch_a_id],
            "hints": [
                {"hint_text": "Use the % modulus operator."},
                {"hint_text": "Check if n % 2 == 0."},
            ],
            "test_cases": [
                {"input_data": "4", "expected_output": "Even", "is_hidden": False},
                {"input_data": "777", "expected_output": "Odd", "is_hidden": True},
            ],
        },
    )
    assert upd.status_code == 200

    # Student B (different batch) still CANNOT access it!
    list_b = client.get("/api/v1/student/practice/questions", headers=hdr_b).json()
    assert not any(q["id"] == q_id for q in list_b["questions"])
    assert client.get(f"/api/v1/student/practice/questions/{q_id}", headers=hdr_b).status_code == 403
    assert client.post(f"/api/v1/student/practice/questions/{q_id}/submit", headers=hdr_b, json={"code": "print('Even')"}).status_code == 403

    # Student A sees the question & public test only (hidden '777' input NEVER exposed)
    detail_a = client.get(f"/api/v1/student/practice/questions/{q_id}", headers=hdr_a)
    assert detail_a.status_code == 200
    assert "777" not in detail_a.text
    assert len(detail_a.json()["question"]["public_test_cases"]) == 1
    assert detail_a.json()["question"]["total_hints"] == 2
    assert len(detail_a.json()["question"]["revealed_hints"]) == 0

    # Progressive Hints: reveal 1 at a time
    h1 = client.post(f"/api/v1/student/practice/questions/{q_id}/hints/reveal", headers=hdr_a)
    assert h1.status_code == 200
    assert h1.json()["hints_revealed"] == 1
    assert len(h1.json()["revealed_hints"]) == 1

    # Run Code with Custom Stdin -> status becomes in_progress, NOT completed
    run_res = client.post(
        f"/api/v1/student/practice/questions/{q_id}/run",
        headers=hdr_a,
        json={"code": "n = int(input())\nprint(n * 2)", "stdin_input": "5"},
    )
    assert run_res.status_code == 200
    assert run_res.json()["stdout"].strip() == "10"
    assert run_res.json()["completion_status"] == "in_progress"

    # Run Test Cases against public test (still NOT completed, no hidden leak)
    test_res = client.post(
        f"/api/v1/student/practice/questions/{q_id}/test",
        headers=hdr_a,
        json={"code": "n = int(input())\nprint('Even' if n % 2 == 0 else 'Odd')"},
    )
    assert test_res.status_code == 200
    assert test_res.json()["passed_test_cases"] == 1
    assert test_res.json()["completion_status"] == "in_progress"
    assert "777" not in test_res.text

    # Submit Wrong Answer first (hardcoded 'Even' passes public '4' but fails hidden '777') -> Wrong Answer
    wrong_sub = client.post(
        f"/api/v1/student/practice/questions/{q_id}/submit",
        headers=hdr_a,
        json={"code": "print('Even')"},
    )
    assert wrong_sub.status_code == 200
    assert wrong_sub.json()["submission_status"] == "Wrong Answer"
    assert wrong_sub.json()["passed_test_cases"] == 1
    assert wrong_sub.json()["total_test_cases"] == 2
    assert wrong_sub.json()["completion_status"] == "in_progress"
    assert "777" not in wrong_sub.text

    # Retry with Syntax Error -> Compilation Error
    syn_sub = client.post(
        f"/api/v1/student/practice/questions/{q_id}/submit",
        headers=hdr_a,
        json={"code": "if True print('x')"},
    )
    assert syn_sub.status_code == 200
    assert syn_sub.json()["submission_status"] == "Compilation Error"

    # Retry with Correct Solution -> Accepted & Completed!
    ok_sub = client.post(
        f"/api/v1/student/practice/questions/{q_id}/submit",
        headers=hdr_a,
        json={"code": "n = int(input())\nprint('Even' if n % 2 == 0 else 'Odd')"},
    )
    assert ok_sub.status_code == 200
    assert ok_sub.json()["submission_status"] == "Accepted"
    assert ok_sub.json()["passed_test_cases"] == 2
    assert ok_sub.json()["completion_status"] == "completed"
    assert ok_sub.json()["attempts_count"] == 3

    # Student Submission History shows all 3 attempts
    subs_list = client.get("/api/v1/student/practice/submissions", headers=hdr_a)
    assert subs_list.status_code == 200
    assert len(subs_list.json()) >= 3

    # Admin Views Submissions & Practice Analytics
    adm_subs = client.get(f"/api/v1/admin/practice/questions/{q_id}/submissions", headers=admin_hdrs)
    assert adm_subs.status_code == 200
    assert len(adm_subs.json()["submissions"]) == 3

    analytics = client.get(f"/api/v1/admin/practice/analytics?batch_id={batch_a_id}", headers=admin_hdrs)
    assert analytics.status_code == 200
    adata = analytics.json()
    assert adata["summary"]["completed_questions"] >= 1
    assert any(st["student_code"] for st in adata["student_activity"])
    assert any(b["batch_id"] == batch_a_id for b in adata["batch_performance"])

    # Practice Arena does NOT create ExamAttempt rows
    db = SessionLocal()
    try:
        # Ensure zero exam attempts belong to Prac Student A
        from app.models.models import Student

        sa_row = db.query(Student).filter(Student.username == "prac_stu_a").first()
        assert db.query(ExamAttempt).filter(ExamAttempt.student_id == sa_row.id).count() == 0
    finally:
        db.close()

    # Admin Unpublish hides it again
    unpub = client.post(f"/api/v1/admin/practice/questions/{q_id}/unpublish", headers=admin_hdrs)
    assert unpub.status_code == 200
    assert unpub.json()["status"] == "draft"
    assert client.get(f"/api/v1/student/practice/questions/{q_id}", headers=hdr_a).status_code == 403
