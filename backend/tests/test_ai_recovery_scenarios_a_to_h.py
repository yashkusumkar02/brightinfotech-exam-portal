"""Comprehensive verification suite for Scenarios A-H: Quota Management, Targeted Recovery,
Multi-Layer Duplicate Detection, Parse/Validation Telemetry, Provider Failover, and DB Paper Assembly.
"""

from datetime import date, datetime, timedelta, timezone
import json
import os
import sys

from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"
os.environ["SANDBOX_MODE"] = "local_isolated"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.ai.question_generator import (
    AIProviderError,
    BatchParseError,
    _extract_json_payload,
    classify_duplicate,
    compute_question_fingerprint,
    compute_structural_signature,
)
from app.core.database import SessionLocal
from app.main import app
from app.models.models import Exam, ExamGenerationJob, ExamGenerationLog, QuestionBank, StudentExamPaper

client = TestClient(app)


def _admin_headers():
    r = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "teacher@brightinfotech.example", "password": "AdminSecret!123"},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


_MCQ_CONCEPTS = [
    "mutable default argument persistence across calls",
    "generator exhaustion after single iteration pass",
    "dictionary key hashability constraints for nested tuples",
    "closure late binding inside loop lambda expressions",
    "negative stride slicing boundaries on strings",
    "set symmetric difference operator precedence behavior",
    "try finally return value override mechanics",
    "shallow copy aliasing inside nested two dimensional lists",
    "ternary conditional short circuit evaluation order",
    "starred unpacking assignment into variable length head",
    "boolean short circuiting with non empty container truthiness",
    "recursion base case depth limit without memoization",
]


def _make_mcq(idx: int, topic: str = "Variables", diff: str = "medium"):
    concept = _MCQ_CONCEPTS[(idx - 1) % len(_MCQ_CONCEPTS)]
    return {
        "course_name": "Python Programming",
        "topic": topic,
        "difficulty": diff,
        "question_type": "mcq",
        "question_text": f"[Scenario MCQ #{idx}] Which outcome describes {concept} (case {idx * 17})?",
        "marks": 2.0,
        "options": [f"val_{idx}_ok", f"val_{idx}_b", f"val_{idx}_c", f"val_{idx}_d"],
        "correct_answer": f"val_{idx}_ok",
        "explanation": "Matches Python evaluation.",
    }


def _make_output(idx: int, topic: str = "Loops", diff: str = "medium"):
    base = idx * 7 + 3
    return {
        "course_name": "Python Programming",
        "topic": topic,
        "difficulty": diff,
        "question_type": "output_based",
        "question_text": f"[Scenario Output #{idx}] Trace loop accumulator with step modulus {idx + 2}:",
        "code_snippet": (
            f"total_{idx} = {base}\n"
            f"for k_{idx} in range(1, {(idx % 3) + 3}):\n"
            f"    if k_{idx} % 2 == 1:\n"
            f"        total_{idx} += k_{idx} * {idx + 1}\n"
            f"print(total_{idx})"
        ),
        "marks": 2.0,
        "options": [str(base + (idx + 1)), str(base + 1), str(base), "0"],
        "correct_answer": str(base + (idx + 1)),
        "explanation": "Evaluates loop condition.",
    }


def _make_coding(idx: int, topic: str = "Functions", diff: str = "medium"):
    mult = idx + 2
    return {
        "course_name": "Python Programming",
        "topic": topic,
        "difficulty": diff,
        "question_type": "coding",
        "question_text": f"[Scenario Coding #{idx}] Read integer n and output n multiplied by {mult} plus {idx}.",
        "input_description": "Single integer n",
        "output_description": f"Output integer n * {mult} + {idx}",
        "constraints": "1 <= n <= 1000",
        "marks": 5.0,
        "options": [],
        "starter_code": "# Write your code here\n",
        "reference_solution": f"n = int(input())\nprint(n * {mult} + {idx})",
        "public_test_cases": [{"input": "2", "expected_output": str(2 * mult + idx), "weight": 1.0}],
        "hidden_test_cases": [{"input": "5", "expected_output": str(5 * mult + idx), "weight": 1.0}],
    }


def _seed_question_bank_rows(exam_id: str, mcq_n: int, out_n: int, code_n: int) -> list[str]:
    db = SessionLocal()
    created_ids: list[str] = []
    try:
        for i in range(1, mcq_n + 1):
            q = _make_mcq(i)
            fp = compute_question_fingerprint(q["question_text"], None)
            row = QuestionBank(
                exam_id=exam_id,
                question_bank_version=1,
                question_fingerprint=fp,
                course_name=q["course_name"],
                topic=q["topic"],
                difficulty=q["difficulty"],
                question_type="mcq",
                question_text=q["question_text"],
                marks=2.0,
                options=q["options"],
                correct_answer=q["correct_answer"],
                explanation=q["explanation"],
                syllabus_topic_verified=True,
                validation_status="valid",
                is_ai_generated=True,
                is_approved=True,
            )
            db.add(row)
            db.flush()
            created_ids.append(row.id)
        for i in range(1, out_n + 1):
            q = _make_output(i)
            fp = compute_question_fingerprint(q["question_text"], q["code_snippet"])
            sfp = compute_structural_signature("output_based", q["question_text"], q["code_snippet"], None, q["correct_answer"])
            row = QuestionBank(
                exam_id=exam_id,
                question_bank_version=1,
                question_fingerprint=fp,
                structural_fingerprint=sfp,
                course_name=q["course_name"],
                topic=q["topic"],
                difficulty=q["difficulty"],
                question_type="output_based",
                question_text=q["question_text"],
                code_snippet=q["code_snippet"],
                marks=2.0,
                options=q["options"],
                correct_answer=q["correct_answer"],
                explanation=q["explanation"],
                syllabus_topic_verified=True,
                validation_status="valid",
                is_ai_generated=True,
                is_approved=True,
            )
            db.add(row)
            db.flush()
            created_ids.append(row.id)
        for i in range(1, code_n + 1):
            q = _make_coding(i)
            fp = compute_question_fingerprint(q["question_text"], None)
            sfp = compute_structural_signature(
                "coding", q["question_text"], None, q["reference_solution"], None, [*q["public_test_cases"], *q["hidden_test_cases"]]
            )
            row = QuestionBank(
                exam_id=exam_id,
                question_bank_version=1,
                question_fingerprint=fp,
                structural_fingerprint=sfp,
                course_name=q["course_name"],
                topic=q["topic"],
                difficulty=q["difficulty"],
                question_type="coding",
                question_text=q["question_text"],
                marks=5.0,
                options=[],
                starter_code=q["starter_code"],
                reference_solution=q["reference_solution"],
                public_test_cases=q["public_test_cases"],
                hidden_test_cases=q["hidden_test_cases"],
                syllabus_topic_verified=True,
                validation_status="valid",
                is_ai_generated=True,
                is_approved=True,
            )
            db.add(row)
            db.flush()
            created_ids.append(row.id)
        db.commit()
    finally:
        db.close()
    return created_ids


def test_multilayer_duplicate_detector_layers_a_b_c():
    seen_fps: set[str] = set()
    seen_struct: set[str] = set()
    seen_tokens: list[set[str]] = []
    code_tokens: list[set[str]] = []

    q1 = _make_coding(1)
    fp1 = compute_question_fingerprint(q1["question_text"], None)
    sfp1 = compute_structural_signature(
        "coding", q1["question_text"], None, q1["reference_solution"], None, [*q1["public_test_cases"], *q1["hidden_test_cases"]]
    )
    seen_fps.add(fp1)
    assert sfp1 is not None
    seen_struct.add(sfp1)

    # Layer A: identical question text
    is_dup, layer = classify_duplicate(q1["question_text"], None, seen_fps, seen_tokens, structural_signature=sfp1, existing_structural=seen_struct)
    assert is_dup is True and layer == "exact"

    # Layer C: renamed variable clone with identical AST & test-case pattern
    renamed_ref = "alpha_val = int(input())\nprint(alpha_val * 3 + 1)"
    sfp_clone = compute_structural_signature(
        "coding", "Different wording asking to read x and compute x * 3 + 1.", None, renamed_ref, None, q1["public_test_cases"] + q1["hidden_test_cases"]
    )
    is_dup_c, layer_c = classify_duplicate(
        "Different wording asking to read x and compute x * 3 + 1.",
        None,
        seen_fps,
        seen_tokens,
        structural_signature=sfp_clone,
        existing_structural=seen_struct,
    )
    assert is_dup_c is True and layer_c == "structural"

    # Layer B: Two output_based questions sharing identical boilerplate stem but DIFFERENT code snippets MUST NOT collide
    o1_code = "nums = [2, 4, 6]\nprint(sum(nums))"
    o2_code = "word = 'python'\nprint(word[::-1].upper())"
    o1_fp = compute_question_fingerprint("What will be the output of the following Python code?", o1_code)
    o2_sfp = compute_structural_signature("output_based", "What will be the output of the following Python code?", o2_code, None, "NOHTYP")
    from app.ai.question_generator import _meaningful_tokens
    is_dup_diff, _ = classify_duplicate(
        "What will be the output of the following Python code?",
        o2_code,
        {o1_fp},
        [_meaningful_tokens("What will be the output of the following Python code?", o1_code)],
        structural_signature=o2_sfp,
        existing_structural=set(),
        code_token_sets=[_meaningful_tokens("", o1_code)],
    )
    assert is_dup_diff is False


def test_scenarios_a_b_g_h_33_of_35_missing_2_output_and_assemble_without_ai(monkeypatch):
    admin_hdrs = _admin_headers()

    batch = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Recovery Scenarios Batch 10", "course_name": "Python Programming"},
    ).json()
    students = []
    for i in range(1, 11):
        res = client.post(
            "/api/v1/admin/students",
            headers=admin_hdrs,
            json={
                "full_name": f"Scenario Student {i}",
                "username": f"scen_stu_{i}",
                "email": f"scen_stu_{i}@brightinfotech.example",
                "password": "PassScenario!1",
                "batch_ids": [batch["id"]],
            },
        )
        assert res.status_code == 201, res.text
        students.append(res.json()["student"])

    # Configure exam: 35 questions total when reserve_ratio=1.0 -> 10 mcq, 10 output_based, 15 coding
    ex_resp = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "35-Question Recovery Exam",
            "course_name": "Python Programming",
            "batch_id": batch["id"],
            "syllabus_topics": ["Variables", "Loops", "Functions"],
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 60,
            "total_marks": 85,
            "passing_percentage": 40,
            "mcq_count": 10,
            "output_count": 10,
            "coding_count": 15,
            "easy_count": 7,
            "medium_count": 18,
            "hard_count": 10,
            "difficulty": "mixed",
            "paper_reserve_ratio": 1.0,
        },
    )
    assert ex_resp.status_code == 201, ex_resp.text
    ex_id = ex_resp.json()["id"]

    # Seed 33/35 valid questions in DB: MCQ 10/10, Output 8/10 (2 missing!), Coding 15/15
    seeded_ids = _seed_question_bank_rows(ex_id, mcq_n=10, out_n=8, code_n=15)
    assert len(seeded_ids) == 33

    # Verify readiness check detects 33/35 with ONLY 2 output_based missing & blocks assemble cleanly without AI calls
    st_before = client.get(f"/api/v1/admin/exams/{ex_id}/generation-status", headers=admin_hdrs).json()
    r_before = st_before["readiness"]
    assert r_before["total_required"] == 35
    assert r_before["total_validated"] == 33
    assert r_before["total_missing"] == 2
    assert r_before["categories"]["mcq"]["missing"] == 0
    assert r_before["categories"]["output_based"]["validated"] == 8
    assert r_before["categories"]["output_based"]["missing"] == 2
    assert r_before["categories"]["coding"]["missing"] == 0
    assert r_before["ready_for_papers"] is False

    bad_asm = client.post(f"/api/v1/admin/exams/{ex_id}/assemble-papers", headers=admin_hdrs, json={"reserve_ratio": 1.0})
    assert bad_asm.status_code == 400
    assert "2 output prediction" in bad_asm.json()["detail"].lower()

    # Configure active provider
    for p in ("gemini", "openrouter", "ollama", "openai", "groq", "anthropic", "openai_compatible"):
        client.put(f"/api/v1/admin/ai-providers/{p}", headers=admin_hdrs, json={"is_enabled": False})
    assert client.put(
        "/api/v1/admin/ai-providers/groq",
        headers=admin_hdrs,
        json={"is_enabled": True, "role": "primary", "model_name": "llama-3.3-70b-versatile", "api_key": "gsk_ScenarioRecovery123"},
    ).status_code == 200

    prompts_seen: list[str] = []

    def _only_two_missing_output(_sys, usr, _prov=None, **_kw):
        prompts_seen.append(usr)
        assert "Counts: output_based=2" in usr
        assert "STRICTLY ONLY question_type='output_based'" in usr
        return json.dumps({"questions": [_make_output(9), _make_output(10)]})

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _only_two_missing_output)

    # Scenarios A & B: retry-failed-categories generates ONLY the 2 missing output_based questions!
    rec = client.post(
        f"/api/v1/admin/exams/{ex_id}/retry-failed-categories",
        headers=admin_hdrs,
        json={"reserve_ratio": 1.0, "background": False, "assemble_if_ready": False},
    )
    assert rec.status_code == 200, rec.text
    rj = rec.json()
    assert len(prompts_seen) == 1
    assert rj["readiness"]["total_validated"] == 35
    assert rj["readiness"]["total_missing"] == 0
    assert rj["readiness"]["categories"]["output_based"]["validated"] == 10
    assert rj["readiness"]["bank_complete"] is True

    # Confirm original 33 IDs remain intact in DB (nothing regenerated)
    bank_rows = client.get(f"/api/v1/admin/exams/{ex_id}/question-bank", headers=admin_hdrs).json()
    bank_ids = {b["id"] for b in bank_rows}
    assert set(seeded_ids).issubset(bank_ids)
    assert len(bank_ids) == 35

    # Scenarios G & H: Assemble 10 varied student papers with ZERO LLM calls!
    def _no_ai_allowed(*_a, **_kw):
        raise AssertionError("assemble-papers MUST NOT invoke LLM!")

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _no_ai_allowed)
    asm = client.post(
        f"/api/v1/admin/exams/{ex_id}/assemble-papers",
        headers=admin_hdrs,
        json={"reserve_ratio": 1.0},
    )
    assert asm.status_code == 200, asm.text
    aj = asm.json()
    assert aj["papers_ready"] is True
    assert aj["papers_generated"] == 10


def test_scenarios_c_d_e_f_duplicates_parse_fail_failover_and_resume(monkeypatch):
    admin_hdrs = _admin_headers()

    batch = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Scenarios CDEF Batch", "course_name": "Python Programming"},
    ).json()
    stu = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "CDEF Student",
            "username": "cdef_stu_1",
            "email": "cdef1@brightinfotech.example",
            "password": "PassCdef!1",
            "batch_ids": [batch["id"]],
        },
    ).json()["student"]

    ex_id = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Scenarios C D E F Exam",
            "course_name": "Python Programming",
            "batch_id": batch["id"],
            "syllabus_topics": ["Variables", "Loops", "Functions"],
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 45,
            "total_marks": 20,
            "passing_percentage": 40,
            "mcq_count": 10,
            "output_count": 0,
            "coding_count": 0,
            "easy_count": 2,
            "medium_count": 5,
            "hard_count": 3,
            "difficulty": "mixed",
            "paper_reserve_ratio": 1.0,
        },
    ).json()["id"]

    for p in ("gemini", "openrouter", "ollama", "openai", "grok", "anthropic", "openai_compatible"):
        client.put(f"/api/v1/admin/ai-providers/{p}", headers=admin_hdrs, json={"is_enabled": False})
    client.put(
        "/api/v1/admin/ai-providers/gemini",
        headers=admin_hdrs,
        json={"is_enabled": True, "role": "primary", "model_name": "gemini-2.5-flash", "api_key": "AIzaSyPrimaryCDEF12345"},
    )
    client.put(
        "/api/v1/admin/ai-providers/groq",
        headers=admin_hdrs,
        json={"is_enabled": True, "role": "fallback", "model_name": "llama-3.3-70b-versatile", "api_key": "gsk_FallbackCDEF12345"},
    )

    state = {"round": 0}

    def _cdef_mock(_sys, _usr, provider_override=None, **_kw):
        state["round"] += 1
        r = state["round"]
        # Scenario C (Round 1): Return 10 items where 6 are identical duplicates of #1, leaving 4 unique
        if r == 1:
            unique_4 = [_make_mcq(1), _make_mcq(2), _make_mcq(3), _make_mcq(4)]
            dup_6 = [_make_mcq(1) for _ in range(6)]
            return json.dumps({"questions": unique_4 + dup_6})
        # Scenario D (Round 2): HTTP 200 but malformed JSON -> parse failure logged cleanly
        if r == 2:
            return "{malformed json without closing braces..."
        # Scenario E (Round 3): Primary provider throws outage -> failover to Groq
        if provider_override == "gemini" and r == 3:
            raise AIProviderError(503, "Gemini temporarily unavailable")
        # Scenario F interruption test: raise AIProviderError after saving 4 so total stops cleanly; or finish remaining 6!
        return json.dumps({"questions": [_make_mcq(5), _make_mcq(6), _make_mcq(7), _make_mcq(8), _make_mcq(9), _make_mcq(10)]})

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _cdef_mock)
    res = client.post(
        f"/api/v1/admin/exams/{ex_id}/generate-papers",
        headers=admin_hdrs,
        json={"provider": "gemini", "background": False, "reserve_ratio": 1.0},
    )
    assert res.status_code == 200, res.text
    rj = res.json()
    assert rj["papers_ready"] is True
    assert rj["readiness"]["total_validated"] == 10

    logs = client.get(f"/api/v1/admin/exams/{ex_id}/generation-logs", headers=admin_hdrs).json()
    # Verify Scenario C telemetry (saved 4, 6 duplicates -> status="partial")
    partial_log = next(lg for lg in logs if lg["saved_count"] == 4 and lg["duplicate_count"] == 6)
    assert partial_log["status"] == "partial"
    assert partial_log["batch_status"] == "QUESTIONS_SAVED"
    # Verify Scenario D parse failure (never marked success!)
    parse_log = next(lg for lg in logs if "PARSE_FAILED" in (lg.get("message") or ""))
    assert parse_log["status"] in ("warning", "failed")
    assert parse_log["batch_status"] == "BATCH_FAILED"
    assert parse_log["saved_count"] == 0
    # Verify Scenario E fallback used groq
    assert any(lg["provider"] == "groq" and lg["saved_count"] == 6 for lg in logs)
    assert stu["id"]


def test_scenario_f_interrupted_at_29_valid_resumes_from_29(monkeypatch):
    admin_hdrs = _admin_headers()
    batch = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Scenario F Batch", "course_name": "Python Programming"},
    ).json()
    client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Scenario F Student",
            "username": "scen_f_1",
            "email": "scenf1@brightinfotech.example",
            "password": "PassScenF!1",
            "batch_ids": [batch["id"]],
        },
    )
    ex_id = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Scenario F Resume 29/35 Exam",
            "course_name": "Python Programming",
            "batch_id": batch["id"],
            "syllabus_topics": ["Variables", "Loops", "Functions"],
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 60,
            "total_marks": 85,
            "passing_percentage": 40,
            "mcq_count": 15,
            "output_count": 10,
            "coding_count": 10,
            "easy_count": 7,
            "medium_count": 18,
            "hard_count": 10,
            "difficulty": "mixed",
            "paper_reserve_ratio": 1.0,
        },
    ).json()["id"]

    # Seed 29 valid questions (15 MCQ, 10 Output, 4 Coding -> 6 Coding missing)
    saved_29 = _seed_question_bank_rows(ex_id, mcq_n=15, out_n=10, code_n=4)
    assert len(saved_29) == 29

    for p in ("gemini", "openrouter", "ollama", "openai", "grok", "anthropic", "openai_compatible"):
        client.put(f"/api/v1/admin/ai-providers/{p}", headers=admin_hdrs, json={"is_enabled": False})
    client.put(
        "/api/v1/admin/ai-providers/openrouter",
        headers=admin_hdrs,
        json={"is_enabled": True, "role": "primary", "model_name": "openai/gpt-4o-mini", "api_key": "sk-or-v1-ScenarioFKey123"},
    )

    # Phase 1: Interruption/outage on provider after 29 exist -> 29 MUST remain untouched!
    monkeypatch.setattr(
        "app.ai.question_generator._call_llm_provider",
        lambda *_a, **_kw: (_ for _ in ()).throw(AIProviderError(429, "Rate limit mid-job")),
    )
    interrupted = client.post(
        f"/api/v1/admin/exams/{ex_id}/generate-papers",
        headers=admin_hdrs,
        json={"background": False, "reserve_ratio": 1.0, "resume": True},
    ).json()
    assert interrupted["status"] == "partial_failed"
    assert interrupted["readiness"]["total_validated"] == 29
    assert interrupted["readiness"]["categories"]["coding"]["missing"] == 6

    # Phase 2: Resume via /generate-missing -> generates ONLY the 6 missing coding questions!
    def _resume_6_coding(_sys, usr, _prov=None, **_kw):
        assert "coding=" in usr and "STRICTLY ONLY question_type='coding'" in usr
        return json.dumps({"questions": [_make_coding(i) for i in range(5, 11)]})

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _resume_6_coding)
    resumed = client.post(
        f"/api/v1/admin/exams/{ex_id}/generate-missing",
        headers=admin_hdrs,
        json={"background": False, "reserve_ratio": 1.0, "assemble_if_ready": True},
    ).json()
    assert resumed["papers_ready"] is True
    assert resumed["readiness"]["total_validated"] == 35
    bank_ids = {b["id"] for b in client.get(f"/api/v1/admin/exams/{ex_id}/question-bank", headers=admin_hdrs).json()}
    assert set(saved_29).issubset(bank_ids)
    assert len(bank_ids) == 35


def test_extract_json_payload_handles_extra_data_multi_objects_and_think_tags():
    import pytest

    q1 = _make_mcq(1)
    q2 = _make_mcq(2)

    # 1. Valid JSON object followed by trailing prose containing curly braces (classic 'Extra data' failure)
    trailing_extra = json.dumps({"questions": [q1]}) + "\n\nNote: Use {0} placeholder formatting where needed."
    parsed1 = _extract_json_payload(trailing_extra)
    assert len(parsed1["questions"]) == 1
    assert parsed1["questions"][0]["question_text"] == q1["question_text"]

    # 2. Two concatenated JSON objects in one response
    concat_objs = json.dumps({"questions": [q1]}) + "\n" + json.dumps({"questions": [q2]})
    parsed2 = _extract_json_payload(concat_objs)
    assert len(parsed2["questions"]) == 2

    # 3. <think>...</think> reasoning preamble + multiple fenced JSON blocks + trailing explanation
    fenced_multi = (
        "<think>Let me craft two distinct questions.</think>\n"
        "Here are the requested questions:\n"
        "```json\n"
        + json.dumps({"questions": [q1]})
        + "\n```\n"
        "```json\n"
        + json.dumps({"questions": [q2]})
        + "\n```\nExtra trailing commentary {done}."
    )
    parsed3 = _extract_json_payload(fenced_multi)
    assert len(parsed3["questions"]) == 2

    # 4. Raw JSON array fallback
    raw_list = "Intro line\n" + json.dumps([q1, q2]) + "\nTrailing summary"
    parsed4 = _extract_json_payload(raw_list)
    assert len(parsed4["questions"]) == 2

    # 5. Genuinely truncated/unclosed JSON must still raise JSONDecodeError -> BatchParseError
    with pytest.raises(json.JSONDecodeError):
        _extract_json_payload("{malformed json without closing braces...")


def test_openrouter_extra_data_and_stale_running_job_recovery(monkeypatch):
    admin_hdrs = _admin_headers()
    batch = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "OpenRouter ExtraData Batch", "course_name": "Python Programming"},
    ).json()
    client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "OpenRouter Student",
            "username": "or_stu_1",
            "email": "or1@brightinfotech.example",
            "password": "PassOr!123",
            "batch_ids": [batch["id"]],
        },
    )
    ex_id = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "OpenRouter Extra Data Exam",
            "course_name": "Python Programming",
            "batch_id": batch["id"],
            "syllabus_topics": ["Variables", "Loops", "Functions"],
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 45,
            "total_marks": 8,
            "passing_percentage": 40,
            "mcq_count": 4,
            "output_count": 0,
            "coding_count": 0,
            "easy_count": 1,
            "medium_count": 2,
            "hard_count": 1,
            "difficulty": "mixed",
            "paper_reserve_ratio": 1.0,
        },
    ).json()["id"]

    for p in ("gemini", "openrouter", "ollama", "openai", "grok", "anthropic", "openai_compatible"):
        client.put(f"/api/v1/admin/ai-providers/{p}", headers=admin_hdrs, json={"is_enabled": False})
    client.put(
        "/api/v1/admin/ai-providers/openrouter",
        headers=admin_hdrs,
        json={"is_enabled": True, "role": "primary", "model_name": "google/gemini-3.5-flash-lite", "api_key": "sk-or-v1-TestExtraData123"},
    )

    call_cnt = {"n": 0}

    def _mock_openrouter_extra_data(_sys, _usr, provider_override=None, **_kw):
        call_cnt["n"] += 1
        assert provider_override == "openrouter"
        # Round 1: unparseable garbage -> must log non-zero tokens!
        if call_cnt["n"] == 1:
            return "{unclosed json"
        # Round 2: valid JSON with Extra data trailing commentary + second JSON chunk
        return (
            json.dumps({"questions": [_make_mcq(1), _make_mcq(2)]})
            + "\nExtra text {note}\n"
            + json.dumps({"questions": [_make_mcq(3), _make_mcq(4)]})
        )

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _mock_openrouter_extra_data)
    res = client.post(
        f"/api/v1/admin/exams/{ex_id}/generate-papers",
        headers=admin_hdrs,
        json={"provider": "openrouter", "model": "google/gemini-3.5-flash-lite", "background": False, "reserve_ratio": 1.0},
    )
    assert res.status_code == 200, res.text
    rj = res.json()
    assert rj["papers_ready"] is True
    assert rj["readiness"]["total_validated"] == 4
    assert rj["total_tokens"] > 0

    logs = client.get(f"/api/v1/admin/exams/{ex_id}/generation-logs", headers=admin_hdrs).json()
    parse_log = next(lg for lg in logs if "PARSE_FAILED" in (lg.get("message") or ""))
    assert parse_log["total_tokens"] > 0

    # Verify stale 'running' job auto-recovers in generation-status (so Render restarts don't freeze UI)
    db = SessionLocal()
    try:
        stale_job = ExamGenerationJob(
            exam_id=ex_id,
            status="running",
            question_bank_version=1,
            started_at=datetime.now(timezone.utc) - timedelta(minutes=15),
            updated_at=datetime.now(timezone.utc) - timedelta(minutes=15),
        )
        db.add(stale_job)
        db.commit()
    finally:
        db.close()

    st = client.get(f"/api/v1/admin/exams/{ex_id}/generation-status", headers=admin_hdrs).json()
    assert st["status"] in ("partial_failed", "failed")
    assert "stopped before completion" in (st.get("error_message") or "").lower()

    # Verify manual reset endpoint unlocks any active/stuck running job immediately
    db = SessionLocal()
    try:
        db.add(
            ExamGenerationJob(
                exam_id=ex_id,
                status="running",
                question_bank_version=1,
                started_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
    finally:
        db.close()

    reset_res = client.post(f"/api/v1/admin/exams/{ex_id}/reset-generation-job", headers=admin_hdrs)
    assert reset_res.status_code == 200, reset_res.text
    assert reset_res.json()["reset_count"] >= 1
    st_after = client.get(f"/api/v1/admin/exams/{ex_id}/generation-status", headers=admin_hdrs).json()
    assert st_after["status"] in ("partial_failed", "failed")


def test_long_topic_and_course_name_are_bounded_for_postgres_varchar(monkeypatch):
    admin_hdrs = _admin_headers()
    batch = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Long Topic Batch", "course_name": "Python Programming"},
    ).json()
    client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Long Topic Student",
            "username": "long_topic_1",
            "email": "longtopic1@brightinfotech.example",
            "password": "PassLong!123",
            "batch_ids": [batch["id"]],
        },
    )
    long_topic = "Variables Data Types Conditional Statements For Loops While Loops Lists Tuples Sets Dictionaries Functions " * 3
    ex_id = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Long Topic Postgres Safety Exam",
            "course_name": "Python Programming",
            "batch_id": batch["id"],
            "syllabus_topics": [long_topic],
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 45,
            "total_marks": 4,
            "passing_percentage": 40,
            "mcq_count": 2,
            "output_count": 0,
            "coding_count": 0,
            "easy_count": 1,
            "medium_count": 1,
            "hard_count": 0,
            "difficulty": "mixed",
            "paper_reserve_ratio": 1.0,
        },
    ).json()["id"]

    for p in ("gemini", "openrouter", "ollama", "openai", "grok", "anthropic", "openai_compatible"):
        client.put(f"/api/v1/admin/ai-providers/{p}", headers=admin_hdrs, json={"is_enabled": False})
    client.put(
        "/api/v1/admin/ai-providers/openrouter",
        headers=admin_hdrs,
        json={"is_enabled": True, "role": "primary", "model_name": "openai/gpt-4o-mini", "api_key": "sk-or-v1-LongTopicKey"},
    )

    q1 = _make_mcq(1)
    q2 = _make_mcq(2)
    q1["topic"] = long_topic
    q1["course_name"] = "Python Course " * 20
    q2["topic"] = long_topic
    q2["course_name"] = "Python Course " * 20

    monkeypatch.setattr(
        "app.ai.question_generator._call_llm_provider",
        lambda *_a, **_kw: json.dumps({"questions": [q1, q2]}),
    )
    res = client.post(
        f"/api/v1/admin/exams/{ex_id}/generate-papers",
        headers=admin_hdrs,
        json={"background": False, "reserve_ratio": 1.0},
    )
    assert res.status_code == 200, res.text
    assert res.json()["papers_ready"] is True

    db = SessionLocal()
    try:
        bank_rows = db.query(QuestionBank).filter(QuestionBank.exam_id == ex_id).all()
        assert len(bank_rows) == 2
        for row in bank_rows:
            assert len(row.topic) <= 150
            assert len(row.course_name) <= 150
            assert len(row.generated_by_provider or "") <= 150
    finally:
        db.close()
