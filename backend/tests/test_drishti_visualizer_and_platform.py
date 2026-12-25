"""Comprehensive backend tests for DRISHTI Code Visualization Engine, Analytics, Directory, and RBAC."""

import os
import sys

from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"
os.environ["SANDBOX_MODE"] = "local_isolated"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.api.visualizer import seed_default_visualization_templates
from app.code_execution.visualizer_tracer import analyze_python_concepts, trace_python_execution
from app.core.database import SessionLocal
from app.main import app

client = TestClient(app)


def _admin_headers():
    resp = client.post(
        "/api/v1/auth/admin/login",
        json={"email": "teacher@brightinfotech.example", "password": "AdminSecret!123"},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_tracer_variables_loops_conditionals_functions_and_data_structures():
    code = (
        "def square(n):\n"
        "    return n * n\n\n"
        "nums = [1, 2, 3]\n"
        "pair = (10, 20)\n"
        "unique = {1, 2}\n"
        "scores = {'a': 1}\n"
        "total = 0\n"
        "for item in nums:\n"
        "    if item > 1:\n"
        "        total += square(item)\n"
        "print(total)\n"
    )
    meta = analyze_python_concepts(code)
    assert "functions" in meta["concepts"]
    assert "for_loop" in meta["concepts"]
    assert "conditionals" in meta["concepts"]
    assert "list" in meta["concepts"]

    res = trace_python_execution(code)
    assert res.status == "completed"
    assert res.stdout.strip() == "13"
    assert len(res.steps) >= 5
    steps = res.steps
    assert any(step.get("call_stack") and len(step["call_stack"]) >= 2 for step in steps)
    final_vars = steps[-1]["variables"]
    assert str(final_vars["total"]["value"]) == "13"
    assert "nums" in final_vars
    assert final_vars["nums"]["type"] == "list"
    assert final_vars["scores"]["type"] == "dict"


def test_tracer_handles_syntax_runtime_infinite_loop_and_sandbox_blocks():
    # Syntax error
    syn = trace_python_execution("x = (1 + 2")
    assert syn.status == "syntax_error"
    assert syn.error_type == "SyntaxError"

    # Runtime error
    rt = trace_python_execution("x = 10\ny = 0\nz = x / y")
    assert rt.status == "error"
    assert rt.error_type == "ZeroDivisionError"
    assert len(rt.steps) >= 1

    # Infinite loop protection
    inf = trace_python_execution("i = 0\nwhile True:\n    i += 1", max_steps=40)
    assert inf.status in ("timeout", "completed")
    assert len(inf.steps) <= 41

    # Blocked import / eval
    blocked_import = trace_python_execution("import os\nprint(os.name)")
    assert blocked_import.status == "blocked"

    blocked_eval = trace_python_execution("eval('1 + 1')")
    assert blocked_eval.status == "blocked"


def test_drishti_visualizer_end_to_end_analytics_directory_and_rbac():
    db = SessionLocal()
    try:
        seed_default_visualization_templates(db)
    finally:
        db.close()

    admin_hdrs = _admin_headers()

    # Create two batches and a student
    b1 = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "DRISHTI Alpha", "course_name": "Python Core"},
    )
    assert b1.status_code in (200, 201), b1.text
    batch1_id = b1.json()["id"]

    b2 = client.post(
        "/api/v1/admin/batches",
        headers=admin_hdrs,
        json={"name": "DRISHTI Beta", "course_name": "Python Advanced"},
    )
    assert b2.status_code in (200, 201), b2.text
    batch2_id = b2.json()["id"]

    stu = client.post(
        "/api/v1/admin/students",
        headers=admin_hdrs,
        json={
            "full_name": "Drishti Learner",
            "username": "drishti_stu1",
            "email": "drishti.stu1@example.com",
            "password": "PassWord123!",
            "batch_ids": [batch1_id],
        },
    )
    assert stu.status_code in (200, 201), stu.text
    student_id = stu.json()["student"]["id"]

    # Unauthenticated access blocked
    assert client.get("/api/v1/student/visualizer/templates").status_code in (401, 403)
    assert client.post("/api/v1/student/visualizer/execute", json={"code": "x = 1"}).status_code in (401, 403)

    # Login as student
    slogin = client.post(
        "/api/v1/auth/student/login",
        json={"identifier": "drishti_stu1", "password": "PassWord123!"},
    )
    assert slogin.status_code == 200, slogin.text
    stu_hdrs = {"Authorization": f"Bearer {slogin.json()['access_token']}"}

    # Templates
    tpl_res = client.get("/api/v1/student/visualizer/templates", headers=stu_hdrs)
    assert tpl_res.status_code == 200
    templates = tpl_res.json()
    assert len(templates) >= 8
    first_tpl = templates[0]

    # Execute trace in Code Visualizer
    exec_res = client.post(
        "/api/v1/student/visualizer/execute",
        headers=stu_hdrs,
        json={
            "code": "a = 5\nb = 7\nprint(a + b)",
            "stdin_input": "",
            "title": "Addition Flow",
            "template_id": first_tpl["id"],
        },
    )
    assert exec_res.status_code == 200, exec_res.text
    exec_data = exec_res.json()
    assert exec_data["status"] == "completed"
    assert exec_data["stdout"].strip() == "12"
    assert exec_data["total_steps"] >= 3
    assert exec_data["session_id"]

    # Student history & profile
    hist_res = client.get("/api/v1/student/visualizer/history", headers=stu_hdrs)
    assert hist_res.status_code == 200
    assert len(hist_res.json()) >= 1
    assert hist_res.json()[0]["title"] == "Addition Flow"

    prof_res = client.get("/api/v1/student/profile", headers=stu_hdrs)
    assert prof_res.status_code == 200
    prof = prof_res.json()
    assert prof["student"]["username"] == "drishti_stu1"
    assert prof["visualization_stats"]["total_sessions"] >= 1

    # RBAC: student cannot access admin analytics or directory
    assert client.get("/api/v1/admin/visualizer/analytics", headers=stu_hdrs).status_code in (401, 403)
    assert client.get("/api/v1/admin/students/directory", headers=stu_hdrs).status_code in (401, 403)
    assert (
        client.post(f"/api/v1/admin/batches/{batch2_id}/students", headers=stu_hdrs, json={"student_ids": [student_id]})
        .status_code
        in (401, 403)
    )

    # Admin analytics & overview
    ana_res = client.get("/api/v1/admin/visualizer/analytics", headers=admin_hdrs)
    assert ana_res.status_code == 200, ana_res.text
    ana = ana_res.json()
    assert ana["summary"]["total_sessions"] >= 1
    assert ana["summary"]["active_students_using_visualizer"] >= 1
    stu_row = next(s for s in ana["student_activity"] if s["student_id"] == student_id)
    assert isinstance(stu_row["batches"], list)
    assert stu_row["total_sessions"] >= 1
    assert "total_steps_traced" in stu_row
    assert "error_sessions" in stu_row
    assert any(b["batch_id"] == batch1_id and "total_sessions" in b for b in ana["batch_activity"])

    ov_res = client.get("/api/v1/admin/overview", headers=admin_hdrs)
    assert ov_res.status_code == 200
    assert ov_res.json()["metrics"]["total_visualization_sessions"] >= 1

    # Admin student directory + history + move batch
    dir_res = client.get("/api/v1/admin/students/directory", headers=admin_hdrs)
    assert dir_res.status_code == 200
    dir_data = dir_res.json()
    assert any(b["id"] == batch1_id and b["total_students"] >= 1 for b in dir_data["batches"])
    assert any(s["id"] == student_id and s["visualization_sessions"] >= 1 for s in dir_data["students"])

    shist = client.get(f"/api/v1/admin/students/{student_id}/history", headers=admin_hdrs)
    assert shist.status_code == 200
    assert shist.json()["visualization_count"] >= 1

    move_res = client.post(
        f"/api/v1/admin/batches/{batch2_id}/students",
        headers=admin_hdrs,
        json={"student_ids": [student_id], "move": True},
    )
    assert move_res.status_code == 200
    assert move_res.json()["updated_students"] == 1


def test_beginner_classroom_teaching_engine_all_15_scenarios():
    """Verify Requirement 18: 15 beginner programs + error guides match real execution traces."""
    # 1. Print statement
    p1 = trace_python_execution("print(10 + 20)")
    assert p1.status == "completed"
    assert p1.stdout.strip() == "30"
    assert any(st["visual_model"]["kind"] == "io_output" for st in p1.teaching_steps)

    # 2 & 3. Variables & Data types
    p2 = trace_python_execution("age = 20\nname = 'Rahul'\nmarks = 85.5\nflag = True")
    assert p2.status == "completed"
    last_changes = {c["name"]: c for c in p2.teaching_steps[-1]["variable_changes"]}
    assert last_changes["age"]["friendly_type"].startswith("Integer")
    assert last_changes["name"]["friendly_type"].startswith("Text")
    assert last_changes["marks"]["friendly_type"].startswith("Decimal")
    assert last_changes["flag"]["friendly_type"].startswith("True / False")

    # 4. Arithmetic operators (+, -, *, /, //, %, **)
    p4 = trace_python_execution("a = 10\nb = 3\nc = a // b\nd = a % b\ne = b ** 2")
    assert p4.status == "completed"
    math_steps = [st for st in p4.teaching_steps if st["visual_model"].get("kind") == "arithmetic"]
    assert len(math_steps) == 3
    assert math_steps[0]["visual_model"]["operator_name"] == "Floor Division"
    assert math_steps[1]["visual_model"]["operator_name"] == "Modulus (Remainder)"
    assert math_steps[2]["visual_model"]["operator_name"] == "Exponentiation"
    assert any(st.get("checkpoint") for st in p4.teaching_steps)

    # 5. User input
    p5 = trace_python_execution("city = input('City: ')\nprint(city)", stdin_input="Pune\n")
    assert p5.status == "completed"
    assert p5.stdout.strip() == "City: Pune"
    assert any(st["visual_model"]["kind"] == "io_input" and "Pune" in st["visual_model"]["received_value"] for st in p5.teaching_steps)

    # 6 & 7. if & if-else
    p6 = trace_python_execution("age = 18\nif age >= 18:\n    print('Eligible')\nelse:\n    print('Not Eligible')")
    assert p6.stdout.strip() == "Eligible"
    cond_steps = [st for st in p6.teaching_steps if st["visual_model"].get("kind") == "conditional"]
    assert len(cond_steps) == 1
    assert cond_steps[0]["visual_model"]["result"] is True
    assert cond_steps[0]["checkpoint"] is not None

    # 8. if-elif-else
    p8 = trace_python_execution("s = 60\nif s >= 90:\n    g = 'A'\nelif s >= 50:\n    g = 'B'\nelse:\n    g = 'C'")
    assert p8.teaching_steps[-1]["variables"]["g"]["value"] == "B"
    assert any(st["visual_model"].get("keyword") == "elif" and st["visual_model"].get("result") is True for st in p8.teaching_steps)

    # 9. for loop with range(1, 4) & completion step
    p9 = trace_python_execution("for i in range(1, 4):\n    print(i)")
    assert p9.stdout.strip().splitlines() == ["1", "2", "3"]
    for_steps = [st for st in p9.teaching_steps if st["visual_model"].get("kind") == "for_loop"]
    assert any(st["visual_model"]["sequence_values"] == ["1", "2", "3"] for st in for_steps)
    assert for_steps[-1]["visual_model"]["completed"] is True

    # 10. while loop cycle & termination
    p10 = trace_python_execution("i = 1\nwhile i <= 3:\n    print(i)\n    i += 1")
    assert p10.stdout.strip().splitlines() == ["1", "2", "3"]
    while_steps = [st for st in p10.teaching_steps if st["visual_model"].get("kind") == "while_loop"]
    assert while_steps[0]["visual_model"]["condition_result"] is True
    assert while_steps[-1]["visual_model"]["completed"] is True

    # 11. Nested loops
    p11 = trace_python_execution("for i in range(1, 3):\n    for j in range(1, 3):\n        print(i, j)")
    assert len(p11.stdout.strip().splitlines()) == 4
    assert any(st["visual_model"].get("is_nested") is True for st in p11.teaching_steps)

    # 12. Functions
    p12 = trace_python_execution("def double(n):\n    return n * 2\nans = double(6)\nprint(ans)")
    assert p12.stdout.strip() == "12"
    kinds = [st["visual_model"]["kind"] for st in p12.teaching_steps]
    assert "function_def" in kinds
    assert "function_call" in kinds
    assert "function_return" in kinds

    # 13 & 14. Lists & Dictionaries
    p13 = trace_python_execution("nums = [1, 2]\nnums.append(3)\nd = {'a': 1}\nd['b'] = 2")
    assert p13.status == "completed"
    ds_ops = [st for st in p13.teaching_steps if st["visual_model"].get("kind") == "data_structure_op"]
    assert len(ds_ops) == 2

    # 15. Common Errors (Error Teaching Mode)
    for bad_code, expected_type in [
        ("for i in range(3)\n    print(i)", "SyntaxError"),
        ("if True:\nprint(1)", "IndentationError"),
        ("print(missing_var)", "NameError"),
        ("x = 'age: ' + 20", "TypeError"),
        ("n = int('abc')", "ValueError"),
        ("arr = [10, 20]\nprint(arr[5])", "IndexError"),
        ("z = 10 / 0", "ZeroDivisionError"),
    ]:
        res = trace_python_execution(bad_code)
        assert res.status in ("syntax_error", "error")
        assert res.error_guide is not None
        assert res.error_guide["error_type"] == expected_type
        assert res.error_guide["how_to_fix"]


def test_required_examples_and_recursion_scope_flow_snapshots():
    """Verify Examples 1-4 and factorial recursion produce reversible state snapshots without dummy Step 1."""
    # Example 1: Addition & Print
    ex1 = trace_python_execution("a = 10\nb = 20\ntotal = a + b\nprint(total)")
    assert ex1.status == "completed"
    assert ex1.stdout.strip() == "30"
    assert ex1.teaching_steps[0]["line"] == 1
    assert ex1.teaching_steps[0]["variables"]["a"]["value"] == 10
    assert ex1.teaching_steps[2]["visual_model"]["formula"] == "10 + 20 = 30"

    # Example 2: For Loop
    ex2 = trace_python_execution("for i in range(1, 4):\n    print(i)")
    assert ex2.stdout.strip().splitlines() == ["1", "2", "3"]
    assert ex2.teaching_steps[0]["line"] == 1
    assert ex2.teaching_steps[-1]["visual_model"]["completed"] is True

    # Example 3: While Loop
    ex3 = trace_python_execution("i = 1\nwhile i <= 3:\n    print(i)\n    i += 1")
    assert ex3.stdout.strip().splitlines() == ["1", "2", "3"]
    assert ex3.teaching_steps[0]["variables"]["i"]["value"] == 1

    # Example 4: Function add(10, 20)
    ex4 = trace_python_execution("def add(a, b):\n    return a + b\n\nresult = add(10, 20)\nprint(result)")
    assert ex4.stdout.strip() == "30"
    assert any(st.get("calling") and st["calling"]["to_signature"] == "add(10, 20)" for st in ex4.teaching_steps)
    assert any(st.get("returning") and st["returning"]["return_repr"] == "30" for st in ex4.teaching_steps)

    # Example 5: Recursion factorial(4) -> nested stack frames + unwinding Returns 24
    rec = trace_python_execution(
        "def factorial(x):\n    if x == 1:\n        return 1\n    else:\n        return x * factorial(x - 1)\n\nnum = 4\nprint(factorial(num))"
    )
    assert rec.status == "completed"
    assert rec.stdout.strip() == "24"
    max_depth = max(len(st.get("call_stack") or []) for st in rec.teaching_steps)
    assert max_depth >= 5  # Main Block + factorial(4), factorial(3), factorial(2), factorial(1)
    assert any(st.get("returning") and st["returning"]["return_repr"] == "24" for st in rec.teaching_steps)
    # Ensure recursive frames never bleed child x values into parent frame snapshots
    for st in rec.teaching_steps:
        for fr in st.get("call_stack") or []:
            sig = fr.get("call_signature") or ""
            if sig.startswith("factorial(") and sig.endswith(")"):
                expected_x = sig[len("factorial(") : -1]
                assert str(fr["variables"]["x"]["value"]) == expected_x
        if st.get("event") == "line" and st.get("function") == "factorial":
            act_fid = st.get("active_frame_id")
            matching = [fr for fr in (st.get("call_stack") or []) if fr.get("frame_id") == act_fid]
            if matching:
                assert st["variables"]["x"]["value"] == matching[0]["variables"]["x"]["value"]
