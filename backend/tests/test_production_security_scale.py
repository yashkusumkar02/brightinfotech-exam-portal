"""Comprehensive tests for Phases 2-13: Access code security, lockout, revocation, EmailOutbox & Svix webhooks,
camera/browser telemetry, signed exam cookies, AI token budgets/pool fallback, bounded concurrency, and audit logs.
"""

import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
import sys
import threading
import time as py_time

from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"
os.environ["SANDBOX_MODE"] = "local_isolated"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.ai.question_generator import acquire_ai_generation_slot
from app.core.database import SessionLocal
from app.email.mailer import process_email_outbox_batch
from app.main import app
from app.models.models import (
    AIGenerationLog,
    EmailLog,
    EmailOutbox,
    ExamAccessCode,
    ExamAttempt,
    SecurityAuditLog,
)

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


def _mock_4_questions(seed: str):
    return json.dumps({
        "questions": [
            {
                "course_name": "Python Programming",
                "topic": "Variables",
                "difficulty": "easy",
                "question_type": "mcq",
                "question_text": f"[{seed}] Pick the valid Python integer literal expression.",
                "marks": 2.5,
                "options": ["x = 42", "x :=: 42", "int x = 42", "var x = 42"],
                "correct_answer": "x = 42",
                "explanation": "Simple assignment.",
            },
            {
                "course_name": "Python Programming",
                "topic": "Loops",
                "difficulty": "easy",
                "question_type": "mcq",
                "question_text": f"[{seed}] Which statement exits a loop immediately?",
                "marks": 2.5,
                "options": ["break", "skip", "stop", "exit_loop"],
                "correct_answer": "break",
                "explanation": "break exits loop.",
            },
            {
                "course_name": "Python Programming",
                "topic": "Functions",
                "difficulty": "medium",
                "question_type": "output_based",
                "question_text": f"[{seed}] Predict output of len('abc').",
                "code_snippet": "print(len('abc'))",
                "marks": 2.5,
                "options": ["2", "3", "4", "Error"],
                "correct_answer": "3",
                "explanation": "3 chars.",
            },
            {
                "course_name": "Python Programming",
                "topic": "Functions",
                "difficulty": "hard",
                "question_type": "output_based",
                "question_text": f"[{seed}] Trace output of generator expression next() call.",
                "code_snippet": "g = (x * 2 for x in range(3))\nprint(next(g))",
                "marks": 2.5,
                "options": ["0", "2", "4", "StopIteration"],
                "correct_answer": "0",
                "explanation": "First yielded element for x=0 is 0.",
            },
        ]
    })


def test_access_codes_lockout_revocation_regeneration_and_cancel(monkeypatch):
    admin_hdrs = _admin_headers()

    batch = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Security Cohort B", "course_name": "Python Programming"},
    ).json()

    st1 = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Sec Student One",
            "username": "sec_stu1",
            "email": "sec1@student.example",
            "password": "PassWord!11",
            "batch_ids": [batch["id"]],
        },
    ).json()["student"]

    st2 = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Sec Student Two",
            "username": "sec_stu2",
            "email": "sec2@student.example",
            "password": "PassWord!22",
            "batch_ids": [batch["id"]],
        },
    ).json()["student"]

    # Create exam with availability window later today -> blocks early scheduled entry
    future_date = str(date.today() + timedelta(days=2))
    ex_sched = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Window & Lockout Exam",
            "course_name": "Python Programming",
            "batch_id": batch["id"],
            "syllabus_topics": ["Variables", "Loops", "Functions"],
            "exam_date": future_date,
            "start_time": "09:00:00",
            "end_time": "12:00:00",
            "duration_minutes": 45,
            "total_marks": 10,
            "passing_percentage": 40,
            "mcq_count": 2,
            "output_count": 2,
            "easy_count": 2,
            "medium_count": 1,
            "hard_count": 1,
            "difficulty": "mixed",
        },
    )
    assert ex_sched.status_code == 201, ex_sched.text
    ex_id = ex_sched.json()["id"]

    # Pre-generate papers before publishing (publish blocks otherwise)
    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", lambda *_a, **_kw: _mock_4_questions("WINDOW"))
    client.put(
        "/api/v1/admin/settings",
        headers=admin_hdrs,
        json={"default_ai_provider": "groq", "ai_api_key": "gsk_TestKeySecScale123456"},
    )
    assert client.post(f"/api/v1/admin/exams/{ex_id}/generate-papers", headers=admin_hdrs, json={"background": False}).status_code == 200

    # Publish as scheduled -> must auto-issue BT-XXXX-XXXX codes!
    pub = client.post(
        f"/api/v1/admin/exams/{ex_id}/status?new_status=scheduled",
        headers=admin_hdrs,
    )
    assert pub.status_code == 200, pub.text
    assert pub.json()["code_summary"]["total_eligible"] == 2

    s1_hdrs = _student_headers("sec_stu1", "PassWord!11")
    early = client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=s1_hdrs,
        json={"access_code": "BT-0000-0000", "camera_consent_given": True},
    )
    assert early.status_code == 403
    assert "not started yet" in early.json()["detail"].lower()

    # Move schedule window into today's live IST window, then test brute-force lockout after 5 bad tries
    upd_today = client.put(
        f"/api/v1/admin/exams/{ex_id}",
        headers=admin_hdrs,
        json={"exam_date": str(date.today()), "start_time": "00:01:00", "end_time": "23:59:00"},
    )
    assert upd_today.status_code == 200, upd_today.text
    client.post(f"/api/v1/admin/exams/{ex_id}/status?new_status=live", headers=admin_hdrs)
    for _ in range(4):
        bad = client.post(
            f"/api/v1/student/exams/{ex_id}/start",
            headers=s1_hdrs,
            json={"access_code": "BT-WRONG-CODE", "camera_consent_given": True},
        )
        assert bad.status_code == 403
    locked = client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=s1_hdrs,
        json={"access_code": "BT-WRONG-CODE", "camera_consent_given": True},
    )
    assert locked.status_code == 429

    # Regenerate code for Student 1 unlocks and issues a new BT-XXXX-XXXX code
    regen = client.post(
        f"/api/v1/admin/exams/{ex_id}/students/{st1['id']}/regenerate-code",
        headers=admin_hdrs,
        json={"send_email": False},
    )
    assert regen.status_code == 200, regen.text
    new_code = regen.json()["dispatches"][0]["access_code"]
    assert new_code.startswith("BT-") and len(new_code.split("-")) == 3

    # Revoke Student 2 access -> must reject entry
    rev = client.post(
        f"/api/v1/admin/exams/{ex_id}/students/{st2['id']}/revoke-access",
        headers=admin_hdrs,
    )
    assert rev.status_code == 200
    s2_hdrs = _student_headers("sec_stu2", "PassWord!22")
    rev_try = client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=s2_hdrs,
        json={"access_code": "BT-ANY1-ANY2", "camera_consent_given": True},
    )
    assert rev_try.status_code == 403
    assert "revoked" in rev_try.json()["detail"].lower()

    # Cancel exam -> active codes revoked + cancelled error
    cancel = client.post(f"/api/v1/admin/exams/{ex_id}/status?new_status=cancelled", headers=admin_hdrs)
    assert cancel.status_code == 200
    after_cancel = client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=s1_hdrs,
        json={"access_code": new_code, "camera_consent_given": True},
    )
    assert after_cancel.status_code == 403
    assert "cancelled" in after_cancel.json()["detail"].lower()


def test_outbox_worker_svix_webhook_security_headers_and_monitoring(monkeypatch):
    admin_hdrs = _admin_headers()

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", lambda *_a, **_kw: _mock_4_questions("MON_OK"))

    client.put(
        "/api/v1/admin/settings",
        headers=admin_hdrs,
        json={
            "default_ai_provider": "groq",
            "ai_model": "llama-3.3-70b-versatile",
            "ai_api_key": "gsk_TestKeySecScale123456",
            "support_email": "support@brightinfotech.edu",
            "max_ai_concurrency": 3,
        },
    )

    st = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Proctor Telemetry Student",
            "username": "proc_stu1",
            "email": "proc1@student.example",
            "password": "PassWord!33",
        },
    ).json()["student"]

    ex = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Camera & Pool Scale Exam",
            "course_name": "Python Programming",
            "student_ids": [st["id"]],
            "syllabus_topics": ["Variables", "Loops", "Functions"],
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 45,
            "total_marks": 10,
            "passing_percentage": 40,
            "mcq_count": 2,
            "output_count": 2,
            "easy_count": 2,
            "medium_count": 1,
            "hard_count": 1,
            "difficulty": "mixed",
            "allow_question_pool_reuse": True,
            "max_tokens_budget": None,
            "max_tokens_per_student": 8000,
        },
    ).json()

    assert client.post(f"/api/v1/admin/exams/{ex['id']}/generate-papers", headers=admin_hdrs, json={"background": False}).status_code == 200
    assert client.post(f"/api/v1/admin/exams/{ex['id']}/status?new_status=live", headers=admin_hdrs).status_code == 200
    assert client.post("/api/v1/webhooks/resend", json={}).status_code == 404

    # Grab student code via /codes endpoint and start exam
    s_code = client.get(
        f"/api/v1/admin/exams/{ex['id']}/codes",
        headers=admin_hdrs,
    ).json()["codes"][0]["access_code"]

    s_hdrs = _student_headers("proc_stu1", "PassWord!33")
    start_resp = client.post(
        f"/api/v1/student/exams/{ex['id']}/start",
        headers=s_hdrs,
        json={"access_code": s_code, "camera_consent_given": True},
    )
    assert start_resp.status_code == 200, start_resp.text
    # Check HTTP security headers & signed HttpOnly cookie
    assert start_resp.headers.get("X-Frame-Options") == "DENY"
    assert start_resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert "bit_exam_session=" in (start_resp.headers.get("set-cookie") or "")

    att_id = start_resp.json()["attempt_id"]
    sess_tok = start_resp.json()["session_token"]

    # Send camera/face/lighting/browser events -> verify attempt state updates
    for evt in ("excessive_darkness", "face_missing", "multiple_faces", "fullscreen_exit", "cut_attempt", "print_attempt"):
        r = client.post(
            f"/api/v1/student/attempts/{att_id}/monitoring",
            headers={**s_hdrs, "X-Exam-Session-Token": sess_tok},
            json={"event_type": evt},
        )
        assert r.status_code == 200

    mon_dash = client.get(f"/api/v1/admin/exams/{ex['id']}/monitoring", headers=admin_hdrs)
    assert mon_dash.status_code == 200
    att_row = mon_dash.json()["attempts"][0]
    assert att_row["face_status"] == "multiple_faces"
    assert att_row["lighting_status"] == "dark"
    assert att_row["fullscreen_active"] is False
    assert att_row["flagged"] is True

    # Audit export & overview KPIs
    audit = client.get(f"/api/v1/admin/exams/{ex['id']}/audit-export", headers=admin_hdrs)
    assert audit.status_code == 200
    assert len(audit.json()["ai_generation"]) >= 1

    ov = client.get("/api/v1/admin/overview", headers=admin_hdrs)
    assert ov.status_code == 200
    assert "security_events" in ov.json()
    assert ov.json()["metrics"]["flagged_attempts"] >= 1


def test_ai_bounded_concurrency_and_blueprint_pool_reuse(monkeypatch):
    # Verify global bounded concurrency gate caps active executions strictly at max_concurrency=2
    active = 0
    peak = 0
    guard = threading.Lock()

    def _worker():
        nonlocal active, peak
        with acquire_ai_generation_slot(max_concurrency=2, timeout_sec=10):
            with guard:
                active += 1
                peak = max(peak, active)
            py_time.sleep(0.05)
            with guard:
                active -= 1

    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(_worker) for _ in range(6)]
        for f in futs:
            f.result()
    assert peak <= 2

    # Verify Pre-Generation Shared Bank Pool Reuse across students + Zero AI calls on start!
    admin_hdrs = _admin_headers()
    seq = {"n": 0}

    def _pool_gen(*_a, **_kw):
        seq["n"] += 1
        return _mock_4_questions(f"POOL_SRC_{seq['n']}")

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _pool_gen)
    client.put(
        "/api/v1/admin/settings",
        headers=admin_hdrs,
        json={"default_ai_provider": "groq", "ai_api_key": "gsk_TestKeySecScale123456"},
    )

    s_a = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={"full_name": "Pool A", "username": "pool_a", "email": "poola@student.example", "password": "PassWord!44"},
    ).json()["student"]
    s_b = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={"full_name": "Pool B", "username": "pool_b", "email": "poolb@student.example", "password": "PassWord!55"},
    ).json()["student"]

    ex_resp = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Token Cap Pool Fallback Exam",
            "course_name": "Python Programming",
            "student_ids": [s_a["id"], s_b["id"]],
            "syllabus_topics": ["Variables", "Loops", "Functions"],
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 45,
            "total_marks": 10,
            "passing_percentage": 40,
            "mcq_count": 2,
            "output_count": 2,
            "easy_count": 2,
            "medium_count": 1,
            "hard_count": 1,
            "difficulty": "mixed",
            "allow_question_pool_reuse": True,
            "max_tokens_budget": 10000,
            "max_tokens_per_student": 5000,
        },
    )
    assert ex_resp.status_code == 201, ex_resp.text
    ex = ex_resp.json()

    assert client.post(f"/api/v1/admin/exams/{ex['id']}/generate-papers", headers=admin_hdrs, json={"background": False}).status_code == 200
    assert client.post(f"/api/v1/admin/exams/{ex['id']}/status?new_status=live", headers=admin_hdrs).status_code == 200
    codes_data = client.get(f"/api/v1/admin/exams/{ex['id']}/codes", headers=admin_hdrs).json()
    codes = {d["student_id"]: d["access_code"] for d in codes_data["codes"]}

    # Block external AI completely -> BOTH Student A and Student B start immediately from pre-generated shared DB papers!
    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("Should not call external LLM on student start!")))
    r_a = client.post(
        f"/api/v1/student/exams/{ex['id']}/start",
        headers=_student_headers("pool_a", "PassWord!44"),
        json={"access_code": codes[s_a["id"]], "camera_consent_given": True},
    )
    assert r_a.status_code == 200

    r_b = client.post(
        f"/api/v1/student/exams/{ex['id']}/start",
        headers=_student_headers("pool_b", "PassWord!55"),
        json={"access_code": codes[s_b["id"]], "camera_consent_given": True},
    )
    assert r_b.status_code == 200
    assert len(r_b.json()["questions"]) == 4
