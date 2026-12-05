"""Real HTTP Concurrent Student Load Benchmark (10, 25, 50, 100 concurrent students).

Spins up seeded students + exam directly in SQLite (or hits a running uvicorn instance),
executes full student lifecycle flows concurrently:
  1. Student Login
  2. Start Exam (with blueprint pool fallback / mocked or configured AI)
  3. Autosave answers & question navigation
  4. Send monitoring telemetry
  5. Finalize submission
Reports success rate, failures, DB lock errors, p50 / p95 / p99 / max latencies, and process RSS memory.
"""

import asyncio
from datetime import date, time
import json
import os
import statistics
import sys
import time as py_time

import httpx

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

try:
    import psutil
except ImportError:
    psutil = None

BASE_URL = os.environ.get("LOAD_TEST_URL", "http://127.0.0.1:8011")


def _pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 2)


async def _run_single_student(client: httpx.AsyncClient, exam_id: str, username: str, password: str, access_code: str):
    t0 = py_time.perf_counter()
    try:
        # 1. Login
        r_login = await client.post(
            f"{BASE_URL}/api/v1/auth/student/login",
            json={"identifier": username, "password": password},
        )
        if r_login.status_code != 200:
            return False, (py_time.perf_counter() - t0) * 1000, f"login_{r_login.status_code}: {r_login.text[:120]}"
        token = r_login.json()["access_token"]
        hdrs = {"Authorization": f"Bearer {token}"}

        # 2. Start exam
        r_start = await client.post(
            f"{BASE_URL}/api/v1/student/exams/{exam_id}/start",
            headers=hdrs,
            json={"access_code": access_code, "camera_consent_given": True},
        )
        if r_start.status_code != 200:
            return False, (py_time.perf_counter() - t0) * 1000, f"start_{r_start.status_code}: {r_start.text[:120]}"
        s_data = r_start.json()
        att_id = s_data["attempt_id"]
        sess_tok = s_data.get("session_token") or ""
        s_hdrs = {**hdrs, "X-Exam-Session-Token": sess_tok}
        qs = s_data["questions"]

        # 3. Autosave answer on up to 3 questions
        for q in qs[:3]:
            ans_body = {"question_id": q["question_id"], "visited": True}
            if q["options"]:
                ans_body["selected_option"] = q["options"][0]
            else:
                ans_body["text_answer"] = "Sample response under load"
            r_ans = await client.post(
                f"{BASE_URL}/api/v1/student/attempts/{att_id}/answers",
                headers=s_hdrs,
                json=ans_body,
            )
            if r_ans.status_code != 200:
                return False, (py_time.perf_counter() - t0) * 1000, f"ans_{r_ans.status_code}"

        # 4. Monitoring event
        r_mon = await client.post(
            f"{BASE_URL}/api/v1/student/attempts/{att_id}/monitoring",
            headers=s_hdrs,
            json={"event_type": "face_detected"},
        )
        if r_mon.status_code != 200:
            return False, (py_time.perf_counter() - t0) * 1000, f"mon_{r_mon.status_code}"

        # 5. Final submit
        r_sub = await client.post(
            f"{BASE_URL}/api/v1/student/attempts/{att_id}/submit",
            headers=s_hdrs,
        )
        if r_sub.status_code != 200:
            return False, (py_time.perf_counter() - t0) * 1000, f"sub_{r_sub.status_code}"

        return True, (py_time.perf_counter() - t0) * 1000, None
    except Exception as exc:
        return False, (py_time.perf_counter() - t0) * 1000, repr(exc)


async def run_wave(concurrency: int, exam_id: str, users: list[tuple[str, str, str]]):
    limits = httpx.Limits(max_connections=max(20, concurrency + 20), max_keepalive_connections=concurrency)
    t_wave0 = py_time.perf_counter()
    async with httpx.AsyncClient(timeout=90.0, limits=limits) as client:
        tasks = [
            _run_single_student(client, exam_id, u, pw, code)
            for (u, pw, code) in users[:concurrency]
        ]
        results = await asyncio.gather(*tasks)
    elapsed_ms = round((py_time.perf_counter() - t_wave0) * 1000, 1)
    ok_lat = [lat for ok, lat, _ in results if ok]
    errs = [err for ok, _, err in results if not ok]
    return {
        "concurrency": concurrency,
        "success": len(ok_lat),
        "failed": len(errs),
        "wave_wall_ms": elapsed_ms,
        "p50_ms": _pct(ok_lat, 50),
        "p95_ms": _pct(ok_lat, 95),
        "p99_ms": _pct(ok_lat, 99),
        "max_ms": round(max(ok_lat), 2) if ok_lat else 0.0,
        "sample_errors": errs[:5],
    }


async def main():
    from app.core.config import get_settings

    cfg = get_settings()
    admin_email = cfg.INITIAL_ADMIN_EMAIL or "teacher@brightinfotech.example"
    admin_pw = cfg.INITIAL_ADMIN_PASSWORD or "AdminSecret!123"

    async with httpx.AsyncClient(timeout=60.0) as client:
        adm = await client.post(
            f"{BASE_URL}/api/v1/auth/admin/login",
            json={"email": admin_email, "password": admin_pw},
        )
        adm.raise_for_status()
        adm_hdrs = {"Authorization": f"Bearer {adm.json()['access_token']}"}

        # Pre-seed 100 students across 4 waves cleanly (10 + 25 + 50 + 100 = 185 or reuse fresh exams per wave)
        # Create a shared pool of 100 load test students
        batch = (
            await client.post(
                f"{BASE_URL}/api/v1/admin/batches",
                headers=adm_hdrs,
                json={"name": f"Load Wave Batch {int(py_time.time())}", "course_name": "Python Programming"},
            )
        ).json()

        csv_lines = ["full_name,username,email,phone"]
        for i in range(1, 102):
            csv_lines.append(f"Load Student {i},load_stu_{i}_{batch['id'][:6]},load{i}_{batch['id'][:6]}@student.example,999000{i:04d}")
        csv_bytes = ("\n".join(csv_lines)).encode("utf-8")

        imp = await client.post(
            f"{BASE_URL}/api/v1/admin/students/import-csv?batch_id={batch['id']}",
            headers=adm_hdrs,
            files={"file": ("load_students.csv", csv_bytes, "text/csv")},
        )
        imp.raise_for_status()
        created_students = imp.json()["created"]
        seeder_email = created_students[100]["email"]
        from app.core.database import SessionLocal
        from app.models.models import AIGenerationLog, QuestionBank, Student

        db_seed = SessionLocal()
        try:
            seeder_stu = db_seed.query(Student).filter(Student.email == seeder_email).first()
            seeder_id = seeder_stu.id
        finally:
            db_seed.close()

        wave_reports = []
        for wave_n in (10, 25, 50, 100):
            # Each wave uses a dedicated live exam with blueprint pool enabled so Start Exam executes end-to-end without external LLM quota failure
            ex_resp = await client.post(
                f"{BASE_URL}/api/v1/admin/exams",
                headers=adm_hdrs,
                json={
                    "title": f"Load Benchmark Wave {wave_n}",
                    "course_name": "Python Programming",
                    "batch_id": batch["id"],
                    "syllabus_topics": ["Variables", "Loops", "Functions"],
                    "exam_date": str(date.today()),
                    "start_time": "00:01:00",
                    "end_time": "23:59:00",
                    "duration_minutes": 45,
                    "total_marks": 10,
                    "passing_percentage": 40,
                    "mcq_count": 2,
                    "output_count": 1,
                    "conceptual_count": 1,
                    "easy_count": 2,
                    "medium_count": 1,
                    "hard_count": 1,
                    "difficulty": "mixed",
                    "allow_question_pool_reuse": True,
                    "max_tokens_budget": 5000,
                    "max_tokens_per_student": 5000,
                },
            )
            ex_resp.raise_for_status()
            ex_id = ex_resp.json()["id"]

            # Seed 4 approved baseline QuestionBank questions + token usage from dedicated seeder student
            db = SessionLocal()
            try:
                db.add(
                    AIGenerationLog(
                        exam_id=ex_id,
                        student_id=seeder_id,
                        provider="internal_pool",
                        model="blueprint_seed",
                        status="success",
                        question_count=4,
                        duration_ms=0,
                        total_tokens=5000,
                        from_pool_count=4,
                    )
                )
                for idx_q in range(4):
                    qt = "mcq" if idx_q < 2 else ("output_based" if idx_q == 2 else "conceptual")
                    db.add(
                        QuestionBank(
                            exam_id=ex_id,
                            student_id=seeder_id,
                            course_name="Python Programming",
                            topic="Variables",
                            difficulty="medium",
                            question_type=qt,
                            question_text=f"[Wave {wave_n}] Sample Question #{idx_q+1}?",
                            marks=2.5,
                            options=["A", "B", "C", "D"] if qt != "conceptual" else [],
                            correct_answer="A" if qt != "conceptual" else None,
                            acceptable_answers=["Sample response"] if qt == "conceptual" else [],
                            is_ai_generated=True,
                            is_approved=True,
                        )
                    )
                db.commit()
            finally:
                db.close()

            await client.post(
                f"{BASE_URL}/api/v1/admin/exams/{ex_id}/status?new_status=live&send_invitations=false",
                headers=adm_hdrs,
            )
            inv = (
                await client.post(
                    f"{BASE_URL}/api/v1/admin/exams/{ex_id}/invitations",
                    headers=adm_hdrs,
                    json={"send_email": False},
                )
            ).json()
            code_map = {d["email"].lower(): d["access_code"] for d in inv["dispatches"]}
            users_for_wave = [
                (s["username"], s["temporary_password"], code_map[s["email"].lower()])
                for s in created_students[:wave_n]
            ]

            rep = await run_wave(wave_n, ex_id, users_for_wave)
            if psutil:
                rep["client_rss_mb"] = round(psutil.Process().memory_info().rss / (1024 * 1024), 1)
            wave_reports.append(rep)
            print(json.dumps(rep))

        print("LOAD_TEST_SUMMARY=" + json.dumps(wave_reports))


if __name__ == "__main__":
    asyncio.run(main())
