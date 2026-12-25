"""Complete Automated Verification Suite for Modules 1-13 (Tests 1-15)."""

from collections import Counter
from datetime import date, datetime, timedelta, timezone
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

from app.ai.question_generator import AIProviderError
from app.core.database import SessionLocal
from app.main import app
from app.models.models import AIProviderConfig, ExamGenerationLog

client = TestClient(app)
IST_TZ = ZoneInfo("Asia/Kolkata")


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


def _make_bank_chunk_payload(round_num: int):
    mcq_concepts = [
        ("Variables", "easy", "Assigning immutable integer literal constants in memory slots"),
        ("Loops", "easy", "Iterating over sequence elements with range step bounds"),
        ("Functions", "easy", "Returning multiple tuple values from modular helper definitions"),
        ("Variables", "medium", "Unpacking nested tuple sequences during concurrent binding"),
        ("Loops", "medium", "Short-circuiting inner search blocks via conditional break statements"),
        ("Functions", "medium", "Isolating lexical scope lifetimes across enclosing closures"),
        ("Variables", "hard", "Preventing aliasing bugs when cloning shallow list slices"),
        ("Functions", "hard", "Capturing positional star args inside recursive accumulator calls"),
    ]
    out_concepts = [
        ("Functions", "easy", "Compute doubled scalar offset readout", "val", 5),
        ("Loops", "easy", "Sum even bounded sequence counters", "acc", 7),
        ("Variables", "medium", "Evaluate compound floor quotient remainder", "num", 9),
        ("Functions", "medium", "Trace default parameter evaluation output", "res", 11),
        ("Loops", "hard", "Inspect enumerate index accumulation print", "step", 13),
        ("Variables", "hard", "Predict bitwise shift masking transcript", "mask", 15),
    ]
    code_concepts = [
        ("Functions", "medium", "Sum scalar offset on single numeric stdin", 10),
        ("Loops", "hard", "Transform integer token via fixed delta shift", 25),
    ]

    questions = []
    for i, (topic, diff, desc) in enumerate(mcq_concepts, start=1):
        questions.append({
            "course_name": "Python Programming",
            "topic": topic,
            "difficulty": diff,
            "question_type": "mcq",
            "question_text": f"[Round {round_num} Item {i}] {desc}: identify accurate statement?",
            "marks": 2.0,
            "options": [f"opt_correct_{round_num}_{i}", f"distract_a_{i}", f"distract_b_{i}", f"distract_c_{i}"],
            "correct_answer": f"opt_correct_{round_num}_{i}",
            "explanation": "Matches Python runtime semantics.",
        })
    for i, (topic, diff, desc, var_name, add_k) in enumerate(out_concepts, start=1):
        val = (round_num * 10) + i
        questions.append({
            "course_name": "Python Programming",
            "topic": topic,
            "difficulty": diff,
            "question_type": "output_based",
            "question_text": f"[Round {round_num} Trace {i}] {desc}:",
            "code_snippet": f"{var_name}_{round_num}_{i} = {val}\nprint({var_name}_{round_num}_{i} + {add_k})",
            "marks": 2.0,
            "options": [str(val + add_k), str(val), "SyntaxError", "None"],
            "correct_answer": str(val + add_k),
            "explanation": "Evaluates arithmetic sum cleanly.",
        })
    for i, (topic, diff, desc, base_d) in enumerate(code_concepts, start=1):
        delta = (round_num * 3) + base_d + i
        questions.append({
            "course_name": "Python Programming",
            "topic": topic,
            "difficulty": diff,
            "question_type": "coding",
            "question_text": f"[Round {round_num} Code {i}] {desc}: read integer n and output n + {delta}.",
            "constraints": "1 <= n <= 10000",
            "input_description": "Single integer n",
            "output_description": f"Integer n + {delta}",
            "marks": 5.0,
            "starter_code": "n = int(input())\n",
            "reference_solution": f"n = int(input())\nprint(n + {delta})",
            "public_test_cases": [{"input": "4\n", "expected_output": str(4 + delta), "weight": 1.0}],
            "hidden_test_cases": [{"input": "9\n", "expected_output": str(9 + delta), "weight": 2.0}],
        })
    return json.dumps({"questions": questions})


def test_redesign_30_students_pregeneration_failover_ist_and_zero_student_ai(monkeypatch):
    admin_hdrs = _admin_headers()

    # TEST 14 (Multi-provider API & Ollama + Quota Failover + No Resend)
    providers = client.get("/api/v1/admin/ai-providers", headers=admin_hdrs)
    assert providers.status_code == 200
    prov_names = {p["provider"] for p in providers.json()}
    assert {"gemini", "groq", "openai", "openrouter", "ollama", "grok", "anthropic", "openai_compatible"} <= prov_names

    # Ensure Resend endpoints are absent (Module 10)
    assert client.post("/api/v1/admin/settings/test-resend", headers=admin_hdrs, json={}).status_code == 404
    assert client.post("/api/v1/webhooks/resend", json={}).status_code == 404

    # Configure Gemini (primary), Groq (fallback), and Ollama (local standby)
    assert client.put(
        "/api/v1/admin/ai-providers/gemini",
        headers=admin_hdrs,
        json={"is_enabled": True, "role": "primary", "model_name": "gemini-2.5-flash", "api_key": "AIzaSyRedesignPrimary12345"},
    ).status_code == 200
    assert client.put(
        "/api/v1/admin/ai-providers/groq",
        headers=admin_hdrs,
        json={"is_enabled": True, "role": "fallback", "model_name": "llama-3.3-70b-versatile", "api_key": "gsk_RedesignFallback12345"},
    ).status_code == 200
    ollama_upd = client.put(
        "/api/v1/admin/ai-providers/ollama",
        headers=admin_hdrs,
        json={"is_enabled": True, "role": "alternative", "model_name": "llama3.2", "base_url": "http://localhost:11434/v1"},
    )
    assert ollama_upd.status_code == 200
    assert ollama_upd.json()["model_name"] == "llama3.2"

    # TEST 11 (Strictly 3 allowed question types: reject multiple_select, debugging, conceptual)
    for bad_field in ("multiple_select_count", "debugging_count", "conceptual_count"):
        bad_ex = client.post(
            "/api/v1/admin/exams",
            headers=admin_hdrs,
            json={
                "title": f"Reject {bad_field}",
                "course_name": "Python Programming",
                "syllabus_topics": ["Variables"],
                "exam_date": str(date.today()),
                "start_time": "09:00:00",
                "end_time": "23:00:00",
                "duration_minutes": 60,
                "total_marks": 20,
                "mcq_count": 2,
                bad_field: 1,
            },
        )
        assert bad_ex.status_code == 400

    # TEST 8 (Reject duration exceeding availability window)
    bad_win = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Invalid Window 90m in 60m",
            "course_name": "Python Programming",
            "syllabus_topics": ["Variables"],
            "exam_date": str(date.today()),
            "start_time": "09:00:00",
            "end_time": "10:00:00",
            "duration_minutes": 90,
            "total_marks": 20,
            "mcq_count": 4,
            "easy_count": 4,
        },
    )
    assert bad_win.status_code == 400
    assert "exceeds the availability window" in bad_win.json()["detail"].lower()

    # TEST 1, 2, 3, 4, 5, 6, 9, 12, 13, 15: Create Batch with 30 students
    batch = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Cohort 30 Redesign", "course_name": "Python Programming"},
    ).json()

    students = []
    for idx in range(1, 31):
        res = client.post(
            "/api/v1/admin/students",
            headers=admin_hdrs,
            json={
                "full_name": f"Cohort30 Student {idx}",
                "username": f"c30_stu_{idx}",
                "email": f"c30_stu_{idx}@student.example",
                "password": "Pass30!Secret",
                "batch_ids": [batch["id"]],
            },
        )
        assert res.status_code == 201, res.text
        students.append(res.json()["student"])

    # Also create an unassigned student (#31) for Test 5
    unassigned = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Unassigned Student 31",
            "username": "unassigned_31",
            "email": "unassigned31@student.example",
            "password": "Pass30!Secret",
        },
    ).json()["student"]

    ex_resp = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "30-Student Pre-Generated Final",
            "course_name": "Python Programming",
            "batch_id": batch["id"],
            "syllabus_topics": ["Variables", "Loops", "Functions"],
            "reference_study_material": "Python loops, variables, and integer input/output functions.",
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 60,
            "total_marks": 19,
            "passing_percentage": 40,
            "mcq_count": 4,
            "output_count": 3,
            "coding_count": 1,
            "easy_count": 3,
            "medium_count": 3,
            "hard_count": 2,
            "difficulty": "mixed",
            "paper_reserve_ratio": 2.0,
        },
    )
    assert ex_resp.status_code == 201, ex_resp.text
    exam_id = ex_resp.json()["id"]
    assert ex_resp.json()["latest_start_time"].startswith("22:59")

    # Publishing MUST be blocked before paper generation!
    pub_blocked = client.post(f"/api/v1/admin/exams/{exam_id}/status?new_status=live", headers=admin_hdrs)
    assert pub_blocked.status_code == 400

    # TEST 9 (Partial/Failed generation blocks publish, then Resume recovers cleanly without losing valid bank items)
    def _all_fail_chunk(*_a, **_kw):
        raise AIProviderError(429, "You exceeded your current quota and billing limit.")

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _all_fail_chunk)
    failed_prep = client.post(
        f"/api/v1/admin/exams/{exam_id}/generate-papers",
        headers=admin_hdrs,
        json={"background": False},
    )
    assert failed_prep.status_code == 200
    assert failed_prep.json()["papers_ready"] is False
    assert failed_prep.json()["status"] == "failed"
    assert client.post(f"/api/v1/admin/exams/{exam_id}/status?new_status=live", headers=admin_hdrs).status_code == 400

    # Now make Primary (gemini) raise quota error -> FAIL OVER automatically to Groq!
    gen_rounds = {"n": 0}
    ai_providers_attempted = []

    def _failover_chunk(_sys, _usr, provider_override=None, **_kw):
        ai_providers_attempted.append(provider_override)
        if provider_override == "gemini":
            raise AIProviderError(429, "You exceeded your current quota on gemini.")
        gen_rounds["n"] += 1
        return _make_bank_chunk_payload(gen_rounds["n"])

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _failover_chunk)
    ok_prep = client.post(
        f"/api/v1/admin/exams/{exam_id}/generate-papers",
        headers=admin_hdrs,
        json={"background": False, "reserve_ratio": 2.0, "resume": True},
    )
    assert ok_prep.status_code == 200, ok_prep.text
    pj = ok_prep.json()
    assert pj["papers_ready"] is True
    assert pj["papers_generated"] == 30
    assert pj["papers_failed"] == 0
    assert "gemini" in ai_providers_attempted and "groq" in ai_providers_attempted

    # TEST 2 & 15: Verify Admin APIs (/generation-status, /generation-logs, /question-bank, /papers)
    status_resp = client.get(f"/api/v1/admin/exams/{exam_id}/generation-status", headers=admin_hdrs).json()
    assert status_resp["papers_ready"] is True
    assert status_resp["live_ready_papers"] == 30
    assert status_resp["live_assigned_students"] == 30

    logs_resp = client.get(f"/api/v1/admin/exams/{exam_id}/generation-logs", headers=admin_hdrs).json()
    assert len(logs_resp) >= 1

    bank_resp = client.get(f"/api/v1/admin/exams/{exam_id}/question-bank", headers=admin_hdrs).json()
    assert 16 <= len(bank_resp) <= 20  # Token-optimized shared bank (< 30 * 8 = 240)!
    assert all(q["question_type"] in ("mcq", "output_based", "coding") for q in bank_resp)

    papers_resp = client.get(f"/api/v1/admin/exams/{exam_id}/papers", headers=admin_hdrs).json()
    assert len(papers_resp) == 30

    # Verify varied student combinations across the 30 papers
    signatures = set()
    for p in papers_resp[:15]:
        preview = client.get(f"/api/v1/admin/exams/{exam_id}/papers/{p['paper_id']}", headers=admin_hdrs).json()
        assert len(preview["questions"]) == 8
        signatures.add(tuple(q["question_id"] for q in preview["questions"]))
    assert len(signatures) >= 8  # Varied orderings/combinations across papers!

    # Test single-question & single-student-paper regeneration BEFORE attempts start
    q_to_regen = bank_resp[0]["id"]
    regen_q = client.post(
        f"/api/v1/admin/exams/{exam_id}/questions/{q_to_regen}/regenerate",
        headers=admin_hdrs,
    )
    assert regen_q.status_code == 200, regen_q.text

    regen_paper = client.post(
        f"/api/v1/admin/exams/{exam_id}/students/{students[0]['id']}/regenerate-paper",
        headers=admin_hdrs,
        json={},
    )
    assert regen_paper.status_code == 200, regen_paper.text
    assert regen_paper.json()["paper_version"] == 2

    # Publish exam now that all 30 papers are ready!
    pub_ok = client.post(f"/api/v1/admin/exams/{exam_id}/status?new_status=live", headers=admin_hdrs)
    assert pub_ok.status_code == 200, pub_ok.text
    assert pub_ok.json()["code_summary"]["total_eligible"] == 30

    # Grab access codes
    codes_data = client.get(f"/api/v1/admin/exams/{exam_id}/codes", headers=admin_hdrs).json()
    code_map = {c["student_id"]: c["access_code"] for c in codes_data["codes"]}

    # TEST 3 & 12: Disable EVERY AI provider in DB AND raise AssertionError if _call_llm_provider is touched!
    db = SessionLocal()
    try:
        db.query(AIProviderConfig).update({AIProviderConfig.is_enabled: False})
        db.commit()
    finally:
        db.close()

    def _forbidden_ai(*_a, **_kw):
        raise AssertionError("ZERO AI calls allowed when students take or submit exams!")

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _forbidden_ai)

    # TEST 5: Unassigned student #31 is rejected
    s31_hdrs = _student_headers("unassigned_31", "Pass30!Secret")
    dash31 = client.get("/api/v1/student/dashboard", headers=s31_hdrs).json()
    assert not any(x["id"] == exam_id for x in dash31["available_exams"] + dash31["upcoming_exams"] + dash31["completed_exams"])
    assert client.get(f"/api/v1/student/exams/{exam_id}/instructions", headers=s31_hdrs).status_code == 403
    assert client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s31_hdrs,
        json={"access_code": code_map[students[0]["id"]], "camera_consent_given": True},
    ).status_code == 403

    # TEST 6: Wrong/cross-student code rejected for Student 1
    s1_hdrs = _student_headers("c30_stu_1", "Pass30!Secret")
    assert client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s1_hdrs,
        json={"access_code": code_map[students[1]["id"]], "camera_consent_given": True},
    ).status_code == 403

    # TEST 3, 4, 10, 12, 13: Student 1 & Student 2 start, execute coding, refresh paper, submit -> ZERO AI calls!
    s1_start = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s1_hdrs,
        json={"access_code": code_map[students[0]["id"]], "camera_consent_given": True},
    )
    assert s1_start.status_code == 200, s1_start.text
    raw_start_json = json.dumps(s1_start.json())
    assert "correct_answer" not in raw_start_json
    assert "reference_solution" not in raw_start_json
    assert "hidden_test_cases" not in raw_start_json

    s1_att = s1_start.json()["attempt_id"]
    s1_qs = s1_start.json()["questions"]
    assert len(s1_qs) == 8
    assert Counter(q["question_type"] for q in s1_qs) == {"mcq": 4, "output_based": 3, "coding": 1}

    # Cannot regenerate Student 1 paper after attempt started!
    assert client.post(
        f"/api/v1/admin/exams/{exam_id}/students/{students[0]['id']}/regenerate-paper",
        headers=admin_hdrs,
        json={},
    ).status_code == 400

    # Refresh restores exact same questions & timer without exposure
    refresh = client.get(f"/api/v1/student/attempts/{s1_att}/paper", headers=s1_hdrs)
    assert refresh.status_code == 200
    assert [q["question_id"] for q in refresh.json()["questions"]] == [q["question_id"] for q in s1_qs]
    assert "reference_solution" not in json.dumps(refresh.json())
    assert "hidden_test_cases" not in json.dumps(refresh.json())

    # Student 1 solves coding question and submits
    c_q = next(q for q in s1_qs if q["question_type"] == "coding")
    delta_num = int(c_q["question_text"].split("output n + ")[1].rstrip("."))
    run_res = client.post(
        f"/api/v1/student/attempts/{s1_att}/submit-code",
        headers=s1_hdrs,
        json={"question_id": c_q["question_id"], "source_code": f"n = int(input())\nprint(n + {delta_num})"},
    )
    assert run_res.status_code == 200
    assert run_res.json()["passed_tests"] == 2
    assert "hidden_test_cases" not in json.dumps(run_res.json())

    sub1 = client.post(f"/api/v1/student/attempts/{s1_att}/submit", headers=s1_hdrs)
    assert sub1.status_code == 200

    # Student 2 also completes smoothly with ALL AI providers disabled
    s2_hdrs = _student_headers("c30_stu_2", "Pass30!Secret")
    s2_start = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s2_hdrs,
        json={"access_code": code_map[students[1]["id"]], "camera_consent_given": True},
    )
    assert s2_start.status_code == 200, s2_start.text
    assert client.post(f"/api/v1/student/attempts/{s2_start.json()['attempt_id']}/submit", headers=s2_hdrs).status_code == 200


def test_ist_window_latest_start_time_enforcement(monkeypatch):
    """TEST 7: Hard end-time cutoff (e.g. 14:30-15:30 IST): late login at 15:00 gets 30m capped at 15:30, and exam auto-completes past 15:30."""
    admin_hdrs = _admin_headers()

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", lambda *_a, **_kw: _make_bank_chunk_payload(99))
    assert client.put(
        "/api/v1/admin/ai-providers/groq",
        headers=admin_hdrs,
        json={"is_enabled": True, "role": "primary", "model_name": "llama-3.3-70b-versatile", "api_key": "gsk_ISTWindowTest12345"},
    ).status_code == 200

    stu = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "IST Window Student",
            "username": "ist_win_stu",
            "email": "ist_win@student.example",
            "password": "PassIST!123",
        },
    ).json()["student"]

    tomorrow_ist = (datetime.now(IST_TZ) + timedelta(days=1)).date()
    ex = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "IST Hard End-Time Window Exam",
            "course_name": "Python Programming",
            "student_ids": [stu["id"]],
            "syllabus_topics": ["Variables", "Loops", "Functions"],
            "exam_date": str(tomorrow_ist),
            "start_time": "14:30:00",
            "end_time": "15:30:00",
            "duration_minutes": 60,
            "total_marks": 10,
            "passing_percentage": 40,
            "mcq_count": 2,
            "easy_count": 2,
            "difficulty": "easy",
        },
    )
    assert ex.status_code == 201, ex.text
    ex_id = ex.json()["id"]
    assert ex.json()["latest_start_time"].startswith("14:30")

    gen_ist = client.post(f"/api/v1/admin/exams/{ex_id}/generate-papers", headers=admin_hdrs, json={"background": False})
    assert gen_ist.status_code == 200 and gen_ist.json()["papers_ready"] is True, gen_ist.json()
    assert client.post(f"/api/v1/admin/exams/{ex_id}/status?new_status=live", headers=admin_hdrs).status_code == 200
    code = client.get(f"/api/v1/admin/exams/{ex_id}/codes", headers=admin_hdrs).json()["codes"][0]["access_code"]
    s_hdrs = _student_headers("ist_win_stu", "PassIST!123")

    # 15:00 IST (30m late login inside 14:30-15:30 IST window) MUST succeed with remaining_seconds capped at 1800s (ends 15:30 IST)!
    late_join_ist = datetime(tomorrow_ist.year, tomorrow_ist.month, tomorrow_ist.day, 15, 0, 0, tzinfo=IST_TZ)
    with patch("app.api.student_exam._current_ist_now", return_value=late_join_ist):
        ok_resp = client.post(
            f"/api/v1/student/exams/{ex_id}/start",
            headers=s_hdrs,
            json={"access_code": code, "camera_consent_given": True},
        )
        assert ok_resp.status_code == 200, ok_resp.text
        body = ok_resp.json()
        assert body["remaining_seconds"] == 1800
        start_dt = datetime.fromisoformat(body["started_at"].replace("Z", "+00:00"))
        exp_dt = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00"))
        assert 1795 <= int((exp_dt - start_dt).total_seconds()) <= 1800

    # Past 15:30 IST (+grace): exam automatically transitions to 'completed' and auto-submits the attempt!
    past_end_ist = datetime(tomorrow_ist.year, tomorrow_ist.month, tomorrow_ist.day, 15, 31, 0, tzinfo=IST_TZ)
    with patch("app.api.student_exam._current_ist_now", return_value=past_end_ist):
        dash = client.get("/api/v1/student/dashboard", headers=s_hdrs).json()
        comp_item = next((c for c in dash["completed_exams"] if c["id"] == ex_id), None)
        assert comp_item is not None, dash
        assert comp_item["status"] == "completed"
        assert comp_item["attempt_status"] == "auto_submitted"


def test_coding_reference_mismatch_retries_same_provider_without_falsely_failing_health(monkeypatch):
    admin_hdrs = _admin_headers()

    # Create isolated 1-student batch so test does not depend on previous runs
    b_resp = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Retry Test Batch", "course_name": "Python Programming"},
    )
    assert b_resp.status_code == 201, b_resp.text
    batch_id = b_resp.json()["id"]

    stu_resp = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Retry Student",
            "username": "retry_stu_1",
            "email": "retry.student@brightinfotech.example",
            "password": "PassRetry!123",
            "batch_ids": [batch_id],
        },
    )
    assert stu_resp.status_code == 201, stu_resp.text

    today_ist = datetime.now(IST_TZ).date().isoformat()
    ex_resp = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Coding Retry Validation Exam",
            "course_name": "Python Programming",
            "batch_id": batch_id,
            "syllabus_topics": ["Functions", "Loops"],
            "exam_date": today_ist,
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 30,
            "total_marks": 10,
            "passing_percentage": 40,
            "mcq_count": 0,
            "output_count": 0,
            "coding_count": 2,
            "easy_count": 0,
            "medium_count": 2,
            "hard_count": 0,
            "difficulty": "medium",
            "paper_reserve_ratio": 1.0,
        },
    )
    assert ex_resp.status_code == 201, ex_resp.text
    ex_id = ex_resp.json()["id"]

    # Configure only Groq active (single provider) so failing over on 1 validation glitch would fail the job
    for prov_to_disable in ("gemini", "openrouter", "ollama", "openai", "grok", "anthropic", "openai_compatible"):
        client.put(
            f"/api/v1/admin/ai-providers/{prov_to_disable}",
            headers=admin_hdrs,
            json={"is_enabled": False},
        )
    groq_upd = client.put(
        "/api/v1/admin/ai-providers/groq",
        headers=admin_hdrs,
        json={
            "api_key": "gsk_RetrySingleProviderKey12345",
            "model_name": "llama-3.3-70b-versatile",
            "is_enabled": True,
            "role": "primary",
        },
    )
    assert groq_upd.status_code == 200, groq_upd.text

    calls = {"n": 0, "prompts": []}

    def _retry_coding_chunk(_sys, usr, _req=None, **_kw):
        calls["n"] += 1
        calls["prompts"].append(usr)
        if calls["n"] == 1:
            # Simulates LLM emitting a function without reading stdin / calling print() -> got '', expected '30'
            bad_payload = {
                "questions": [
                    {
                        "course_name": "Python Programming",
                        "topic": "Functions",
                        "difficulty": "medium",
                        "question_type": "coding",
                        "question_text": "Read two numbers and print their sum.",
                        "marks": 5.0,
                        "options": [],
                        "starter_code": "def add_nums(a, b):\n    return a + b",
                        "reference_solution": "def add_nums(a, b):\n    return a + b",
                        "public_test_cases": [{"input": "10\n20", "expected_output": "30", "weight": 1.0}],
                        "hidden_test_cases": [
                            {"input": "5\n5", "expected_output": "10", "weight": 1.0},
                            {"input": "1\n2", "expected_output": "3", "weight": 1.0},
                        ],
                    }
                ]
            }
            return json.dumps(bad_payload)

        good_payload = {
            "questions": [
                {
                    "course_name": "Python Programming",
                    "topic": "Functions",
                    "difficulty": "medium",
                    "question_type": "coding",
                    "question_text": f"[Retry Round {calls['n']}] Sum two integers read from stdin.",
                    "marks": 5.0,
                    "options": [],
                    "starter_code": "a = int(input())\nb = int(input())\nprint(a + b)",
                    "reference_solution": "a = int(input())\nb = int(input())\nprint(a + b)",
                    "public_test_cases": [{"input": "10\n20", "expected_output": "30", "weight": 1.0}],
                    "hidden_test_cases": [
                        {"input": "5\n5", "expected_output": "10", "weight": 1.0},
                        {"input": "1\n2", "expected_output": "3", "weight": 1.0},
                    ],
                },
                {
                    "course_name": "Python Programming",
                    "topic": "Loops",
                    "difficulty": "medium",
                    "question_type": "coding",
                    "question_text": f"[Retry Round {calls['n']}] Multiply two integers read from stdin.",
                    "marks": 5.0,
                    "options": [],
                    "starter_code": "a = int(input())\nb = int(input())\nprint(a * b)",
                    "reference_solution": "a = int(input())\nb = int(input())\nprint(a * b)",
                    "public_test_cases": [{"input": "5\n6", "expected_output": "30", "weight": 1.0}],
                    "hidden_test_cases": [
                        {"input": "2\n3", "expected_output": "6", "weight": 1.0},
                        {"input": "4\n5", "expected_output": "20", "weight": 1.0},
                    ],
                },
            ]
        }
        return json.dumps(good_payload)

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _retry_coding_chunk)
    prep = client.post(
        f"/api/v1/admin/exams/{ex_id}/generate-papers",
        headers=admin_hdrs,
        json={"background": False, "reserve_ratio": 1.0},
    )
    assert prep.status_code == 200, prep.text
    pj = prep.json()
    assert pj["papers_ready"] is True, pj
    assert pj["papers_generated"] == 1
    assert calls["n"] >= 2
    assert "TARGETED RECOVERY INSTRUCTION:" in calls["prompts"][1]

    logs = client.get(f"/api/v1/admin/exams/{ex_id}/generation-logs", headers=admin_hdrs).json()
    statuses = [row["status"] for row in logs]
    assert "retry" in statuses
    assert "success" in statuses
    assert any("got '', expected '30'" in (row.get("message") or "") for row in logs)

    db = SessionLocal()
    try:
        groq_cfg = db.query(AIProviderConfig).filter(AIProviderConfig.provider == "groq").first()
        assert groq_cfg is not None
        assert groq_cfg.connection_status != "failed"
    finally:
        db.close()


def test_coding_mixed_chunk_and_test_case_normalization():
    from app.ai.question_generator import validate_coding_reference_solution, validate_generated_questions

    ok, msg = validate_coding_reference_solution(
        "def solve(a, b):\n    return a + b",
        [{"input": "10\n20", "expected_output": "30"}],
        [],
    )
    assert ok is False
    assert "got '', expected '30'" in msg
    assert "input()/sys.stdin" in msg

    validated = validate_generated_questions(
        {
            "questions": [
                {
                    "course_name": "Python Programming",
                    "topic": "Functions",
                    "difficulty": "easy",
                    "question_type": "coding",
                    "question_text": "Broken uncalled function coding item",
                    "marks": 5.0,
                    "options": [],
                    "reference_solution": "def broken():\n    return 30",
                    "public_test_cases": [{"input": "10", "expected_output": "30"}],
                },
                {
                    "course_name": "Python Programming",
                    "topic": "Functions",
                    "difficulty": "easy",
                    "question_type": "coding",
                    "question_text": "Valid stdin sum problem",
                    "marks": 5.0,
                    "options": [],
                    "reference_solution": "a = int(input())\nb = int(input())\nprint(a + b)",
                    "public_test_cases": [{"input": [10, 20], "output": 30}],
                    "hidden_test_cases": [{"input": [1, 2], "expected": 3}],
                },
            ]
        },
        strict=False,
        allowed_topics=["Functions"],
        allowed_types={"coding"},
    )
    assert len(validated) == 1
    assert validated[0].question_text == "Valid stdin sum problem"
    assert validated[0].public_test_cases[0].input == "10\n20"
    assert validated[0].public_test_cases[0].expected_output == "30"
    assert validated[0].hidden_test_cases[0].expected_output == "3"


def test_quality_starter_sanitization_dashboard_lifecycle_and_proctoring_reports(monkeypatch):
    import pytest
    from app.ai.question_generator import sanitize_coding_starter_code, validate_generated_questions
    from app.models.models import Exam, ExamAccessCode, ExamAssignment, QuestionBank, StudentExamPaper, StudentExamPaperQuestion
    from app.security.auth import hash_access_code

    # 1. Starter code sanitization strips spoiler solutions while preserving empty/minimal stubs
    spoiler = 'number = 5\nif number > 0:\n    print("Positive")\nelif number < 0:\n    print("Negative")\nelse:\n    print("Zero")\n'
    assert sanitize_coding_starter_code(spoiler, spoiler) == "# Write your code here\n"
    assert sanitize_coding_starter_code(None) == "# Write your code here\n"
    assert sanitize_coding_starter_code("n = int(input())\n") == "n = int(input())\n"

    # 2. Trivial medium/hard questions & out-of-syllabus topics (OOP / file I/O / exceptions) are rejected
    with pytest.raises(ValueError, match="too trivial"):
        validate_generated_questions(
            {
                "questions": [
                    {
                        "course_name": "Python Programming",
                        "topic": "For Loops",
                        "difficulty": "medium",
                        "question_type": "mcq",
                        "question_text": "How many times will 'Hello' be printed in the following code? for i in range(3): print('Hello')",
                        "marks": 2.0,
                        "options": ["1", "2", "3", "4"],
                        "correct_answer": "3",
                    }
                ]
            },
            strict=True,
            allowed_topics=["Variables", "Loops", "Functions"],
            allowed_types={"mcq"},
        )

    with pytest.raises(ValueError, match="out-of-syllabus"):
        validate_generated_questions(
            {
                "questions": [
                    {
                        "course_name": "Python Programming",
                        "topic": "Functions",
                        "difficulty": "medium",
                        "question_type": "mcq",
                        "question_text": "Consider class Student:\n    def __init__(self, x): self.x = x",
                        "marks": 2.0,
                        "options": ["Option A", "Option B", "Option C", "Option D"],
                        "correct_answer": "Option A",
                    }
                ]
            },
            strict=True,
            allowed_topics=["Variables", "Loops", "Functions"],
            allowed_types={"mcq"},
        )

    # 3. End-to-end individual dashboard lifecycle, starter stripping, run-code sample eval, and proctoring report fields
    admin_hdrs = _admin_headers()
    b_resp = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Lifecycle QA Batch", "course_name": "Python Programming"},
    )
    assert b_resp.status_code == 201, b_resp.text
    batch_id = b_resp.json()["id"]

    stu1 = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Alice Lifecycle",
            "username": "alice_lc",
            "email": "alice.lc@brightinfotech.example",
            "password": "PassLifecycle!1",
            "batch_ids": [batch_id],
        },
    ).json()["student"]
    stu2 = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Bob Pending",
            "username": "bob_lc",
            "email": "bob.lc@brightinfotech.example",
            "password": "PassLifecycle!1",
            "batch_ids": [batch_id],
        },
    ).json()["student"]

    today_ist = datetime.now(IST_TZ).date().isoformat()
    ex = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Lifecycle & Coding Quality Exam",
            "course_name": "Python Programming",
            "batch_id": batch_id,
            "syllabus_topics": ["Conditionals", "Variables"],
            "exam_date": today_ist,
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 45,
            "total_marks": 10,
            "passing_percentage": 40,
            "mcq_count": 0,
            "output_count": 0,
            "coding_count": 1,
            "easy_count": 0,
            "medium_count": 1,
            "hard_count": 0,
            "difficulty": "medium",
            "warning_threshold": 5,
            "results_released": False,
        },
    )
    assert ex.status_code == 201, ex.text
    ex_id = ex.json()["id"]

    db = SessionLocal()
    try:
        # Insert a legacy spoiler-filled coding question to confirm delivery-time sanitization
        q_row = QuestionBank(
            exam_id=ex_id,
            course_name="Python Programming",
            topic="Conditionals",
            difficulty="medium",
            question_type="coding",
            question_text="Read an integer and print Positive, Negative, or Zero after checking sign parity.",
            marks=10.0,
            options=[],
            starter_code=spoiler,
            reference_solution="n = int(input())\nprint('Positive' if n > 0 else ('Negative' if n < 0 else 'Zero'))",
            public_test_cases=[{"input": "5", "expected_output": "Positive", "weight": 1.0}],
            hidden_test_cases=[
                {"input": "-3", "expected_output": "Negative", "weight": 1.0},
                {"input": "0", "expected_output": "Zero", "weight": 1.0},
            ],
            is_ai_generated=True,
            is_approved=True,
            validation_status="valid",
        )
        db.add(q_row)
        db.flush()

        for stu, raw_code in ((stu1, "BIT-LIFE-1111"), (stu2, "BIT-LIFE-2222")):
            paper = StudentExamPaper(
                exam_id=ex_id,
                student_id=stu["id"],
                paper_version=1,
                question_bank_version=1,
                status="ready",
                is_active=True,
                total_marks=10.0,
                question_count=1,
            )
            db.add(paper)
            db.flush()
            db.add(
                StudentExamPaperQuestion(
                    paper_id=paper.id,
                    exam_id=ex_id,
                    student_id=stu["id"],
                    question_id=q_row.id,
                    question_order=1,
                    option_order=[],
                    allocated_marks=10.0,
                )
            )
            db.add(
                ExamAccessCode(
                    exam_id=ex_id,
                    student_id=stu["id"],
                    code_hash=hash_access_code(raw_code, ex_id, stu["id"]),
                    expires_at=datetime.utcnow() + timedelta(days=2),
                    is_active=True,
                )
            )
        exam_obj = db.query(Exam).filter(Exam.id == ex_id).first()
        exam_obj.papers_ready = True
        exam_obj.status = "scheduled"
        db.commit()
    finally:
        db.close()

    s1_hdrs = _student_headers("alice_lc", "PassLifecycle!1")
    s2_hdrs = _student_headers("bob_lc", "PassLifecycle!1")

    start_resp = client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=s1_hdrs,
        json={"access_code": "BIT-LIFE-1111", "camera_consent_given": True},
    )
    assert start_resp.status_code == 200, start_resp.text
    sdata = start_resp.json()
    att1 = sdata["attempt_id"]
    sess_hdrs = {**s1_hdrs, "X-Exam-Session-Token": sdata["session_token"]}

    # Legacy spoiler starter_code must NEVER reach student IDE
    q_view = sdata["questions"][0]
    assert q_view["starter_code"] == "# Write your code here\n"
    assert q_view["submitted_code"] == "# Write your code here\n"
    assert "if number > 0" not in (q_view["submitted_code"] or "")
    assert "reference_solution" not in q_view
    assert "hidden_test_cases" not in q_view

    # Run Code dry run evaluates public samples cleanly without submitting
    hardcoded_code = "print('Positive')"
    run_res = client.post(
        f"/api/v1/student/attempts/{att1}/run-code",
        headers=sess_hdrs,
        json={"question_id": q_view["question_id"], "source_code": hardcoded_code, "stdin_input": "5"},
    )
    assert run_res.status_code == 200, run_res.text
    rj = run_res.json()
    assert rj["sample_test_evaluation"]["public_passed_tests"] == 1
    assert rj["sample_test_evaluation"]["public_total_tests"] == 1

    # Submit coding answer evaluates public + hidden server-side (only 1/3 passes) without leaking hidden inputs
    sub_code_res = client.post(
        f"/api/v1/student/attempts/{att1}/submit-code",
        headers=sess_hdrs,
        json={"question_id": q_view["question_id"], "source_code": hardcoded_code},
    )
    assert sub_code_res.status_code == 200, sub_code_res.text
    scj = sub_code_res.json()
    assert scj["public_passed_tests"] == 1
    assert scj["public_total_tests"] == 1
    assert scj["hidden_total_tests"] == 2
    assert scj["hidden_evaluated"] is True
    assert scj["passed_tests"] == 1
    assert scj["total_tests"] == 3
    assert len(scj["public_test_results"]) == 1

    # Trigger 3 integrity warnings (including screenshot_shortcut_attempt) -> flags for admin review
    for ev_type in ("tab_switch", "screenshot_shortcut_attempt", "fullscreen_exit"):
        m_res = client.post(
            f"/api/v1/student/attempts/{att1}/monitoring",
            headers=sess_hdrs,
            json={"event_type": ev_type, "details": {}},
        )
        assert m_res.status_code == 200
    assert m_res.json()["warning_count"] == 3
    assert m_res.json()["warning_level"] == 3
    assert m_res.json()["flagged_for_review"] is True

    # Submit final exam -> Alice sees Completed even while exam.status == 'scheduled'; Bob still sees Scheduled!
    fin_res = client.post(f"/api/v1/student/attempts/{att1}/submit", headers=sess_hdrs)
    assert fin_res.status_code == 200, fin_res.text
    fj = fin_res.json()
    assert fj["display_status"] == "Completed"
    assert fj["submitted_at"] is not None

    receipt_res = client.get(f"/api/v1/student/attempts/{att1}/submission", headers=s1_hdrs)
    assert receipt_res.status_code == 200
    assert receipt_res.json()["display_status"] == "Completed"

    d1 = client.get("/api/v1/student/dashboard", headers=s1_hdrs).json()
    assert len([x for x in d1["completed_exams"] if x["id"] == ex_id]) == 1
    c1 = next(x for x in d1["completed_exams"] if x["id"] == ex_id)
    assert c1["display_status"] == "Completed"
    assert c1["attempt_status"] == "submitted"
    assert c1["submitted_at"] is not None
    assert c1["can_start"] is False
    assert all(x["id"] != ex_id for x in d1["available_exams"] + d1["upcoming_exams"])

    d2 = client.get("/api/v1/student/dashboard", headers=s2_hdrs).json()
    assert any(x["id"] == ex_id and x["can_start"] is True and x["display_status"] == "Scheduled" for x in d2["upcoming_exams"])
    assert all(x["id"] != ex_id for x in d2["completed_exams"])

    # Verify Admin Exam & Proctoring Reports exposes attempt_id, warning_count, flagged_for_review, and camera_status
    rep = client.get(f"/api/v1/admin/exams/{ex_id}/reports", headers=admin_hdrs).json()
    alice_row = next(s for s in rep["students"] if s["student_id"] == stu1["id"])
    assert alice_row["attempt_id"] == att1
    assert alice_row["warning_count"] == 3
    assert alice_row["flagged_for_review"] is True
    assert alice_row["proctoring"]["camera_status"] in ("active", "unknown")
