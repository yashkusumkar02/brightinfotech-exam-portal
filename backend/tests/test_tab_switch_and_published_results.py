"""Verification suite for:
1) 2-strike tab-switch enforcement (1st = Final Warning, 2nd = Immediate Auto-End & Submit).
2) Admin publishing & enterprise diagnostic Result Scorecard (Marks, Cutoff Shortfall, Why Failed, Weak Areas, Rank, Q-by-Q Review, PDF).
"""

from datetime import date
import json
import os
import sys

from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"
os.environ["SANDBOX_MODE"] = "local_isolated"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.main import app

client = TestClient(app)


def _admin_headers():
    r = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "teacher@brightinfotech.example", "password": "AdminSecret!123"},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _student_headers(username: str, password: str):
    r = client.post(
        "/api/v1/auth/student/login",
        json={"identifier": username, "password": password},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _setup_two_type_mock(monkeypatch):
    def _mock(*_args, **_kwargs):
        return json.dumps({
            "questions": [
                {
                    "course_name": "Python Programming",
                    "topic": "Loops",
                    "difficulty": "easy",
                    "question_type": "mcq",
                    "question_text": "[Policy Test MCQ 1] What is len(range(2, 8, 2))?",
                    "marks": 5.0,
                    "options": ["3", "4", "2", "6"],
                    "correct_answer": "3",
                    "explanation": "Values are 2, 4, 6 so length is 3.",
                },
                {
                    "course_name": "Python Programming",
                    "topic": "Functions",
                    "difficulty": "medium",
                    "question_type": "mcq",
                    "question_text": "[Policy Test MCQ 2] Which keyword defines a generator function?",
                    "marks": 5.0,
                    "options": ["yield", "gen", "lambda", "async"],
                    "correct_answer": "yield",
                    "explanation": "A function containing yield becomes a generator.",
                },
                {
                    "course_name": "Python Programming",
                    "topic": "Dictionaries",
                    "difficulty": "medium",
                    "question_type": "coding",
                    "question_text": "[Policy Test Coding 1] Read integer x and print x * 10.",
                    "input_description": "Single integer x",
                    "output_description": "Print x * 10",
                    "constraints": "1 <= x <= 1000",
                    "marks": 10.0,
                    "options": [],
                    "starter_code": "# Write your code here\n",
                    "reference_solution": "x = int(input())\nprint(x * 10)",
                    "public_test_cases": [{"input": "3", "expected_output": "30", "weight": 1.0}],
                    "hidden_test_cases": [{"input": "7", "expected_output": "70", "weight": 1.0}],
                },
            ]
        })

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _mock)


def test_two_tab_switches_final_warning_then_auto_end_exam(monkeypatch):
    admin_hdrs = _admin_headers()
    for p in ("gemini", "openrouter", "ollama", "openai", "groq", "anthropic", "openai_compatible"):
        client.put(f"/api/v1/admin/ai-providers/{p}", headers=admin_hdrs, json={"is_enabled": False})
    client.put(
        "/api/v1/admin/ai-providers/groq",
        headers=admin_hdrs,
        json={"is_enabled": True, "role": "primary", "model_name": "llama-3.3-70b-versatile", "api_key": "gsk_TabPolicyTest123"},
    )
    _setup_two_type_mock(monkeypatch)

    batch = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Tab Switch Policy Batch", "course_name": "Python Programming"},
    ).json()
    stu = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Tab Policy Candidate",
            "username": "tab_cand_1",
            "email": "tab1@brightinfotech.example",
            "password": "PassTab!123",
            "batch_ids": [batch["id"]],
        },
    ).json()["student"]

    ex = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Tab Switch Enforcement Exam",
            "course_name": "Python Programming",
            "batch_id": batch["id"],
            "syllabus_topics": ["Loops", "Functions", "Dictionaries"],
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 45,
            "total_marks": 20,
            "passing_percentage": 50,
            "mcq_count": 2,
            "output_count": 0,
            "coding_count": 1,
            "easy_count": 1,
            "medium_count": 2,
            "hard_count": 0,
            "difficulty": "mixed",
            "monitor_tab_switch": True,
            "max_tab_switches": 2,
            "paper_reserve_ratio": 1.0,
        },
    )
    assert ex.status_code == 201, ex.text
    ex_id = ex.json()["id"]
    assert ex.json()["max_tab_switches"] == 2

    gen = client.post(f"/api/v1/admin/exams/{ex_id}/generate-papers", headers=admin_hdrs, json={"background": False, "reserve_ratio": 1.0})
    assert gen.status_code == 200 and gen.json()["papers_ready"] is True, gen.json()
    assert client.post(f"/api/v1/admin/exams/{ex_id}/status?new_status=live", headers=admin_hdrs).status_code == 200
    code = client.get(f"/api/v1/admin/exams/{ex_id}/codes", headers=admin_hdrs).json()["codes"][0]["access_code"]

    s_hdrs = _student_headers("tab_cand_1", "PassTab!123")
    start = client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=s_hdrs,
        json={"access_code": code, "camera_consent_given": True},
    )
    assert start.status_code == 200, start.text
    sj = start.json()
    assert sj["max_tab_switches"] == 2
    assert sj["tab_switch_count"] == 0
    att_id = sj["attempt_id"]
    sess_tok = sj["session_token"]
    m_hdrs = {**s_hdrs, "X-Exam-Session-Token": sess_tok}

    # Student answers 1 MCQ before switching tabs
    mcq_q = next(q for q in sj["questions"] if q["question_type"] == "mcq")
    assert client.post(
        f"/api/v1/student/attempts/{att_id}/answers",
        headers=m_hdrs,
        json={"question_id": mcq_q["question_id"], "selected_option": mcq_q["options"][0], "visited": True},
    ).status_code == 200

    # 1st Tab Switch -> FINAL WARNING only (exam continues)
    w1 = client.post(
        f"/api/v1/student/attempts/{att_id}/monitoring",
        headers=m_hdrs,
        json={"event_type": "tab_switch", "details": {"phase": "left"}},
    )
    assert w1.status_code == 200
    w1j = w1.json()
    assert w1j["tab_switch_count"] == 1
    assert w1j["max_tab_switches"] == 2
    assert w1j["is_final_warning"] is True
    assert w1j["exam_terminated"] is False
    assert w1j["auto_submitted"] is False

    # Return telemetry does NOT count as a second tab switch
    ret = client.post(
        f"/api/v1/student/attempts/{att_id}/monitoring",
        headers=m_hdrs,
        json={"event_type": "tab_returned", "duration_seconds": 3, "details": {"away_seconds": 3}},
    )
    assert ret.status_code == 200
    assert ret.json()["tab_switch_count"] == 1
    assert ret.json()["exam_terminated"] is False

    # 2nd Tab Switch -> IMMEDIATELY ENDS & AUTO-SUBMITS EXAM!
    w2 = client.post(
        f"/api/v1/student/attempts/{att_id}/monitoring",
        headers=m_hdrs,
        json={"event_type": "tab_switch", "details": {"phase": "left"}},
    )
    assert w2.status_code == 200
    w2j = w2.json()
    assert w2j["tab_switch_count"] == 2
    assert w2j["is_final_warning"] is False
    assert w2j["exam_terminated"] is True
    assert w2j["auto_submitted"] is True
    assert w2j["flagged_for_review"] is True
    assert "2/2" in (w2j["termination_reason"] or "")
    assert w2j["submission_receipt"]["status"] == "auto_submitted"
    assert w2j["submission_receipt"]["attempt_id"] == att_id

    # Attempt is now locked against any further answer saves
    locked = client.post(
        f"/api/v1/student/attempts/{att_id}/answers",
        headers=m_hdrs,
        json={"question_id": mcq_q["question_id"], "selected_option": "3"},
    )
    assert locked.status_code == 400
    assert stu["id"]


def test_admin_publish_results_diagnostic_fail_reason_and_weak_areas(monkeypatch):
    admin_hdrs = _admin_headers()
    for p in ("gemini", "openrouter", "ollama", "openai", "groq", "anthropic", "openai_compatible"):
        client.put(f"/api/v1/admin/ai-providers/{p}", headers=admin_hdrs, json={"is_enabled": False})
    client.put(
        "/api/v1/admin/ai-providers/groq",
        headers=admin_hdrs,
        json={"is_enabled": True, "role": "primary", "model_name": "llama-3.3-70b-versatile", "api_key": "gsk_ResultsDiagTest123"},
    )
    _setup_two_type_mock(monkeypatch)

    batch = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Diagnostic Results Batch", "course_name": "Python Programming"},
    ).json()
    s_fail = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Needs Focus Candidate",
            "username": "diag_fail_1",
            "email": "diagfail@brightinfotech.example",
            "password": "PassDiag!1",
            "batch_ids": [batch["id"]],
        },
    ).json()["student"]
    s_pass = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Topper Candidate",
            "username": "diag_pass_2",
            "email": "diagpass@brightinfotech.example",
            "password": "PassDiag!2",
            "batch_ids": [batch["id"]],
        },
    ).json()["student"]

    ex = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Diagnostic Scorecard Exam",
            "course_name": "Python Programming",
            "batch_id": batch["id"],
            "syllabus_topics": ["Loops", "Functions", "Dictionaries"],
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 45,
            "total_marks": 20,
            "passing_marks": 12,
            "passing_percentage": 60,
            "mcq_count": 2,
            "output_count": 0,
            "coding_count": 1,
            "easy_count": 1,
            "medium_count": 2,
            "hard_count": 0,
            "difficulty": "mixed",
            "negative_marking_enabled": True,
            "negative_marks_per_wrong": 1.0,
            "randomize_questions": False,
            "randomize_options": False,
            "paper_reserve_ratio": 1.0,
        },
    )
    assert ex.status_code == 201, ex.text
    ex_id = ex.json()["id"]

    assert client.post(f"/api/v1/admin/exams/{ex_id}/generate-papers", headers=admin_hdrs, json={"background": False, "reserve_ratio": 1.0}).json()["papers_ready"] is True
    assert client.post(f"/api/v1/admin/exams/{ex_id}/status?new_status=live", headers=admin_hdrs).status_code == 200
    codes = {c["student_id"]: c["access_code"] for c in client.get(f"/api/v1/admin/exams/{ex_id}/codes", headers=admin_hdrs).json()["codes"]}

    # Student 1 fails: 1 wrong MCQ (negative marking -1), 1 skipped MCQ, coding throws SyntaxError
    hdr1 = _student_headers("diag_fail_1", "PassDiag!1")
    st1 = client.post(f"/api/v1/student/exams/{ex_id}/start", headers=hdr1, json={"access_code": codes[s_fail["id"]], "camera_consent_given": True}).json()
    att1 = st1["attempt_id"]
    m1 = {**hdr1, "X-Exam-Session-Token": st1["session_token"]}
    q_loops = next(q for q in st1["questions"] if q["topic"] == "Loops")
    q_dict = next(q for q in st1["questions"] if q["question_type"] == "coding")
    client.post(f"/api/v1/student/attempts/{att1}/answers", headers=m1, json={"question_id": q_loops["question_id"], "selected_option": "4"})
    client.post(f"/api/v1/student/attempts/{att1}/submit-code", headers=m1, json={"question_id": q_dict["question_id"], "source_code": "def broken(:"})
    assert client.post(f"/api/v1/student/attempts/{att1}/submit", headers=m1).status_code == 200

    # Student 2 passes 20/20
    hdr2 = _student_headers("diag_pass_2", "PassDiag!2")
    st2 = client.post(f"/api/v1/student/exams/{ex_id}/start", headers=hdr2, json={"access_code": codes[s_pass["id"]], "camera_consent_given": True}).json()
    att2 = st2["attempt_id"]
    m2 = {**hdr2, "X-Exam-Session-Token": st2["session_token"]}
    for q in st2["questions"]:
        if q["topic"] == "Loops":
            client.post(f"/api/v1/student/attempts/{att2}/answers", headers=m2, json={"question_id": q["question_id"], "selected_option": "3"})
        elif q["topic"] == "Functions":
            client.post(f"/api/v1/student/attempts/{att2}/answers", headers=m2, json={"question_id": q["question_id"], "selected_option": "yield"})
        elif q["question_type"] == "coding":
            client.post(f"/api/v1/student/attempts/{att2}/submit-code", headers=m2, json={"question_id": q["question_id"], "source_code": "x = int(input())\nprint(x * 10)"})
    assert client.post(f"/api/v1/student/attempts/{att2}/submit", headers=m2).status_code == 200

    # Blocked from student before Admin publishes results
    assert client.get(f"/api/v1/student/results/{att1}", headers=hdr1).status_code == 403

    # Admin inspects rich results and publishes them
    adm_rows = client.get(f"/api/v1/admin/results?exam_id={ex_id}", headers=admin_hdrs).json()
    assert len(adm_rows) == 2
    pub = client.post(f"/api/v1/admin/exams/{ex_id}/release-results?released=true", headers=admin_hdrs)
    assert pub.status_code == 200
    assert pub.json()["results_released"] is True
    assert pub.json()["evaluated_reports"] == 2

    # Student 1 views complete published scorecard
    rep1_resp = client.get(f"/api/v1/student/results/{att1}", headers=hdr1)
    assert rep1_resp.status_code == 200, rep1_resp.text
    r1 = rep1_resp.json()
    assert r1["passed"] is False
    assert r1["obtained_marks"] == 0.0
    assert r1["passing_marks"] == 12.0
    assert r1["marks_shortfall"] == 12.0
    assert any("below the passing cutoff" in reason.lower() for reason in r1["failure_reasons"])
    assert any("unanswered" in reason.lower() for reason in r1["failure_reasons"])
    assert any("negative marking" in reason.lower() for reason in r1["failure_reasons"])
    assert any("syntax error" in reason.lower() for reason in r1["failure_reasons"])
    assert len(r1["weak_areas"]) == 3
    assert all(w["priority"] == "Critical" for w in r1["weak_areas"])
    assert r1["cohort_stats"]["rank"] == 2
    assert r1["cohort_stats"]["total_candidates"] == 2
    assert len(r1["question_review"]) == 3
    assert any(q["correct_answer"] == "3" and q["selected_option"] == "4" for q in r1["question_review"])

    # Official Scorecard PDF downloads cleanly
    pdf_resp = client.get(f"/api/v1/student/results/{att1}/pdf", headers=hdr1)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")
