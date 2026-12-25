"""End-to-end test suite for Python Start -> Tuples & Sets curriculum exam & clean stdin/stdout rules."""

from datetime import date
from io import BytesIO
import json
import os
import sys

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"
os.environ["SANDBOX_MODE"] = "local_isolated"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.ai.question_generator import BatchValidationError, validate_generated_questions
from app.main import app

client = TestClient(app)


def _admin_headers():
    r = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "teacher@brightinfotech.example", "password": "AdminSecret!123"},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_coding_validator_rejects_python_literal_list_tuple_set_inputs():
    # 1. Rejects Python list literal input '[1, 2, 3]' on Set/Tuple coding question
    bad_list_stdin = {
        "questions": [
            {
                "course_name": "Python Programming",
                "topic": "Sets",
                "difficulty": "medium",
                "question_type": "coding",
                "question_text": "Find unique elements in sorted order.",
                "marks": 5,
                "options": [],
                "input_description": "Input list",
                "output_description": "Sorted elements",
                "constraints": "1 <= n <= 100",
                "starter_code": "# Write your code here\n",
                "reference_solution": "import ast\nvals = ast.literal_eval(input())\nprint(' '.join(map(str, sorted(set(vals)))))\n",
                "public_test_cases": [
                    {"input": "[1, 2, 3, 2]", "expected_output": "1 2 3", "weight": 1.0},
                ],
                "hidden_test_cases": [
                    {"input": "[5, 5, 1]", "expected_output": "1 5", "weight": 1.0},
                ],
            }
        ]
    }
    with pytest.raises(BatchValidationError) as exc_info:
        validate_generated_questions(bad_list_stdin, strict=True, allowed_topics=["Tuples", "Sets"])
    assert "literal syntax" in str(exc_info.value).lower()

    # 2. Rejects Python tuple/dict literal stdin '(10, 20)' or "{'a': 1}"
    bad_tuple_stdin = {
        "questions": [
            {
                **bad_list_stdin["questions"][0],
                "topic": "Tuples",
                "reference_solution": "print(10)\n",
                "public_test_cases": [{"input": "(10, 20, 30)", "expected_output": "10", "weight": 1.0}],
                "hidden_test_cases": [{"input": "(5, 15)", "expected_output": "5", "weight": 1.0}],
            }
        ]
    }
    with pytest.raises(BatchValidationError) as exc_info2:
        validate_generated_questions(bad_tuple_stdin, strict=True, allowed_topics=["Tuples", "Sets"])
    assert "literal syntax" in str(exc_info2.value).lower()

    # 3. Rejects unordered raw Python set repr expected_output '{1, 2, 3}'
    bad_set_output = {
        "questions": [
            {
                **bad_list_stdin["questions"][0],
                "reference_solution": "s = set(map(int, input().split()))\nprint(s)\n",
                "public_test_cases": [{"input": "1 2 3 2", "expected_output": "{1, 2, 3}", "weight": 1.0}],
                "hidden_test_cases": [{"input": "4 5", "expected_output": "{4, 5}", "weight": 1.0}],
            }
        ]
    }
    with pytest.raises(BatchValidationError) as exc_info3:
        validate_generated_questions(bad_set_output, strict=True, allowed_topics=["Tuples", "Sets"])
    assert "unordered python set literal" in str(exc_info3.value).lower()


def test_full_student_exam_from_start_topics_through_tuples_and_sets(monkeypatch):
    """Simulate a real student taking a full Python exam from Start Topics -> Tuples & Sets."""
    admin_hdrs = _admin_headers()

    batch = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Python Fundamentals to Sets", "course_name": "Python Programming"},
    ).json()

    stu_pw = "TupleSetPass!123"
    stu_resp = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Aarav Sharma",
            "username": "aarav_py_sets",
            "email": "aarav.sets@brightinfotech.example",
            "password": stu_pw,
            "batch_ids": [batch["id"]],
        },
    ).json()
    stu = stu_resp["student"]

    topics = [
        "Variables and Data Types",
        "Conditional Statements",
        "Loops",
        "Strings",
        "Lists",
        "Tuples",
        "Sets",
    ]
    exam = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Python Milestone: Start to Tuples & Sets",
            "course_name": "Python Programming",
            "batch_id": batch["id"],
            "syllabus_topics": topics,
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 60,
            "total_marks": 14,
            "passing_percentage": 50,
            "mcq_count": 1,
            "output_count": 1,
            "coding_count": 2,
            "easy_count": 1,
            "medium_count": 2,
            "hard_count": 1,
            "difficulty": "mixed",
            "paper_reserve_ratio": 1.0,
        },
    ).json()
    ex_id = exam["id"]

    # Configure OpenRouter primary cleanly
    for p in ("gemini", "openrouter", "ollama", "openai", "grok", "anthropic", "openai_compatible"):
        client.put(f"/api/v1/admin/ai-providers/{p}", headers=admin_hdrs, json={"is_enabled": False})
    client.put(
        "/api/v1/admin/ai-providers/openrouter",
        headers=admin_hdrs,
        json={
            "is_enabled": True,
            "role": "primary",
            "model_name": "openai/gpt-4o-mini",
            "api_key": "sk-or-v1-TupleSetTest123",
        },
    )

    bank_payload = {
        "questions": [
            {
                "course_name": "Python Programming",
                "topic": "Variables and Data Types",
                "difficulty": "easy",
                "question_type": "mcq",
                "question_text": "Which statement creates a single-element tuple in Python?",
                "marks": 2,
                "options": ["t = (5,)", "t = (5)", "t = [5]", "t = {5}"],
                "correct_answer": "t = (5,)",
                "explanation": "A trailing comma is required for a 1-element tuple.",
            },
            {
                "course_name": "Python Programming",
                "topic": "Loops",
                "difficulty": "medium",
                "question_type": "output_based",
                "question_text": "What will be the output of the following Python code?",
                "code_snippet": "nums = [2, 4, 2, 6]\nseen = set()\ntotal = 0\nfor x in nums:\n    if x not in seen:\n        seen.add(x)\n        total += x\nprint(total)\n",
                "marks": 2,
                "options": ["12", "14", "10", "6"],
                "correct_answer": "12",
                "explanation": "Duplicate 2 is skipped by set check, summing 2+4+6=12.",
            },
            {
                "course_name": "Python Programming",
                "topic": "Tuples",
                "difficulty": "medium",
                "question_type": "coding",
                "question_text": (
                    "Read a sequence of integers into a tuple and an integer K on the next line. "
                    "Print the count of elements in the tuple strictly greater than K."
                ),
                "marks": 5,
                "options": [],
                "input_description": "Line 1: space-separated integers for the tuple.\nLine 2: single integer K.",
                "output_description": "Single integer representing count of elements > K.",
                "constraints": "1 <= N <= 1000",
                "starter_code": "# Write your code here\n",
                "reference_solution": (
                    "vals = tuple(map(int, input().split()))\n"
                    "k = int(input().strip())\n"
                    "count = 0\n"
                    "for v in vals:\n"
                    "    if v > k:\n"
                    "        count += 1\n"
                    "print(count)\n"
                ),
                "public_test_cases": [
                    {"input": "10 25 5 30 15\n15", "expected_output": "2", "weight": 1.0},
                    {"input": "-5 -1 0 3\n-2", "expected_output": "3", "weight": 1.0},
                ],
                "hidden_test_cases": [
                    {"input": "1 2 3\n10", "expected_output": "0", "weight": 1.0},
                    {"input": "8 8 9 10\n7", "expected_output": "4", "weight": 1.0},
                ],
            },
            {
                "course_name": "Python Programming",
                "topic": "Sets",
                "difficulty": "hard",
                "question_type": "coding",
                "question_text": (
                    "Read two lines of space-separated integers representing Set A and Set B. "
                    "Print their common elements in ascending sorted order, space-separated. "
                    "If there are no common elements, print NONE."
                ),
                "marks": 5,
                "options": [],
                "input_description": "Line 1: space-separated integers for Set A.\nLine 2: space-separated integers for Set B.",
                "output_description": "Sorted common integers space-separated, or NONE.",
                "constraints": "1 <= |A|, |B| <= 1000",
                "starter_code": "# Write your code here\n",
                "reference_solution": (
                    "a = set(map(int, input().split()))\n"
                    "b = set(map(int, input().split()))\n"
                    "common = sorted(a & b)\n"
                    "print(' '.join(map(str, common)) if common else 'NONE')\n"
                ),
                "public_test_cases": [
                    {"input": "1 2 3 4\n3 4 5 6", "expected_output": "3 4", "weight": 1.0},
                    {"input": "10 20 30\n40 50", "expected_output": "NONE", "weight": 1.0},
                ],
                "hidden_test_cases": [
                    {"input": "-3 -1 2 5\n5 -1 9", "expected_output": "-1 5", "weight": 1.0},
                    {"input": "7 7 8\n8 7", "expected_output": "7 8", "weight": 1.0},
                ],
            },
        ]
    }

    def _mock_llm(_sys, usr, _prov=None, **_kw):
        assert "Focus coding problems on dictionaries" not in usr
        return json.dumps(bank_payload)

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _mock_llm)
    gen_res = client.post(
        f"/api/v1/admin/exams/{ex_id}/generate-papers",
        headers=admin_hdrs,
        json={"background": False, "reserve_ratio": 1.0},
    )
    assert gen_res.status_code == 200, gen_res.text
    assert gen_res.json()["papers_ready"] is True, gen_res.json().get("error_message") or gen_res.json()

    # Publish & obtain student access code from Excel sheet
    pub_res = client.post(
        f"/api/v1/admin/exams/{ex_id}/status?new_status=live",
        headers=admin_hdrs,
    )
    assert pub_res.status_code == 200, pub_res.text

    xlsx_resp = client.get(f"/api/v1/admin/exams/{ex_id}/codes/excel", headers=admin_hdrs)
    assert xlsx_resp.status_code == 200
    wb = load_workbook(BytesIO(xlsx_resp.content))
    ws = wb.active
    access_code = None
    for row in ws.iter_rows(min_row=5, values_only=True):
        if row and row[2] == stu["student_code"]:
            access_code = str(row[7]).strip()
            break
    assert access_code

    # Student logs in, checks dashboard, verifies code, and starts exam
    s_login = client.post(
        "/api/v1/auth/student/login",
        json={"identifier": "aarav_py_sets", "password": stu_pw},
    )
    assert s_login.status_code == 200, s_login.text
    stu_hdrs = {"Authorization": f"Bearer {s_login.json()['access_token']}"}

    dash = client.get("/api/v1/student/dashboard", headers=stu_hdrs).json()
    assert any(item["id"] == ex_id for item in dash["available_exams"])

    start = client.post(
        f"/api/v1/student/exams/{ex_id}/start",
        headers=stu_hdrs,
        json={"access_code": access_code, "camera_consent_given": True},
    )
    assert start.status_code == 200, start.text
    sdata = start.json()
    attempt_id = sdata["attempt_id"]
    exam_hdrs = {**stu_hdrs, "X-Exam-Session-Token": sdata["session_token"]}

    qs = sdata["questions"]
    assert len(qs) == 4

    for q in qs:
        if q["question_type"] == "mcq":
            r = client.post(
                f"/api/v1/student/attempts/{attempt_id}/answers",
                headers=exam_hdrs,
                json={"question_id": q["question_id"], "selected_option": "t = (5,)"},
            )
            assert r.status_code == 200
        elif q["question_type"] == "output_based":
            r = client.post(
                f"/api/v1/student/attempts/{attempt_id}/answers",
                headers=exam_hdrs,
                json={"question_id": q["question_id"], "selected_option": "12"},
            )
            assert r.status_code == 200
        elif q["question_type"] == "coding":
            assert q["starter_code"] == "# Write your code here\n"
            assert "\n" in q["public_test_cases"][0]["input"]
            assert "[" not in q["public_test_cases"][0]["input"]

            if q["topic"] == "Tuples":
                code = (
                    "vals = tuple(map(int, input().split()))\n"
                    "k = int(input().strip())\n"
                    "print(sum(1 for v in vals if v > k))\n"
                )
            else:
                code = (
                    "a = set(map(int, input().split()))\n"
                    "b = set(map(int, input().split()))\n"
                    "common = sorted(a & b)\n"
                    "print(' '.join(map(str, common)) if common else 'NONE')\n"
                )

            run_r = client.post(
                f"/api/v1/student/attempts/{attempt_id}/run-code",
                headers=exam_hdrs,
                json={
                    "question_id": q["question_id"],
                    "source_code": code,
                    "stdin_input": q["public_test_cases"][0]["input"],
                },
            )
            assert run_r.status_code == 200, run_r.text
            assert run_r.json()["sample_test_evaluation"]["public_passed_tests"] == 2

            sub_r = client.post(
                f"/api/v1/student/attempts/{attempt_id}/submit-code",
                headers=exam_hdrs,
                json={"question_id": q["question_id"], "source_code": code},
            )
            assert sub_r.status_code == 200, sub_r.text
            assert sub_r.json()["passed_tests"] == 4
            assert sub_r.json()["total_tests"] == 4

    # Finalize exam, release results, and inspect score
    submit_r = client.post(f"/api/v1/student/attempts/{attempt_id}/submit", headers=exam_hdrs)
    assert submit_r.status_code == 200, submit_r.text
    assert submit_r.json()["status"] == "submitted"

    rel_r = client.post(
        f"/api/v1/admin/exams/{ex_id}/release-results?released=true",
        headers=admin_hdrs,
    )
    assert rel_r.status_code == 200, rel_r.text

    res_detail = client.get(f"/api/v1/student/results/{attempt_id}", headers=stu_hdrs)
    assert res_detail.status_code == 200, res_detail.text
    rj = res_detail.json()
    assert rj["passed"] is True
    assert rj["percentage"] == 100.0
    assert rj["obtained_marks"] == rj["total_marks"]
