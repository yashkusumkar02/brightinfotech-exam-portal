"""Additional security, partial scoring, shortfall, and lifecycle edge-case tests."""

from datetime import date, datetime, timedelta, timezone
import os
import sys

from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"
os.environ["SANDBOX_MODE"] = "local_isolated"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import SessionLocal
from app.main import app
from app.models.models import ExamAccessCode

client = TestClient(app)


def _login_admin():
    r = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "teacher@brightinfotech.example", "password": "AdminSecret!123"},
    )
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_shortfall_notification_deactivated_student_and_expired_code():
    admin_hdrs = _login_admin()

    # Create student and immediately deactivate
    st = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Inactive Tester",
            "username": "inactive_u",
            "email": "inactive@student.example",
            "password": "StudentPass!9",
        },
    )
    assert st.status_code == 201
    st_id = st.json()["student"]["id"]

    deact = client.put(
        f"/api/v1/admin/students/{st_id}",
        headers=admin_hdrs,
        json={"is_active": False},
    )
    assert deact.status_code == 200

    blocked_login = client.post(
        "/api/v1/auth/student/login",
        json={"identifier": "inactive_u", "password": "StudentPass!9"},
    )
    assert blocked_login.status_code == 403

    # Reactivate for expired access code test
    client.put(f"/api/v1/admin/students/{st_id}", headers=admin_hdrs, json={"is_active": True})
    s_login = client.post(
        "/api/v1/auth/student/login",
        json={"identifier": "inactive_u", "password": "StudentPass!9"},
    )
    assert s_login.status_code == 200
    s_hdrs = {"Authorization": f"Bearer {s_login.json()['access_token']}"}

    # Reject invalid zero-question configuration with 400
    ex_zero = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Invalid Zero Question Exam",
            "course_name": "Python Programming",
            "student_ids": [st_id],
            "syllabus_topics": ["Variables"],
            "exam_date": str(date.today()),
            "start_time": "09:00:00",
            "end_time": "23:59:00",
            "duration_minutes": 30,
            "total_marks": 100,
            "passing_marks": 40,
            "mcq_count": 0,
            "difficulty": "medium",
        },
    )
    assert ex_zero.status_code == 400

    # Configure dummy AI provider & mock LLM so paper pre-generation succeeds cleanly
    client.put(
        "/api/v1/admin/settings",
        headers=admin_hdrs,
        json={"default_ai_provider": "groq", "ai_model": "llama-3.3-70b-versatile", "ai_api_key": "gsk_ShortfallEdgeTest12345"},
    )
    import json
    from unittest.mock import patch

    mock_mcq = json.dumps({
        "questions": [
            {
                "course_name": "Python Programming",
                "topic": "Variables",
                "difficulty": "medium",
                "question_type": "mcq",
                "question_text": "What is the type of 42 in Python?",
                "marks": 10,
                "options": ["int", "str", "float", "bool"],
                "correct_answer": "int",
            }
        ]
    })

    # Create valid exam, pre-generate paper, go live, issue code, then expire code in DB
    ex_short = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Expiry & Lock Check Exam",
            "course_name": "Python Programming",
            "student_ids": [st_id],
            "syllabus_topics": ["Variables"],
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 30,
            "total_marks": 10,
            "passing_marks": 4,
            "mcq_count": 1,
            "difficulty": "medium",
        },
    )
    assert ex_short.status_code == 201
    ex_short_id = ex_short.json()["id"]
    with patch("app.ai.question_generator._call_llm_provider", lambda *_a, **_kw: mock_mcq):
        prep = client.post(f"/api/v1/admin/exams/{ex_short_id}/generate-papers", headers=admin_hdrs, json={"background": False})
        assert prep.status_code == 200 and prep.json()["papers_ready"] is True
    assert client.post(f"/api/v1/admin/exams/{ex_short_id}/status?new_status=live", headers=admin_hdrs).status_code == 200

    # Lock check: cannot change duration once exam is live
    lock_resp = client.put(
        f"/api/v1/admin/exams/{ex_short_id}",
        headers=admin_hdrs,
        json={"duration_minutes": 120},
    )
    assert lock_resp.status_code == 400

    raw_code = client.get(f"/api/v1/admin/exams/{ex_short_id}/codes", headers=admin_hdrs).json()["codes"][0]["access_code"]

    db = SessionLocal()
    try:
        rec = db.query(ExamAccessCode).filter(ExamAccessCode.exam_id == ex_short_id, ExamAccessCode.student_id == st_id).first()
        rec.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()
    finally:
        db.close()

    exp_start = client.post(
        f"/api/v1/student/exams/{ex_short_id}/start",
        headers=s_hdrs,
        json={"access_code": raw_code, "camera_consent_given": True},
    )
    assert exp_start.status_code == 403
    assert "expired" in exp_start.json()["detail"].lower()


def test_partial_coding_marks_and_no_microphone_in_frontend(monkeypatch):
    admin_hdrs = _login_admin()

    client.put(
        "/api/v1/admin/settings",
        headers=admin_hdrs,
        json={"default_ai_provider": "groq", "ai_model": "llama-3.3-70b-versatile", "ai_api_key": "gsk_PartialCodingTest123456"},
    )
    import json
    monkeypatch.setattr(
        "app.ai.question_generator._call_llm_provider",
        lambda *_a, **_kw: json.dumps({
            "questions": [
                {
                    "course_name": "Python Programming",
                    "topic": "Functions",
                    "difficulty": "easy",
                    "question_type": "coding",
                    "question_text": "Double the input integer except return 0 for negative.",
                    "marks": 8,
                    "starter_code": "n = int(input())\n",
                    "public_test_cases": [{"input": "5\n", "expected_output": "10", "weight": 1.0}],
                    "hidden_test_cases": [{"input": "-3\n", "expected_output": "0", "weight": 3.0}],
                }
            ]
        }),
    )

    st = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Partial Scorer",
            "username": "partial_s",
            "email": "partial@student.example",
            "password": "StudentPass!5",
        },
    )
    st_id = st.json()["student"]["id"]
    s_hdrs = {"Authorization": f"Bearer {client.post('/api/v1/auth/student/login', json={'identifier': 'partial_s', 'password': 'StudentPass!5'}).json()['access_token']}"}

    ex = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Coding Partial Test",
            "course_name": "Python Programming",
            "student_ids": [st_id],
            "syllabus_topics": ["Functions"],
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 30,
            "total_marks": 8,
            "passing_marks": 4,
            "coding_count": 1,
            "difficulty": "easy",
        },
    )
    ex_id = ex.json()["id"]
    assert client.post(f"/api/v1/admin/exams/{ex_id}/generate-papers", headers=admin_hdrs, json={"background": False}).status_code == 200
    assert client.post(f"/api/v1/admin/exams/{ex_id}/status?new_status=live", headers=admin_hdrs).status_code == 200
    code = client.get(f"/api/v1/admin/exams/{ex_id}/codes", headers=admin_hdrs).json()["codes"][0]["access_code"]

    start = client.post(f"/api/v1/student/exams/{ex_id}/start", headers=s_hdrs, json={"access_code": code, "camera_consent_given": True})
    att_id = start.json()["attempt_id"]
    q_id = start.json()["questions"][0]["question_id"]

    # Code passes public test (5 -> 10, weight 1) but fails hidden test (-3 -> -6 != 0, weight 3)
    partial_code = "n = int(input())\nprint(n * 2)"
    eval_res = client.post(
        f"/api/v1/student/attempts/{att_id}/submit-code",
        headers=s_hdrs,
        json={"question_id": q_id, "source_code": partial_code},
    )
    assert eval_res.status_code == 200
    assert eval_res.json()["passed_tests"] == 1
    assert eval_res.json()["total_tests"] == 2

    client.post(f"/api/v1/student/attempts/{att_id}/submit", headers=s_hdrs)
    client.post(f"/api/v1/admin/exams/{ex_id}/release-results?released=true", headers=admin_hdrs)
    res = client.get(f"/api/v1/student/results/{att_id}", headers=s_hdrs)
    assert res.status_code == 200
    assert res.json()["coding_score"] == 2.0  # (1 / 4) * 8 = 2.0

    # Verify frontend never requests audio: true
    frontend_src = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "src"))
    for root_dir, _, files in os.walk(frontend_src):
        for fname in files:
            if fname.endswith((".ts", ".tsx")):
                with open(os.path.join(root_dir, fname), encoding="utf-8") as fh:
                    text = fh.read()
                assert "audio: true" not in text

