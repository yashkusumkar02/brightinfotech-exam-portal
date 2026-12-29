"""Comprehensive end-to-end test suite for DRISHTI Data Analytics Learning & Practice (Scenarios 1-8)."""

import json
import os
import sys
from unittest.mock import patch

from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_brightinfotech.db"
os.environ["SANDBOX_MODE"] = "local_isolated"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.ai.analytics_curriculum import validate_analytics_question_curriculum
from app.main import app, bootstrap_initial_data

bootstrap_initial_data()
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


def test_analytics_curriculum_strict_function_guardrail():
    """Scenario 1 rule: reject Pandas/split/groupby/boolean-indexing/np.mean when only basic NumPy creation & indexing are taught."""
    taught_topics = [
        {"name": "Array Creation", "allowed_functions": ["np.array", "np.zeros", "np.ones", "np.arange", "np.linspace"], "allowed_concepts": ["numpy_import", "array_creation"]},
        {"name": "Indexing", "allowed_functions": ["np.array"], "allowed_concepts": ["numpy_import", "indexing"]},
        {"name": "Reshape", "allowed_functions": ["np.array", "np.arange", "reshape"], "allowed_concepts": ["numpy_import", "reshape"]},
    ]

    # 1. Rejects Pandas DataFrame leak
    ok_pd, err_pd, _ = validate_analytics_question_curriculum(
        library="numpy",
        selected_topics=taught_topics,
        question_type="guided_coding",
        difficulty="easy",
        question_text="Load array into DataFrame",
        reference_solution="import pandas as pd\ndf = pd.DataFrame({'a': [1, 2]})\nprint(df)\n",
    )
    assert ok_pd is False
    assert "pandas" in err_pd.lower()

    # 2. Rejects untaught np.mean() statistical call
    ok_stat, err_stat, _ = validate_analytics_question_curriculum(
        library="numpy",
        selected_topics=taught_topics,
        question_type="guided_coding",
        difficulty="easy",
        question_text="Print average of numbers",
        reference_solution="import numpy as np\na = np.array([10, 20])\nprint(np.mean(a))\n",
    )
    assert ok_stat is False
    assert "np.mean" in err_stat

    # 3. Rejects untaught boolean indexing arr[arr > 5]
    ok_bool, err_bool, _ = validate_analytics_question_curriculum(
        library="numpy",
        selected_topics=taught_topics,
        question_type="guided_coding",
        difficulty="easy",
        question_text="Filter numbers > 5",
        reference_solution="import numpy as np\narr = np.array([2, 8, 4])\nprint(arr[arr > 5])\n",
    )
    assert ok_bool is False
    assert "boolean indexing" in err_bool.lower()

    # 4. Rejects str.split() in NumPy beginner stage
    ok_sp, err_sp, _ = validate_analytics_question_curriculum(
        library="numpy",
        selected_topics=taught_topics,
        question_type="guided_coding",
        difficulty="easy",
        question_text="Read list",
        reference_solution="import numpy as np\nnums = [int(x) for x in input().split()]\nprint(np.array(nums))\n",
    )
    assert ok_sp is False

    # 5. Accepts compliant beginner NumPy reshape solution
    ok_good, err_good, _ = validate_analytics_question_curriculum(
        library="numpy",
        selected_topics=taught_topics,
        question_type="guided_coding",
        difficulty="easy",
        question_text="Create 1..6 and reshape into 2 rows x 3 cols.",
        starter_code="import numpy as np\n# Write code\n",
        reference_solution="import numpy as np\narr = np.arange(1, 7)\nprint(arr.reshape(2, 3))\n",
    )
    assert ok_good is True, err_good


def test_analytics_scenarios_1_to_8_complete_end_to_end():
    admin_hdrs = _admin_headers()

    # Setup Batch 5 & Batch 2 + students
    b5 = client.post("/api/v1/admin/batches", headers=admin_hdrs, json={"name": "Batch 5 DA", "course_name": "Data Analytics"}).json()
    b2 = client.post("/api/v1/admin/batches", headers=admin_hdrs, json={"name": "Batch 2 Other", "course_name": "Data Analytics"}).json()

    s5 = client.post("/api/v1/admin/students", headers=admin_hdrs, json={
        "full_name": "DA Student Five",
        "username": "da_stu_5",
        "email": "da5@example.com",
        "password": "PassWord123!",
        "batch_ids": [b5["id"]],
    }).json()["student"]
    s2 = client.post("/api/v1/admin/students", headers=admin_hdrs, json={
        "full_name": "DA Student Two",
        "username": "da_stu_2",
        "email": "da2@example.com",
        "password": "PassWord123!",
        "batch_ids": [b2["id"]],
    }).json()["student"]

    hdr5 = _student_headers("da_stu_5", "PassWord123!")
    hdr2 = _student_headers("da_stu_2", "PassWord123!")

    # All new batches default to Data Analytics DISABLED until explicitly enabled by Admin
    assert client.get("/api/v1/student/analytics/dashboard", headers=hdr5).status_code == 403
    assert client.get("/api/v1/student/analytics/dashboard", headers=hdr2).status_code == 403

    # Admin enables Data Analytics for Batch 5 (keeping Batch 2 disabled)
    enable_b5 = client.put(
        f"/api/v1/admin/batches/{b5['id']}/analytics-access",
        headers=admin_hdrs,
        json={
            "is_enabled": True,
            "learning_status": "learning",
            "enabled_libraries": ["python_foundation", "numpy", "pandas", "matplotlib", "seaborn"],
        },
    )
    assert enable_b5.status_code == 200, enable_b5.text
    assert enable_b5.json()["is_enabled"] is True

    # Load seeded curriculum & verify Pandas starts LOCKED (Scenario 3)
    courses = client.get("/api/v1/admin/analytics/courses", headers=admin_hdrs).json()
    assert len(courses) >= 1
    course = courses[0]
    modules = course["modules"]
    np_create_mod = next(m for m in modules if "Array Creation" in m["title"])
    np_reshape_mod = next(m for m in modules if "Reshaping" in m["title"])
    np_adv_mod = next(m for m in modules if "Advanced NumPy" in m["title"])
    pandas_mod = next(m for m in modules if m["library"] == "pandas")
    viz_mod = next(m for m in modules if m["library"] == "matplotlib")

    # Scenario 3: Before publishing Pandas, student dashboard marks Pandas as locked and direct API returns 403
    dash_before = client.get("/api/v1/student/analytics/dashboard", headers=hdr5).json()
    pd_card = next(m for m in dash_before["modules"] if m["id"] == pandas_mod["id"])
    assert pd_card["status"] == "locked"
    assert pd_card["is_accessible"] is False
    assert client.get(f"/api/v1/student/analytics/modules/{pandas_mod['id']}", headers=hdr5).status_code == 403

    # Scenario 1: Admin marks ONLY NumPy Creation & Reshape topics as Taught; untaught topic generation is blocked
    creation_topic = np_create_mod["topics"][0]
    reshape_topic = np_reshape_mod["topics"][0]
    adv_topic = np_adv_mod["topics"][0]

    # Attempting AI generation with untaught topic MUST fail with 400
    untaught_gen = client.post(
        "/api/v1/admin/analytics/questions/ai-generate",
        headers=admin_hdrs,
        json={
            "course_id": course["id"],
            "library": "numpy",
            "module_id": np_adv_mod["id"],
            "topic_ids": [adv_topic["id"]],
            "count": 1,
        },
    )
    assert untaught_gen.status_code == 400

    # Mark Array Creation & Reshape as Taught (Scenario 1)
    assert client.put(
        f"/api/v1/admin/analytics/topics/{creation_topic['id']}/status",
        headers=admin_hdrs,
        json={"status": "taught"},
    ).status_code == 200
    assert client.put(
        f"/api/v1/admin/analytics/topics/{reshape_topic['id']}/status",
        headers=admin_hdrs,
        json={"status": "taught"},
    ).status_code == 200

    # Enable an AI provider & test mock AI generator returning 1 violating Pandas item + 1 valid NumPy item
    put_prov = client.put(
        "/api/v1/admin/ai-providers/openrouter",
        headers=admin_hdrs,
        json={
            "is_enabled": True,
            "role": "primary",
            "model_name": "openai/gpt-4o-mini",
            "base_url": "https://openrouter.ai/api/v1",
            "api_key": "sk-or-test-da-12345",
        },
    )
    assert put_prov.status_code == 200, put_prov.text
    ai_mixed_resp = {
        "questions": [
            {
                "title": "Leaked Pandas Problem",
                "topic_name": "Reshape",
                "question_type": "guided_coding",
                "difficulty": "easy",
                "question_text": "Create a Pandas DataFrame from reshaped array.",
                "starter_code": "import pandas as pd\n",
                "reference_solution": "import pandas as pd\nprint(pd.DataFrame({'a': [1, 2]}))\n",
                "test_cases": [{"input_data": "", "expected_output": "   a\n0  1\n1  2", "is_hidden": False}],
            },
            {
                "title": "Reshape 1..6 Grid",
                "topic_name": "Reshape",
                "question_type": "guided_coding",
                "difficulty": "easy",
                "question_text": "Create numbers 1 to 6 with np.arange and reshape into 2 rows x 3 columns, then print it.",
                "starter_code": "import numpy as np\n# Complete the code\n",
                "reference_solution": "import numpy as np\narr = np.arange(1, 7)\nprint(arr.reshape(2, 3))\n",
                "hints": ["Use np.arange(1, 7) and .reshape(2, 3)."],
                "test_cases": [{"input_data": "", "expected_output": "[[1 2 3]\n [4 5 6]]", "is_hidden": False}],
            },
        ]
    }
    with patch("app.ai.analytics_generator._call_llm_provider", return_value=(json.dumps(ai_mixed_resp), {"total_tokens": 120})):
        gen_res = client.post(
            "/api/v1/admin/analytics/questions/ai-generate",
            headers=admin_hdrs,
            json={
                "course_id": course["id"],
                "library": "numpy",
                "module_id": np_reshape_mod["id"],
                "topic_ids": [reshape_topic["id"]],
                "practice_level": "guided_coding",
                "difficulty": "easy",
                "count": 1,
                "question_types": ["guided_coding"],
            },
        )
    assert gen_res.status_code == 201, gen_res.text
    gdata = gen_res.json()
    assert gdata["generated_count"] == 1
    assert gdata["rejected_count"] == 1
    assert gdata["questions"][0]["title"] == "Reshape 1..6 Grid"
    assert gdata["questions"][0]["status"] == "draft"
    q_reshape_id = gdata["questions"][0]["id"]

    # Draft question MUST NOT be accessible to students
    assert client.get(f"/api/v1/student/analytics/questions/{q_reshape_id}", headers=hdr5).status_code == 403

    # Create a second easy question + an independent hard question with hidden test case under Reshape for mastery/recommendations
    q_ind = client.post(
        "/api/v1/admin/analytics/questions",
        headers=admin_hdrs,
        json={
            "course_id": course["id"],
            "module_id": np_reshape_mod["id"],
            "topic_id": reshape_topic["id"],
            "library": "numpy",
            "topic_name": "Reshape",
            "practice_level": "independent_coding",
            "question_type": "independent_coding",
            "difficulty": "medium",
            "title": "2D Grid Shape Check",
            "question_text": "Create 1..8 with np.arange(1, 9), reshape to (2, 4), and print shape.",
            "starter_code": "import numpy as np\n",
            "reference_solution": "import numpy as np\na = np.arange(1, 9).reshape(2, 4)\nprint(a.shape)\n",
            "hints": ["Call .shape attribute without parentheses."],
            "test_cases": [
                {"input_data": "", "expected_output": "(2, 4)", "is_hidden": False},
                {"input_data": "", "expected_output": "(2, 4)", "is_hidden": True},
            ],
            "status": "draft",
        },
    )
    assert q_ind.status_code == 201, q_ind.text
    q_ind_id = q_ind.json()["id"]

    # Scenario 2: Admin assigns Practice Set to Batch 5 ONLY & publishes
    pset_res = client.post(
        "/api/v1/admin/analytics/practice-sets",
        headers=admin_hdrs,
        json={
            "title": "Batch 5 NumPy Reshape Lab",
            "description": "Practice reshaping 1D arrays into 2D grids.",
            "course_id": course["id"],
            "module_id": np_reshape_mod["id"],
            "library": "numpy",
            "practice_level": "guided_coding",
            "difficulty": "easy",
            "question_ids": [q_reshape_id, q_ind_id],
            "status": "published",
            "assign_all": False,
            "batch_ids": [b5["id"]],
        },
    )
    assert pset_res.status_code == 201, pset_res.text
    pset_id = pset_res.json()["id"]

    # Batch 5 student CAN access; Batch 2 student CANNOT access!
    dash5 = client.get("/api/v1/student/analytics/dashboard", headers=hdr5).json()
    assert any(ps["id"] == pset_id for ps in dash5["practice_sets"])
    assert client.get("/api/v1/student/analytics/dashboard", headers=hdr2).status_code == 403
    assert client.get(f"/api/v1/student/analytics/questions/{q_reshape_id}", headers=hdr2).status_code == 403

    # Verify visual execution tracer returns real ndarray structure (Section 11)
    viz_res = client.post(
        "/api/v1/student/analytics/visualize",
        headers=hdr5,
        json={"code": "import numpy as np\ngrid = np.arange(1, 7).reshape(2, 3)\nprint(grid)\n"},
    )
    assert viz_res.status_code == 200, viz_res.text
    vjson = viz_res.json()
    assert vjson["status"] == "completed"
    assert any(obj["kind"] == "ndarray" and obj["shape"] == [2, 3] for obj in vjson["visual_objects"])

    # Scenario 4 & 5: Student opens workspace (no reference_solution or hidden test exposed!), runs code -> stays in_progress
    ws_get = client.get(f"/api/v1/student/analytics/questions/{q_ind_id}", headers=hdr5).json()
    assert "reference_solution" not in ws_get["question"]
    assert len(ws_get["question"]["public_test_cases"]) == 1
    assert ws_get["question"]["hidden_test_cases_count"] == 1

    run_r = client.post(
        f"/api/v1/student/analytics/questions/{q_ind_id}/run",
        headers=hdr5,
        json={"code": "import numpy as np\na = np.arange(1, 9).reshape(2, 4)\nprint(a.shape)\n"},
    ).json()
    assert run_r["status"] == "completed"
    assert run_r["stdout"].strip() == "(2, 4)"
    assert run_r["completion_status"] == "in_progress"  # Run NEVER marks completed

    # Scenario 7: Fail twice on q_reshape -> mastery transitions to needs_improvement -> adaptive recommendation emitted
    for _ in range(2):
        fail_sub = client.post(
            f"/api/v1/student/analytics/questions/{q_reshape_id}/submit",
            headers=hdr5,
            json={"code": "print('wrong')\n"},
        ).json()
        assert fail_sub["is_correct"] is False
    assert fail_sub["mastery_status"] == "needs_improvement"

    dash5_rec = client.get("/api/v1/student/analytics/dashboard", headers=hdr5).json()
    assert any(r["type"] == "remediation" and r["show_visual_guide"] is True for r in dash5_rec["recommendations"])

    # Ask AI Tutor (fallback or mocked) -> strictly uses approved topics
    tutor_r = client.post(
        f"/api/v1/student/analytics/questions/{q_reshape_id}/tutor",
        headers=hdr5,
        json={"message": "How do I reshape?", "code": "import numpy as np\narr = np.arange(1, 7)\n"},
    )
    assert tutor_r.status_code == 200
    assert tutor_r.json()["reply"]

    # Now solve both questions correctly -> mastery becomes proficient after 2+ correct attempts
    sub1 = client.post(
        f"/api/v1/student/analytics/questions/{q_reshape_id}/submit",
        headers=hdr5,
        json={"code": "import numpy as np\narr = np.arange(1, 7)\nprint(arr.reshape(2, 3))\n"},
    ).json()
    assert sub1["is_correct"] is True
    assert sub1["completion_status"] == "completed"

    sub2 = client.post(
        f"/api/v1/student/analytics/questions/{q_ind_id}/submit",
        headers=hdr5,
        json={"code": "import numpy as np\na = np.arange(1, 9).reshape(2, 4)\nprint(a.shape)\n"},
    ).json()
    assert sub2["is_correct"] is True
    assert sub2["passed_test_cases"] == 2
    assert sub2["total_test_cases"] == 2

    # Scenario 6: Attach synthetic students.csv to a Pandas CSV question AND Matplotlib chart question
    datasets = client.get("/api/v1/admin/analytics/datasets", headers=admin_hdrs).json()
    stu_ds = next(d for d in datasets if d["filename"] == "students.csv")
    pd_clean_mod = next(m for m in modules if "Cleaning" in m["title"])
    pd_topic = pd_clean_mod["topics"][0]
    client.put(f"/api/v1/admin/analytics/topics/{pd_topic['id']}/status", headers=admin_hdrs, json={"status": "taught"})

    q_csv = client.post(
        "/api/v1/admin/analytics/questions",
        headers=admin_hdrs,
        json={
            "course_id": course["id"],
            "module_id": pd_clean_mod["id"],
            "topic_id": pd_topic["id"],
            "library": "pandas",
            "topic_name": pd_topic["name"],
            "practice_level": "real_world",
            "question_type": "dataset_analysis",
            "difficulty": "easy",
            "title": "Top Python Score from students.csv",
            "question_text": "Load students.csv and print the highest python_marks.",
            "starter_code": "import pandas as pd\ndf = pd.read_csv('students.csv')\n",
            "reference_solution": "import pandas as pd\ndf = pd.read_csv('students.csv')\nprint(int(df['python_marks'].max()))\n",
            "dataset_id": stu_ds["id"],
            "test_cases": [{"input_data": "", "expected_output": "95", "is_hidden": False}],
            "status": "draft",
        },
    )
    assert q_csv.status_code == 201, q_csv.text
    q_csv_id = q_csv.json()["id"]

    # Admin verifies CSV solution directly
    ver_csv = client.post(f"/api/v1/admin/analytics/questions/{q_csv_id}/verify-solution", headers=admin_hdrs).json()
    assert ver_csv["verified"] is True
    assert ver_csv["stdout"].strip() == "95"

    # Visualization chart task
    viz_topic = viz_mod["topics"][0]
    q_chart = client.post(
        "/api/v1/admin/analytics/questions",
        headers=admin_hdrs,
        json={
            "course_id": course["id"],
            "module_id": viz_mod["id"],
            "topic_id": viz_topic["id"],
            "library": "matplotlib",
            "topic_name": viz_topic["name"],
            "practice_level": "real_world",
            "question_type": "visualization",
            "difficulty": "easy",
            "title": "Monthly Sales Bar Chart",
            "question_text": "Plot a bar chart of sales using plt.bar().",
            "starter_code": "import matplotlib.pyplot as plt\n",
            "reference_solution": "import matplotlib.pyplot as plt\nplt.bar(['Jan', 'Feb'], [10, 20])\nplt.title('Sales')\nplt.show()\n",
            "eval_mode": "chart",
            "test_cases": [{"input_data": "", "expected_output": "", "is_hidden": False}],
            "status": "draft",
        },
    )
    assert q_chart.status_code == 201, q_chart.text
    q_chart_id = q_chart.json()["id"]

    pd_set = client.post(
        "/api/v1/admin/analytics/practice-sets",
        headers=admin_hdrs,
        json={
            "title": "CSV & Chart Lab",
            "course_id": course["id"],
            "module_id": pd_clean_mod["id"],
            "library": "pandas",
            "practice_level": "real_world",
            "question_ids": [q_csv_id, q_chart_id],
            "status": "published",
            "batch_ids": [b5["id"]],
        },
    )
    assert pd_set.status_code == 201
    # Also publish viz module for chart question
    client.put(
        f"/api/v1/admin/analytics/modules/{viz_mod['id']}",
        headers=admin_hdrs,
        json={
            "course_id": course["id"],
            "title": viz_mod["title"],
            "library": viz_mod["library"],
            "stage_number": viz_mod["stage_number"],
            "sort_order": viz_mod["sort_order"],
            "description": viz_mod["description"],
            "is_published": True,
            "is_archived": False,
            "published_levels": ["real_world"],
        },
    )

    # Batch 5 submits CSV analysis & Chart generation; Batch 2 STILL cannot download dataset!
    assert client.get(f"/api/v1/student/analytics/datasets/{stu_ds['id']}/download", headers=hdr2).status_code == 403
    assert client.get(f"/api/v1/student/analytics/datasets/{stu_ds['id']}/download", headers=hdr5).status_code == 200

    csv_sub = client.post(
        f"/api/v1/student/analytics/questions/{q_csv_id}/submit",
        headers=hdr5,
        json={"code": "import pandas as pd\ndf = pd.read_csv('students.csv')\nprint(int(df['python_marks'].max()))\n"},
    ).json()
    assert csv_sub["is_correct"] is True

    chart_sub = client.post(
        f"/api/v1/student/analytics/questions/{q_chart_id}/submit",
        headers=hdr5,
        json={"code": "import matplotlib.pyplot as plt\nplt.bar(['A', 'B'], [5, 10])\nplt.title('Test')\nplt.show()\n"},
    ).json()
    assert chart_sub["is_correct"] is True
    assert len(chart_sub["charts"]) >= 1
    assert chart_sub["charts"][0].startswith("data:image/png;base64,")

    # Student feedback + Scenario 8: Admin Analytics, Batch Comparison, Student Detail & CSV Export
    fb_res = client.post(
        "/api/v1/student/analytics/feedback",
        headers=hdr5,
        json={"question_id": q_csv_id, "category": "question_easy", "comment": "Very clear CSV task!"},
    )
    assert fb_res.status_code == 201

    adm_prog = client.get(f"/api/v1/admin/analytics/progress?batch_id={b5['id']}", headers=admin_hdrs).json()
    assert adm_prog["summary"]["total_submissions"] >= 4
    assert any(st["student_id"] == s5["id"] for st in adm_prog["student_rows"])

    stu_detail = client.get(f"/api/v1/admin/analytics/students/{s5['id']}", headers=admin_hdrs).json()
    assert len(stu_detail["submissions"]) >= 4

    csv_export = client.get(f"/api/v1/admin/analytics/reports/export?batch_id={b5['id']}", headers=admin_hdrs)
    assert csv_export.status_code == 200
    assert "DA Student Five" in csv_export.text


def test_analytics_live_step_by_step_tracer():
    """Verify POST /student/analytics/visualize returns real sys.settrace steps for NumPy reshape/index and Pandas NaN cleanup."""
    hdr5 = _student_headers("da_stu_5", "PassWord123!")

    code = (
        "import numpy as np\n"
        "arr = np.arange(1, 7)\n"
        "grid = arr.reshape(2, 3)\n"
        "val = grid[1, 2]\n"
        "print(val)\n"
    )
    resp = client.post("/api/v1/student/analytics/visualize", headers=hdr5, json={"code": code})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "completed"
    steps = data["steps"]
    assert len(steps) == 5

    # Step 2: arr created (1D shape [6]), stdout still empty
    assert steps[1]["line_number"] == 2
    assert "arr" in steps[1]["changed_vars"]
    arr_obj = next(v for v in steps[1]["visual_objects"] if v["name"] == "arr")
    assert arr_obj["shape"] == [6]
    assert arr_obj["changed"] is True
    assert steps[1]["stdout"] == ""

    # Step 3: grid reshaped (2D shape [2, 3])
    assert steps[2]["line_number"] == 3
    assert steps[2]["operation_tag"] == "reshape"
    assert "grid" in steps[2]["changed_vars"]
    grid_obj = next(v for v in steps[2]["visual_objects"] if v["name"] == "grid")
    assert grid_obj["shape"] == [2, 3]
    assert grid_obj["ndim"] == 2

    # Step 4: 2D indexing highlights grid[1, 2]
    assert steps[3]["line_number"] == 4
    assert any(h.get("kind") == "index_2d" and h.get("row") == 1 and h.get("col") == 2 for h in steps[3]["highlights"])
    val_obj = next(v for v in steps[3]["visual_objects"] if v["name"] == "val")
    assert val_obj["value"] == "6"

    # Step 5: print(val) emits stdout incrementally
    assert steps[4]["line_number"] == 5
    assert steps[4]["stdout"].strip() == "6"
    assert len(steps[4]["teacher_explanation"]) > 15

    # Also check Pandas DataFrame NaN tracking & cleanup
    pd_code = (
        "import pandas as pd\n"
        "df = pd.DataFrame({'name': ['A', 'B'], 'marks': [90, None]})\n"
        "clean = df.fillna(75)\n"
    )
    pd_resp = client.post("/api/v1/student/analytics/visualize", headers=hdr5, json={"code": pd_code})
    assert pd_resp.status_code == 200, pd_resp.text
    pd_steps = pd_resp.json()["steps"]
    assert len(pd_steps) == 3
    df_step2 = next(v for v in pd_steps[1]["visual_objects"] if v["name"] == "df")
    assert df_step2["missing_counts"]["marks"] == 1
    clean_step3 = next(v for v in pd_steps[2]["visual_objects"] if v["name"] == "clean")
    assert clean_step3["missing_counts"]["marks"] == 0


def test_batch_wise_and_student_wise_analytics_visibility_acceptance():
    """Verify all 8 acceptance criteria for batch-wise & student-wise Data Analytics visibility."""
    admin_hdrs = _admin_headers()

    b5_new = client.post("/api/v1/admin/batches", headers=admin_hdrs, json={"name": "Batch 5 Vis", "course_name": "Python"}).json()
    b4_new = client.post("/api/v1/admin/batches", headers=admin_hdrs, json={"name": "Batch 4 Vis", "course_name": "Python"}).json()

    st_b5_a = client.post("/api/v1/admin/students", headers=admin_hdrs, json={
        "full_name": "B5 Learner A",
        "username": "vis_b5_a",
        "email": "vis_b5_a@example.com",
        "password": "PassWord123!",
        "batch_ids": [b5_new["id"]],
    }).json()["student"]
    st_b5_b = client.post("/api/v1/admin/students", headers=admin_hdrs, json={
        "full_name": "B5 Learner B",
        "username": "vis_b5_b",
        "email": "vis_b5_b@example.com",
        "password": "PassWord123!",
        "batch_ids": [b5_new["id"]],
    }).json()["student"]
    st_b4_a = client.post("/api/v1/admin/students", headers=admin_hdrs, json={
        "full_name": "B4 Learner A",
        "username": "vis_b4_a",
        "email": "vis_b4_a@example.com",
        "password": "PassWord123!",
        "batch_ids": [b4_new["id"]],
    }).json()["student"]
    st_b4_b = client.post("/api/v1/admin/students", headers=admin_hdrs, json={
        "full_name": "B4 Learner B",
        "username": "vis_b4_b",
        "email": "vis_b4_b@example.com",
        "password": "PassWord123!",
        "batch_ids": [b4_new["id"]],
    }).json()["student"]

    h_b5a = _student_headers("vis_b5_a", "PassWord123!")
    h_b5b = _student_headers("vis_b5_b", "PassWord123!")
    h_b4a = _student_headers("vis_b4_a", "PassWord123!")
    h_b4b = _student_headers("vis_b4_b", "PassWord123!")

    # Criterion 1 & 2: New batches default to disabled; enabling NumPy for Batch 5 enables ONLY Batch 5 students
    assert client.get("/api/v1/auth/student/me", headers=h_b4a).json()["data_analytics_access"]["has_access"] is False
    assert client.get("/api/v1/student/dashboard", headers=h_b4a).json()["data_analytics_access"]["has_access"] is False

    en = client.put(
        f"/api/v1/admin/batches/{b5_new['id']}/analytics-access",
        headers=admin_hdrs,
        json={"is_enabled": True, "learning_status": "learning", "enabled_libraries": ["numpy"]},
    )
    assert en.status_code == 200
    assert client.get("/api/v1/auth/student/me", headers=h_b5a).json()["data_analytics_access"]["has_access"] is True
    assert client.get("/api/v1/auth/student/me", headers=h_b5b).json()["data_analytics_access"]["has_access"] is True
    assert client.get("/api/v1/auth/student/me", headers=h_b4a).json()["data_analytics_access"]["has_access"] is False

    # Check Admin modules: publish Array Creation (NumPy) + Pandas Series (Pandas)
    course = client.get("/api/v1/admin/analytics/courses", headers=admin_hdrs).json()[0]
    np_mod = next(m for m in course["modules"] if "Array Creation" in m["title"])
    pd_mod = next(m for m in course["modules"] if m["library"] == "pandas")

    client.put(
        f"/api/v1/admin/analytics/modules/{np_mod['id']}",
        headers=admin_hdrs,
        json={
            "course_id": course["id"],
            "title": np_mod["title"],
            "library": np_mod["library"],
            "stage_number": np_mod["stage_number"],
            "sort_order": np_mod["sort_order"],
            "description": np_mod["description"],
            "is_published": True,
            "is_archived": False,
            "published_levels": ["learn_understand", "guided_coding"],
        },
    )
    client.put(
        f"/api/v1/admin/analytics/modules/{pd_mod['id']}",
        headers=admin_hdrs,
        json={
            "course_id": course["id"],
            "title": pd_mod["title"],
            "library": pd_mod["library"],
            "stage_number": pd_mod["stage_number"],
            "sort_order": pd_mod["sort_order"],
            "description": pd_mod["description"],
            "is_published": True,
            "is_archived": False,
            "published_levels": ["learn_understand"],
        },
    )

    # Criterion 3 & 4: Batch 5 accesses NumPy (200), Pandas remains HIDDEN & 403 until enabled for Batch 5!
    assert client.get(f"/api/v1/student/analytics/modules/{np_mod['id']}", headers=h_b5a).status_code == 200
    assert client.get(f"/api/v1/student/analytics/modules/{pd_mod['id']}", headers=h_b5a).status_code == 403
    dash_b5a = client.get("/api/v1/student/analytics/dashboard", headers=h_b5a).json()
    assert not any(m["library"] == "pandas" for m in dash_b5a["modules"])

    # Separately enable Pandas for Batch 5 -> now Pandas becomes accessible
    client.put(
        f"/api/v1/admin/batches/{b5_new['id']}/analytics-access",
        headers=admin_hdrs,
        json={"is_enabled": True, "learning_status": "learning", "enabled_libraries": ["numpy", "pandas"]},
    )
    assert client.get(f"/api/v1/student/analytics/modules/{pd_mod['id']}", headers=h_b5a).status_code == 200

    # Criterion 5: Grant individual access to ONE student in Batch 4 (st_b4_a); st_b4_b remains denied
    client.put(
        f"/api/v1/admin/analytics/students/{st_b4_a['id']}/access",
        headers=admin_hdrs,
        json={"override_mode": "grant", "enabled_libraries": ["numpy"], "reason": "Fast track"},
    )
    assert client.get("/api/v1/auth/student/me", headers=h_b4a).json()["data_analytics_access"]["has_access"] is True
    assert client.get("/api/v1/student/analytics/dashboard", headers=h_b4a).status_code == 200
    assert client.get("/api/v1/student/analytics/dashboard", headers=h_b4b).status_code == 403

    # Criterion 6 & 7: Restrict ONE student in Batch 5 (st_b5_b); loses access to ALL analytics endpoints (403)
    client.put(
        f"/api/v1/admin/analytics/students/{st_b5_b['id']}/access",
        headers=admin_hdrs,
        json={"override_mode": "restrict", "reason": "Temporary hold"},
    )
    assert client.get("/api/v1/auth/student/me", headers=h_b5b).json()["data_analytics_access"]["has_access"] is False
    assert client.get("/api/v1/student/analytics/dashboard", headers=h_b5b).status_code == 403
    assert client.get(f"/api/v1/student/analytics/modules/{np_mod['id']}", headers=h_b5b).status_code == 403
    assert client.post("/api/v1/student/analytics/visualize", headers=h_b5b, json={"code": "print(1)"}).status_code == 403

    # Verify Admin Visibility Report metrics
    report = client.get("/api/v1/admin/analytics/access-overview", headers=admin_hdrs).json()
    assert report["summary"]["enabled_batches"] >= 1
    assert report["summary"]["individually_granted_students"] >= 1
    assert report["summary"]["individually_restricted_students"] >= 1

    # Criterion 8: Create & submit exercise in Batch 5, disable Batch 5 -> 403, re-enable -> progress preserved!
    topic_id = np_mod["topics"][0]["id"]
    client.put(f"/api/v1/admin/analytics/topics/{topic_id}/status", headers=admin_hdrs, json={"status": "taught"})
    q_vis_resp = client.post(
        "/api/v1/admin/analytics/questions",
        headers=admin_hdrs,
        json={
            "course_id": course["id"],
            "module_id": np_mod["id"],
            "topic_id": topic_id,
            "library": "numpy",
            "practice_level": "guided_coding",
            "question_type": "guided_coding",
            "difficulty": "easy",
            "title": "Preserve Progress Test",
            "question_text": "Create and print NumPy array [2, 3].",
            "starter_code": "import numpy as np\n",
            "reference_solution": "import numpy as np\nprint(np.array([2, 3]))\n",
            "eval_mode": "whitespace",
            "test_cases": [{"input_data": "", "expected_output": "[2 3]", "is_hidden": False}],
            "status": "published",
        },
    )
    assert q_vis_resp.status_code == 201, q_vis_resp.text
    q_vis = q_vis_resp.json()
    pset_vis = client.post(
        "/api/v1/admin/analytics/practice-sets",
        headers=admin_hdrs,
        json={
            "title": "Preservation Lab",
            "course_id": course["id"],
            "module_id": np_mod["id"],
            "library": "numpy",
            "practice_level": "guided_coding",
            "question_ids": [q_vis["id"]],
            "status": "published",
            "batch_ids": [b5_new["id"]],
        },
    ).json()
    assert pset_vis["status"] == "published"

    sub_res = client.post(
        f"/api/v1/student/analytics/questions/{q_vis['id']}/submit",
        headers=h_b5a,
        json={"code": "import numpy as np\nprint(np.array([2, 3]))\n"},
    ).json()
    assert sub_res["is_correct"] is True

    # Disable Batch 5 -> st_b5_a blocked (403)
    client.put(
        f"/api/v1/admin/batches/{b5_new['id']}/analytics-access",
        headers=admin_hdrs,
        json={"is_enabled": False, "learning_status": "not_started", "enabled_libraries": []},
    )
    assert client.get("/api/v1/student/analytics/dashboard", headers=h_b5a).status_code == 403

    # Re-enable Batch 5 -> completed_questions == 1 is preserved!
    client.put(
        f"/api/v1/admin/batches/{b5_new['id']}/analytics-access",
        headers=admin_hdrs,
        json={"is_enabled": True, "learning_status": "learning", "enabled_libraries": ["numpy"]},
    )
    dash_restored = client.get("/api/v1/student/analytics/dashboard", headers=h_b5a).json()
    assert dash_restored["summary"]["completed_questions"] >= 1
