"""Regression & Compliance Tests A-J for Examination Curriculum Validation and Question Leakage Prevention."""

from datetime import date
import json
import os
import sys
from unittest.mock import patch

from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"
os.environ["SANDBOX_MODE"] = "local_isolated"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.ai.curriculum import validate_question_curriculum_and_difficulty
from app.ai.question_generator import validate_generated_questions
from app.core.database import SessionLocal
from app.main import app
from app.models.models import Exam, ExamAttempt, QuestionBank

client = TestClient(app)


def _admin_headers():
    r = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "teacher@brightinfotech.example", "password": "AdminSecret!123"},
    )
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _student_headers(username: str, password: str):
    r = client.post(
        "/api/v1/auth/student/login",
        json={"identifier": username, "password": password},
    )
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_curriculum_compliance_rules_a_b_c_d():
    """Tests A-D: AST allowlist, Hello N times pass, sys.stdin.readline fail, and for-loop shortcut fail."""
    # Test A: Only Variables, Operators, If-Else, For Loop, and Range -> reverse string rejected
    topics_a = ["Variables", "Operators", "If-Else", "For Loop", "Range"]
    ok_a, err_a, summary_a = validate_question_curriculum_and_difficulty(
        language="python",
        selected_topics=topics_a,
        difficulty="medium",
        question_type="coding",
        question_text="Read a string from input and print the string reversed.",
        topic="for loop",
        reference_solution="s = input()\nrev = ''\nfor i in range(len(s) - 1, -1, -1):\n    rev += s[i]\nprint(rev)\n",
        starter_code="# Write your code here\n",
        input_format="Line 1: a non-empty string",
        output_format="Line 1: the reversed string",
        test_cases=[{"input": "abc\n", "expected_output": "cba", "weight": 1.0}],
    )
    assert ok_a is False
    assert summary_a["curriculum_compatible"] is False
    assert "String" in (err_a or "")

    # Test B: Only Print Statements and For Loop -> simple Hello N times using input() and range() passes
    topics_b = ["Print Statements", "For Loop", "Input and Output", "Type Casting"]
    ok_b, err_b, summary_b = validate_question_curriculum_and_difficulty(
        language="python",
        selected_topics=topics_b,
        difficulty="easy",
        question_type="coding",
        question_text='Write a program that reads an integer N and prints "Hello" N times, each on a new line using a for loop.',
        topic="for loop",
        reference_solution='n = int(input())\nfor _ in range(n):\n    print("Hello")\n',
        starter_code="# Write your code here\n",
        input_format="Line 1: positive integer N",
        output_format='N lines each containing "Hello"',
        test_cases=[{"input": "3\n", "expected_output": "Hello\nHello\nHello", "weight": 1.0}],
    )
    assert ok_b is True, err_b
    assert summary_b["curriculum_compatible"] is True

    # Test C: sys.stdin.readline() fails when sys is not in allowlist
    ok_c, err_c, _ = validate_question_curriculum_and_difficulty(
        language="python",
        selected_topics=topics_b,
        difficulty="easy",
        question_type="coding",
        question_text='Print "Hello" N times.',
        topic="for loop",
        reference_solution='import sys\nn = int(sys.stdin.readline())\nfor _ in range(n):\n    print("Hello")\n',
        starter_code="# Write your code here\n",
        test_cases=[{"input": "2\n", "expected_output": "Hello\nHello", "weight": 1.0}],
    )
    assert ok_c is False
    assert "input()" in (err_c or "") or "sys" in (err_c or "").lower()

    # Test D: For-loop question solved only via math formula (M * (M + 1) // 2) fails intended-concept check
    ok_d, err_d, _ = validate_question_curriculum_and_difficulty(
        language="python",
        selected_topics=["Variables", "Operators", "For Loop", "Range", "Input and Output", "Type Casting"],
        difficulty="easy",
        question_type="coding",
        question_text="Write a program that reads an integer M and prints the sum from 1 to M using a for loop.",
        topic="for loop",
        reference_solution="m = int(input())\nsum_val = m * (m + 1) // 2\nprint(sum_val)\n",
        starter_code="# Write your code here\n",
        test_cases=[{"input": "5\n", "expected_output": "15", "weight": 1.0}],
    )
    assert ok_d is False
    assert "for loop" in (err_d or "").lower()


def test_curriculum_pipeline_e_to_j_leakage_prevention_and_compliance(monkeypatch):
    """Tests E-J: Syllabus updates invalidate old papers, string leaks excluded, legacy rows rejected, regenerate uses latest syllabus, rejected questions blocked from student APIs, compliant exam publishes."""
    admin_hdrs = _admin_headers()
    client.put(
        "/api/v1/admin/ai-providers/groq",
        headers=admin_hdrs,
        json={"is_enabled": True, "role": "primary", "model_name": "llama-3.3-70b-versatile", "api_key": "gsk_ComplianceTestKey99"},
    )

    batch = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "Compliance Guard Batch", "course_name": "Python Programming"},
    ).json()
    stu_resp = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Compliance Student",
            "username": "comp_stu_1",
            "email": "comp_stu_1@student.example",
            "password": "CompPass!123",
            "batch_ids": [batch["id"]],
        },
    )
    assert stu_resp.status_code == 201
    stu_hdrs = _student_headers("comp_stu_1", "CompPass!123")

    beginner_topics = [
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

    ex = client.post(
        "/api/v1/admin/exams",
        headers=admin_hdrs,
        json={
            "title": "Python Compliance Pipeline Exam",
            "course_name": "Python Programming",
            "batch_id": batch["id"],
            "syllabus_topics": beginner_topics,
            "exam_date": str(date.today()),
            "start_time": "00:01:00",
            "end_time": "23:59:00",
            "duration_minutes": 45,
            "total_marks": 10,
            "mcq_count": 0,
            "output_count": 0,
            "coding_count": 2,
            "easy_count": 2,
            "medium_count": 0,
            "hard_count": 0,
            "difficulty": "easy",
        },
    )
    assert ex.status_code == 201, ex.text
    exam_id = ex.json()["id"]

    # Test F: AI tries returning string-length, reverse-string, sys.stdin.readline, AND 2 valid beginner questions.
    # Validated pipeline must reject all 3 bad questions and ONLY include valid beginner questions.
    mixed_ai_payload = {
        "questions": [
            {
                "course_name": "Python Programming",
                "topic": "Print Statements",
                "difficulty": "easy",
                "question_type": "coding",
                "question_text": "Read a string from input and print its length.",
                "marks": 5.0,
                "input_description": "Line 1: a non-empty string",
                "output_description": "Line 1: length of string",
                "starter_code": "# Write your code here\n",
                "reference_solution": "import sys\ns = sys.stdin.readline().rstrip('\\n')\nprint(len(s))\n",
                "public_test_cases": [{"input": "hello\n", "expected_output": "5", "weight": 1.0}],
                "hidden_test_cases": [{"input": "abc\n", "expected_output": "3", "weight": 1.0}],
            },
            {
                "course_name": "Python Programming",
                "topic": "for loop",
                "difficulty": "easy",
                "question_type": "coding",
                "question_text": "Read a string from input and print the reversed string.",
                "marks": 5.0,
                "input_description": "Line 1: a string",
                "output_description": "Line 1: reversed string",
                "starter_code": "# Write your code here\n",
                "reference_solution": "s = input()\nrev = ''\nfor i in range(len(s) - 1, -1, -1):\n    rev += s[i]\nprint(rev)\n",
                "public_test_cases": [{"input": "abc\n", "expected_output": "cba", "weight": 1.0}],
                "hidden_test_cases": [{"input": "xy\n", "expected_output": "yx", "weight": 1.0}],
            },
            {
                "course_name": "Python Programming",
                "topic": "for loop",
                "difficulty": "easy",
                "question_type": "coding",
                "question_text": 'Read an integer N and print "Hello" N times using a for loop.',
                "marks": 5.0,
                "input_description": "Line 1: integer N",
                "output_description": 'N lines containing "Hello"',
                "starter_code": "# Write your code here\n",
                "reference_solution": 'n = int(input())\nfor _ in range(n):\n    print("Hello")\n',
                "public_test_cases": [{"input": "2\n", "expected_output": "Hello\nHello", "weight": 1.0}],
                "hidden_test_cases": [{"input": "1\n", "expected_output": "Hello", "weight": 1.0}],
            },
            {
                "course_name": "Python Programming",
                "topic": "if-else",
                "difficulty": "easy",
                "question_type": "coding",
                "question_text": 'Read an integer score and print "Pass" if score >= 50 else "Fail".',
                "marks": 5.0,
                "input_description": "Line 1: integer score",
                "output_description": '"Pass" or "Fail"',
                "starter_code": "# Write your code here\n",
                "reference_solution": 'score = int(input())\nif score >= 50:\n    print("Pass")\nelse:\n    print("Fail")\n',
                "public_test_cases": [{"input": "60\n", "expected_output": "Pass", "weight": 1.0}],
                "hidden_test_cases": [{"input": "40\n", "expected_output": "Fail", "weight": 1.0}],
            },
        ]
    }
    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", lambda *_a, **_kw: json.dumps(mixed_ai_payload))
    gen = client.post(f"/api/v1/admin/exams/{exam_id}/generate-papers", headers=admin_hdrs, json={"background": False})
    assert gen.status_code == 200, gen.text
    assert gen.json()["papers_ready"] is True

    bank = client.get(f"/api/v1/admin/exams/{exam_id}/question-bank", headers=admin_hdrs).json()
    assert len(bank) == 2
    assert all("string" not in q["question_text"].lower() for q in bank)
    assert all("sys.stdin" not in (q.get("reference_solution") or "") for q in bank)

    # Test G: Inject a legacy incompatible QuestionBank row (using sys.stdin + len(s)) on this exam and attempt rebuild.
    # It MUST be rejected and excluded from paper assembly!
    db = SessionLocal()
    try:
        legacy_q = QuestionBank(
            exam_id=exam_id,
            question_bank_version=bank[0]["question_bank_version"],
            course_name="Python Programming",
            topic="Print Statements",
            difficulty="easy",
            question_type="coding",
            question_text="Legacy Question: Read a string and print its length.",
            marks=5.0,
            options=[],
            starter_code="# Write your code here\n",
            reference_solution="import sys\ns = sys.stdin.readline().rstrip('\\n')\nprint(len(s))\n",
            public_test_cases=[{"input": "abc\n", "expected_output": "3", "weight": 1.0}],
            hidden_test_cases=[],
            is_ai_generated=True,
            is_approved=True,
            validation_status="valid",
            syllabus_topic_verified=True,
        )
        db.add(legacy_q)
        db.commit()
        legacy_qid = legacy_q.id
    finally:
        db.close()

    comp_with_legacy = client.get(f"/api/v1/admin/exams/{exam_id}/compliance-report", headers=admin_hdrs).json()
    assert comp_with_legacy["rejected"] == 1
    assert comp_with_legacy["publish_blocked"] is True
    assert comp_with_legacy["rejected_questions"][0]["id"] == legacy_qid

    # Publishing MUST be blocked while rejected question exists!
    pub_blocked = client.post(f"/api/v1/admin/exams/{exam_id}/status?new_status=live", headers=admin_hdrs)
    assert pub_blocked.status_code == 400

    # Test E & Test H: Update syllabus to add Strings -> old papers MUST become outdated,
    # and Regenerate on legacy_qid uses the LATEST saved syllabus (so Strings is now accepted ONLY after regenerating!)
    upd = client.put(
        f"/api/v1/admin/exams/{exam_id}",
        headers=admin_hdrs,
        json={"syllabus_topics": [*beginner_topics, "Strings"]},
    )
    assert upd.status_code == 200
    assert upd.json()["papers_ready"] is False
    assert upd.json()["papers_outdated"] is True

    # Cannot publish outdated exam papers!
    assert client.post(f"/api/v1/admin/exams/{exam_id}/status?new_status=live", headers=admin_hdrs).status_code == 400

    # Cleanly remove the injected sys.stdin row via Regenerate using latest syllabus (Strings enabled, input() required!)
    seen_topics_in_prompt = []

    def _mock_regen(sys_p, usr_p, *_a, **_kw):
        seen_topics_in_prompt.append(usr_p)
        return json.dumps({
            "questions": [
                {
                    "course_name": "Python Programming",
                    "topic": "Strings",
                    "difficulty": "easy",
                    "question_type": "coding",
                    "question_text": "Read a string from input and print its character count.",
                    "marks": 5.0,
                    "input_description": "Line 1: a string",
                    "output_description": "Line 1: integer length",
                    "starter_code": "# Write your code here\n",
                    "reference_solution": "s = input()\nprint(len(s))\n",
                    "public_test_cases": [{"input": "code\n", "expected_output": "4", "weight": 1.0}],
                    "hidden_test_cases": [{"input": "hi\n", "expected_output": "2", "weight": 1.0}],
                }
            ]
        })

    monkeypatch.setattr("app.ai.question_generator._call_llm_provider", _mock_regen)
    regen_res = client.post(f"/api/v1/admin/exams/{exam_id}/questions/{legacy_qid}/regenerate", headers=admin_hdrs)
    assert regen_res.status_code == 200, regen_res.text
    assert seen_topics_in_prompt and "Strings" in seen_topics_in_prompt[0]

    # Re-generate papers cleanly under updated syllabus so papers_outdated clears -> Test J publish succeeds!
    gen2 = client.post(
        f"/api/v1/admin/exams/{exam_id}/generate-papers",
        headers=admin_hdrs,
        json={"background": False, "mode": "assemble"},
    )
    assert gen2.status_code == 200, gen2.text
    assert gen2.json()["papers_ready"] is True

    comp_clean = client.get(f"/api/v1/admin/exams/{exam_id}/compliance-report", headers=admin_hdrs).json()
    assert comp_clean["rejected"] == 0
    assert comp_clean["needs_review"] == 0
    assert comp_clean["papers_outdated"] is False
    assert comp_clean["publish_blocked"] is False

    pub_ok = client.post(f"/api/v1/admin/exams/{exam_id}/status?new_status=live", headers=admin_hdrs)
    assert pub_ok.status_code == 200, pub_ok.text
    code = client.get(f"/api/v1/admin/exams/{exam_id}/codes", headers=admin_hdrs).json()["codes"][0]["access_code"]

    start = client.post(
        f"/api/v1/student/exams/{exam_id}/start",
        headers=stu_hdrs,
        json={"access_code": code, "camera_consent_given": True},
    )
    assert start.status_code == 200, start.text
    att_id = start.json()["attempt_id"]
    served_qids = [q["question_id"] for q in start.json()["questions"]]
    assert len(served_qids) == 2

    # Test I: Mark one served question as 'rejected' in DB -> student API MUST refuse to serve or run it!
    target_qid = served_qids[0]
    db = SessionLocal()
    try:
        qrow = db.query(QuestionBank).filter(QuestionBank.id == target_qid).first()
        qrow.validation_status = "rejected"
        db.commit()
    finally:
        db.close()

    paper_refresh = client.get(f"/api/v1/student/attempts/{att_id}/paper", headers=stu_hdrs)
    assert paper_refresh.status_code == 200
    assert target_qid not in [q["question_id"] for q in paper_refresh.json()["questions"]]

    run_rejected = client.post(
        f"/api/v1/student/attempts/{att_id}/run-code",
        headers=stu_hdrs,
        json={"question_id": target_qid, "source_code": "print(1)", "stdin_input": ""},
    )
    assert run_rejected.status_code == 403
