"""Comprehensive V2 Acceptance Tests covering TEST 1 through TEST 18 for On-Demand AI Platform."""

from datetime import date, datetime, timedelta, timezone
import io
import json
import os
import sys

from fastapi.testclient import TestClient
import httpx

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"
os.environ["SANDBOX_MODE"] = "local_isolated"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.ai.question_generator import AIProviderError
from app.core.database import SessionLocal
from app.main import app
from app.models.models import (
    AIGenerationLog,
    EmailLog,
    ExamAccessCode,
    ExamAttempt,
    ExamQuestionAllocation,
    ExamReminder,
    QuestionBank,
)

client = TestClient(app)


def _admin_headers():
    r = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "teacher@brightinfotech.example", "password": "AdminSecret!123"},
    )
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _student_headers(username: str, password: str):
    r = client.post("/api/v1/auth/student/login", json={"identifier": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _build_bank_payload(seed_tag: str, allowed_topics: list[str], variant: int = 1) -> str:
    """Build valid 3-type shared bank questions matching strictly mcq, output_based, and coding."""
    spec = (
        [("mcq", 1.5)] * 20
        + [("output_based", 1.5)] * 14
        + [("coding", 4.0)] * 8
    )
    diffs = ["easy"] * 14 + ["medium"] * 16 + ["hard"] * 12

    mcq_verbs = [
        "select the valid expression",
        "identify which built-in statement compiles cleanly",
        "determine the mutable container syntax",
    ]
    unique_angles = [
        "integer overflow arithmetic", "floating rounding precision", "boolean truthiness evaluation",
        "string slicing offsets", "tuple unpacking swap", "list comprehension filtering",
        "set union operations", "dictionary key hashing", "while sentinel breaks",
        "for enumerate indexing", "range step increments", "nested loop early exit",
        "lambda closure binding", "default mutable arguments", "keyword argument unpacking",
        "recursive base conditions", "generator yield suspension", "decorator wrapper closure",
        "inheritance method resolution", "property getter encapsulation", "dunder repr formatting",
        "classmethod factory pattern", "staticmethod namespace helper", "exception try finally",
        "context manager protocol", "zip iterator pairing", "any predicate scan",
        "all truth aggregation", "sorted key transform", "map projection helper",
        "filter predicate pass", "dict get default", "set intersection rule",
        "slice step reversal", "fstring alignment spec", "bitwise mask flag",
        "ternary branch pick", "unpack star rest", "bytes decode utf8",
        "deque appendleft op", "counter tally update", "defaultdict factory list",
    ]

    questions = []
    for i, ((qtype, marks), diff) in enumerate(zip(spec, diffs), start=1):
        topic = allowed_topics[(i - 1) % len(allowed_topics)]
        angle = unique_angles[(i - 1) % len(unique_angles)]
        base = {
            "course_name": "Python Programming",
            "topic": topic,
            "difficulty": diff,
            "question_type": qtype,
            "marks": marks,
        }
        v_suffix = f"batch{variant}_case{i}_{seed_tag}"
        if qtype == "mcq":
            verb = mcq_verbs[(variant - 1) % len(mcq_verbs)]
            base.update({
                "question_text": f"Considering {topic} ({angle}), {verb} for {v_suffix}?",
                "options": [f"val_{v_suffix}_ok", f"val_{v_suffix}_b", f"val_{v_suffix}_c", f"val_{v_suffix}_d"],
                "correct_answer": f"val_{v_suffix}_ok",
                "explanation": "Option A evaluates cleanly.",
            })
        elif qtype == "output_based":
            base.update({
                "question_text": f"Trace stdout for {angle} snippet {v_suffix}:",
                "code_snippet": f"num_{variant}_{i} = {i + variant * 10}\nprint(num_{variant}_{i} * 2)",
                "options": [str((i + variant * 10) * 2), str(i + 1), str(i), "Error"],
                "correct_answer": str((i + variant * 10) * 2),
                "explanation": "Multiplies input variable by 2.",
            })
        else:  # coding
            base.update({
                "question_text": f"Implement {angle} solver {v_suffix}: Read integer n and print n + {i}.",
                "constraints": "1 <= n <= 10000",
                "input_description": "Single integer n",
                "output_description": f"Single integer n + {i}",
                "starter_code": "n = int(input())\n",
                "reference_solution": f"n = int(input())\nprint(n + {i})",
                "public_test_cases": [{"input": "5\n", "expected_output": str(5 + i), "weight": 1.0}],
                "hidden_test_cases": [{"input": "10\n", "expected_output": str(10 + i), "weight": 1.0}],
            })
        questions.append(base)
    return json.dumps({"questions": questions})


def test_v2_tests_1_to_18_complete_ondemand_flow(monkeypatch):
    admin_hdrs = _admin_headers()
    topics = ["Variables", "Loops", "Functions", "Dictionaries", "OOP"]

    # Configure Primary Gemini + Verified Fallback Groq on Settings
    client.put(
        "/api/v1/admin/settings",
        headers=admin_hdrs,
        json={
            "default_ai_provider": "gemini",
            "ai_model": "gemini-2.5-flash",
            "ai_api_key": "AIzaSyTestPrimaryGeminiKey12345",
            "fallback_ai_provider": "groq",
            "fallback_ai_model": "llama-3.3-70b-versatile",
            "fallback_ai_api_key": "gsk_TestFallbackGroqKey12345",
        },
    )

    # Mark fallback verified via mocked test-connection
    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", lambda *_a, **_kw: "OK")
    fb_test = client.post(
        "/api/v1/admin/questions/ai/test-connection",
        headers=admin_hdrs,
        json={"target": "fallback"},
    )
    assert fb_test.status_code == 200

    # Syllabus TXT upload parse (TEST 1)
    doc_resp = client.post(
        "/api/v1/admin/exams/parse-syllabus-doc",
        headers=admin_hdrs,
        files={"file": ("syllabus.txt", io.BytesIO(b"Topics: Variables, Loops, Functions, Dictionaries, OOP"), "text/plain")},
    )
    assert doc_resp.status_code == 200
    syllabus_text = doc_resp.json()["syllabus_text"]

    # TEST 2: Create batch with 10 students
    batch = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "V2 Cohort 10", "course_name": "Python Programming"},
    ).json()
    students = []
    for idx in range(1, 11):
        st = client.post(
            "/api/v1/admin/students",
            headers=admin_hdrs,
            json={
                "full_name": f"Cohort Student {idx}",
                "username": f"cohort_s{idx}",
                "email": f"cohort{idx}@student.example",
                "password": "StudentPass!99",
                "batch_ids": [batch["id"]],
            },
        )
        assert st.status_code == 201
        students.append(st.json()["student"])

    # TEST 1: Create 50 marks, 25 questions, 60 mins, mixed difficulty exam (strictly 3 allowed types)
    ex_resp = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "V2 Pre-Generated Python Final",
            "course_name": "Python Programming",
            "batch_id": batch["id"],
            "syllabus_topics": topics,
            "syllabus_text": syllabus_text,
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 60,
            "total_marks": 50,
            "passing_percentage": 40,
            "mcq_count": 12,
            "output_count": 8,
            "coding_count": 5,
            "easy_count": 8,
            "medium_count": 10,
            "hard_count": 7,
            "difficulty": "mixed",
            "warning_threshold": 3,
            "results_released": False,
        },
    )
    assert ex_resp.status_code == 201, ex_resp.text
    exam_id = ex_resp.json()["id"]
    assert ex_resp.json()["assigned_student_count"] == 10

    # Verify Resend endpoints were removed cleanly (Module 10)
    assert client.post("/api/v1/admin/settings/test-resend", headers=admin_hdrs, json={}).status_code == 404
    assert client.post("/api/v1/webhooks/resend", json={}).status_code == 404

    # TEST 3: Publishing BEFORE paper pre-generation is blocked cleanly!
    pub_blocked = client.post(f"/api/v1/admin/exams/{exam_id}/status?new_status=live", headers=admin_hdrs)
    assert pub_blocked.status_code == 400

    # Pre-generate bank & student papers with Primary Gemini failing over automatically to Verified Fallback Groq!
    gen_calls = []

    def _fallback_succeeds_mock(_sys, _usr, provider_override=None, **_kw):
        gen_calls.append(provider_override)
        if provider_override == "gemini":
            raise AIProviderError(503, "Primary Gemini 503")
        tag = f"FB_{len(gen_calls)}"
        return _build_bank_payload(tag, topics, variant=len(gen_calls))

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _fallback_succeeds_mock)
    prep_resp = client.post(
        f"/api/v1/admin/exams/{exam_id}/generate-papers",
        headers=admin_hdrs,
        json={"provider": "gemini", "background": False, "reserve_ratio": 1.6},
    )
    assert prep_resp.status_code == 200, prep_resp.text
    assert prep_resp.json()["papers_generated"] == 10, prep_resp.json()
    assert prep_resp.json()["papers_ready"] is True
    assert "gemini" in gen_calls and "groq" in gen_calls

    # Publish & issue Excel access codes (zero emails!)
    pub = client.post(f"/api/v1/admin/exams/{exam_id}/status?new_status=live", headers=admin_hdrs)
    assert pub.status_code == 200, pub.text
    assert "invitation_summary" not in pub.json()

    # Fetch Excel access codes for Student 1 & Student 2
    codes_resp = client.get(f"/api/v1/admin/exams/{exam_id}/codes", headers=admin_hdrs).json()
    code_map = {d["student_id"]: d["access_code"] for d in codes_resp["codes"]}
    s1_code = code_map[students[0]["id"]]
    s2_code = code_map[students[1]["id"]]

    s1_hdrs = _student_headers("cohort_s1", "StudentPass!99")
    s2_hdrs = _student_headers("cohort_s2", "StudentPass!99")

    # Module 1 & 9 RULE: Even if ALL AI providers are completely broken/outaged at exam time, students MUST start seamlessly from DB!
    def _always_fail(*_a, **_kw):
        raise AssertionError("Student start must NEVER call external AI!")

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _always_fail)

    # TEST 4: Student 1 starts exam -> instant DB load -> 25Q / 50 marks
    s1_start = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s1_hdrs,
        json={"access_code": s1_code, "camera_consent_given": True},
    )
    assert s1_start.status_code == 200, s1_start.text
    s1_data = s1_start.json()
    s1_att = s1_data["attempt_id"]
    s1_session_tok = s1_data["session_token"]
    s1_qs = s1_data["questions"]

    # TEST 7, 8, 9: Validate exact counts, marks, syllabus adherence, difficulty & 3-type distribution
    assert len(s1_qs) == 25
    assert round(sum(q["marks"] for q in s1_qs), 2) == 50.0
    assert all(q["topic"] in topics for q in s1_qs)
    from collections import Counter
    tc = Counter(q["question_type"] for q in s1_qs)
    dc = Counter(q["difficulty"] for q in s1_qs)
    assert tc == {"mcq": 12, "output_based": 8, "coding": 5}
    assert dc == {"easy": 8, "medium": 10, "hard": 7}

    # TEST 12: Timer starts after paper load with exact 60-min window
    assert 3590 <= s1_data["remaining_seconds"] <= 3600

    # TEST 10 & 11: Repeated Start Exam + Refresh Paper returns SAME attempt & SAME questions WITHOUT calling AI
    s1_retry_start = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s1_hdrs,
        json={"access_code": s1_code, "camera_consent_given": True},
    )
    assert s1_retry_start.status_code == 200
    assert s1_retry_start.json()["attempt_id"] == s1_att
    assert [q["question_id"] for q in s1_retry_start.json()["questions"]] == [q["question_id"] for q in s1_qs]

    # TEST 5 & 6: Student 2 starts exam -> gets pre-generated 25 questions distinct from Student 1 (no identical ordered signature)
    s2_start = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=s2_hdrs,
        json={"access_code": s2_code, "camera_consent_given": True},
    )
    assert s2_start.status_code == 200, s2_start.text
    s2_qs = s2_start.json()["questions"]
    assert len(s2_qs) == 25
    assert [q["question_id"] for q in s1_qs] != [q["question_id"] for q in s2_qs]

    # Answer MCQ, output_based, and coding questions + anti-cheat monitoring
    mcq_q = next(q for q in s1_qs if q["question_type"] == "mcq")
    out_q = next(q for q in s1_qs if q["question_type"] == "output_based")
    coding_q = next(q for q in s1_qs if q["question_type"] == "coding")

    assert client.post(
        f"/api/v1/student/attempts/{s1_att}/answers",
        headers={**s1_hdrs, "X-Exam-Session-Token": s1_session_tok},
        json={"question_id": mcq_q["question_id"], "selected_option": mcq_q["options"][0]},
    ).status_code == 200

    assert client.post(
        f"/api/v1/student/attempts/{s1_att}/answers",
        headers={**s1_hdrs, "X-Exam-Session-Token": s1_session_tok},
        json={"question_id": out_q["question_id"], "selected_option": out_q["options"][0]},
    ).status_code == 200

    # TEST 14: Sandbox isolation + weighted coding evaluation
    blocked = client.post(
        f"/api/v1/student/attempts/{s1_att}/run-code",
        headers=s1_hdrs,
        json={"question_id": coding_q["question_id"], "source_code": "import subprocess\nprint(1)", "stdin_input": ""},
    )
    assert blocked.status_code == 200 and blocked.json()["status"] == "blocked"

    # Extract coding Q index from prompt "print n + i."
    idx_str = coding_q["question_text"].split("print n + ")[1].rstrip(".")
    assert client.post(
        f"/api/v1/student/attempts/{s1_att}/submit-code",
        headers=s1_hdrs,
        json={"question_id": coding_q["question_id"], "source_code": f"n = int(input())\nprint(n + {idx_str})"},
    ).json()["passed_tests"] == 2

    # TEST 17c: Anti-cheating monitoring (copy_attempt, multiple_session_detected via mismatched header)
    mon = client.post(
        f"/api/v1/student/attempts/{s1_att}/monitoring",
        headers={**s1_hdrs, "X-Exam-Session-Token": "wrong-second-tab-token"},
        json={"event_type": "copy_attempt", "details": {"src": "question"}},
    )
    assert mon.status_code == 200
    assert mon.json()["warning_count"] == 2  # mismatched session token (+1) + copy_attempt (+1)

    # TEST 11: Refresh paper preserves saved answers
    restored = client.get(f"/api/v1/student/attempts/{s1_att}/paper", headers=s1_hdrs).json()
    restored_out = next(q for q in restored["questions"] if q["question_id"] == out_q["question_id"])
    assert restored_out["selected_option"] == out_q["options"][0]

    # Submit Student 1 & release results
    sub1 = client.post(f"/api/v1/student/attempts/{s1_att}/submit", headers=s1_hdrs)
    assert sub1.status_code == 200
    client.post(f"/api/v1/admin/exams/{exam_id}/release-results?released=true", headers=admin_hdrs)

    # TEST 13: Auto-submit on expiry for Student 2
    s2_att = s2_start.json()["attempt_id"]
    db = SessionLocal()
    try:
        att2 = db.query(ExamAttempt).filter(ExamAttempt.id == s2_att).first()
        att2.expires_at = datetime.now(timezone.utc) - timedelta(seconds=30)
        db.commit()
    finally:
        db.close()
    auto_sub = client.post(f"/api/v1/student/attempts/{s2_att}/submit?auto_submitted=true", headers=s2_hdrs)
    assert auto_sub.status_code == 200 and auto_sub.json()["status"] == "auto_submitted"

    # TEST 15 & 18: Statistics, Analytics, Excel (.xlsx), PDF, Overview KPIs, AI Logs
    stats = client.get(f"/api/v1/admin/exams/{exam_id}/statistics", headers=admin_hdrs)
    assert stats.status_code == 200
    assert stats.json()["total_assigned"] == 10
    assert stats.json()["attempted_count"] == 2
    assert stats.json()["absent_count"] == 8

    xlsx_resp = client.get(f"/api/v1/admin/results/export-excel?exam_id={exam_id}", headers=admin_hdrs)
    assert xlsx_resp.status_code == 200
    assert "spreadsheetml" in xlsx_resp.headers["content-type"]
    assert xlsx_resp.content[:2] == b"PK"

    res1 = client.get(f"/api/v1/student/results/{s1_att}", headers=s1_hdrs).json()
    assert res1["ai_insights"]
    assert {d["difficulty"] for d in res1["difficulty_breakdown"]} == {"easy", "medium", "hard"}

    # Verify student dashboard returns batches and released results cleanly
    dash = client.get("/api/v1/student/dashboard", headers=s1_hdrs)
    assert dash.status_code == 200
    assert len(dash.json()["student"]["batches"]) == 1
    assert len(dash.json()["results"]) == 1

    overview = client.get("/api/v1/admin/overview", headers=admin_hdrs).json()
    assert "active_exams" in overview["metrics"]
    assert "pending_invitations" in overview["metrics"]
    assert overview["ai_health"]["success_count"] >= 1

    ai_logs = client.get(f"/api/v1/admin/ai-logs?exam_id={exam_id}", headers=admin_hdrs).json()
    assert len(ai_logs) >= 1


def test_chunked_generation_recovers_from_malformed_item(monkeypatch):
    """If an AI model emits one malformed question (e.g. options=[] on output_based), keep valid items and retry the missing slot cleanly."""
    from app.ai.question_generator import generate_unique_student_exam_set
    from app.schemas.schemas import AIGenerateRequest

    calls = {"n": 0}

    def _flaky_chunk_llm(*_a, **_kw):
        calls["n"] += 1
        if calls["n"] == 1:
            return json.dumps({
                "questions": [
                    {
                        "course_name": "Python Programming",
                        "topic": "Variables",
                        "difficulty": "easy",
                        "question_type": "mcq",
                        "question_text": "Which literal creates a float value?",
                        "marks": 2.0,
                        "options": ["3.14", "3", "'3'", "True"],
                        "correct_answer": "3.14",
                    },
                    {
                        "course_name": "Python Programming",
                        "topic": "Loops",
                        "difficulty": "medium",
                        "question_type": "output_based",
                        "question_text": "Malformed output question missing options",
                        "code_snippet": "print(1 + 2)",
                        "marks": 2.0,
                        "options": [],
                        "correct_answer": "3",
                    },
                ]
            })
        return json.dumps({
            "questions": [
                {
                    "course_name": "Python Programming",
                    "topic": "Loops",
                    "difficulty": "medium",
                    "question_type": "output_based",
                    "question_text": "Trace loop summation output cleanly.",
                    "code_snippet": "s = 0\nfor k in [1, 2]:\n    s += k\nprint(s)",
                    "marks": 2.0,
                    "options": ["3", "2", "1", "0"],
                    "correct_answer": "3",
                }
            ]
        })

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _flaky_chunk_llm)
    req = AIGenerateRequest(
        course_name="Python Programming",
        completed_topics=["Variables", "Loops"],
        mcq_count=1,
        output_count=1,
        easy_count=1,
        medium_count=1,
        total_marks=10.0,
    )
    items, meta = generate_unique_student_exam_set(
        req=req,
        primary_config={"provider": "groq", "model": "openai/gpt-oss-20b", "api_key": "gsk_dummy"},
    )
    assert calls["n"] == 2
    assert len(items) == 2
    assert meta["question_count"] == 2
    assert round(sum(q["marks"] for q in items), 2) == 10.0


def test_429_retry_after_parses_groq_wait_time(monkeypatch):
    """HTTP 429 containing 'Please try again in 10.1775s' honors the requested cooldown before retrying."""
    from app.ai.question_generator import _retry_with_backoff

    slept = []
    calls = {"n": 0}
    monkeypatch.setattr("app.ai.question_generator.time.sleep", lambda s: slept.append(s))

    def _flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
            resp = httpx.Response(
                429,
                request=req,
                text='{"error":{"message":"Rate limit reached on TPM: Limit 8000. Please try again in 10.1775s"}}',
            )
            raise httpx.HTTPStatusError("429", request=req, response=resp)
        return "OK"

    res = _retry_with_backoff(_flaky, provider="groq", model="openai/gpt-oss-20b", api_key="gsk_test")
    assert res == "OK"
    assert calls["n"] == 2
    assert len(slept) == 1 and 10.0 <= slept[0] <= 12.0
