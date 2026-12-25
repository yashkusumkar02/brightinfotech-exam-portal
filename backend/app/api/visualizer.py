"""Interactive Python Code Visualizer & Admin Visualization Analytics API endpoints."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.code_execution.visualizer_tracer import trace_python_execution
from app.core.database import get_db
from app.models.models import (
    Admin,
    Batch,
    BatchStudent,
    ExamAttempt,
    ResultReport,
    Student,
    VisualizationActivity,
    VisualizationExecutionStep,
    VisualizationSession,
    VisualizationTemplate,
)
from app.security.auth import get_current_admin, get_current_student
from app.security.rate_limit import enforce_rate_limit

router = APIRouter(tags=["Code Visualizer & Analytics"])

DEFAULT_TEMPLATES = [
    {
        "slug": "first-program-variables",
        "title": "First Program: Boxes & Math",
        "category": "Beginner Basics",
        "difficulty": "beginner",
        "description": "Start from zero: create labelled variable boxes, add numbers, and print output.",
        "code_content": (
            "age = 20\n"
            "name = 'Rahul'\n"
            "bonus = 5\n"
            "total = age + bonus\n"
            "print('Hello', name)\n"
            "print('Next milestone:', total)\n"
        ),
        "default_stdin": "",
        "concepts": ["variables", "arithmetic", "io_output"],
        "sort_order": 0,
    },
    {
        "slug": "voting-eligibility-ifelse",
        "title": "Decision Flowchart (if / else)",
        "category": "Conditionals",
        "difficulty": "beginner",
        "description": "See how Python checks age >= 18 and chooses the YES or NO path.",
        "code_content": (
            "age = 18\n"
            "if age >= 18:\n"
            "    print('Eligible')\n"
            "else:\n"
            "    print('Not Eligible')\n"
        ),
        "default_stdin": "",
        "concepts": ["variables", "conditionals", "io_output"],
        "sort_order": 1,
    },
    {
        "slug": "for-loop-range-intro",
        "title": "For Loop Number Sequence",
        "category": "Loops",
        "difficulty": "beginner",
        "description": "Follow range(1, 4) one number at a time until the loop stops.",
        "code_content": (
            "for i in range(1, 4):\n"
            "    print(i)\n"
        ),
        "default_stdin": "",
        "concepts": ["for_loop", "io_output"],
        "sort_order": 2,
    },
    {
        "slug": "variables-arithmetic",
        "title": "Variables & Arithmetic Swap",
        "category": "Variables",
        "difficulty": "beginner",
        "description": "Watch how Python creates variables, reassigns values, and prints output step by step.",
        "code_content": "x = 10\ny = 20\nz = x + y\nprint('Sum:', z)\nx, y = y, x\nprint('Swapped:', x, y)\n",
        "default_stdin": "",
        "concepts": ["variables", "arithmetic"],
        "sort_order": 1,
    },
    {
        "slug": "if-elif-else-grade",
        "title": "Conditionals (if / elif / else)",
        "category": "Conditionals",
        "difficulty": "beginner",
        "description": "See which boolean condition evaluates True or False and which branch executes.",
        "code_content": (
            "score = 78\n"
            "if score >= 90:\n"
            "    grade = 'A+'\n"
            "elif score >= 75:\n"
            "    grade = 'A'\n"
            "elif score >= 50:\n"
            "    grade = 'B'\n"
            "else:\n"
            "    grade = 'Needs Practice'\n"
            "print('Grade:', grade)\n"
        ),
        "default_stdin": "",
        "concepts": ["variables", "conditionals"],
        "sort_order": 2,
    },
    {
        "slug": "for-loop-sum",
        "title": "For Loop & Running Total",
        "category": "Loops",
        "difficulty": "beginner",
        "description": "Track loop counters, iteration state, and variable updates across every for-loop pass.",
        "code_content": (
            "numbers = [10, 25, 30, 15]\n"
            "total = 0\n"
            "for n in numbers:\n"
            "    if n >= 20:\n"
            "        total = total + n\n"
            "print('Filtered Total:', total)\n"
        ),
        "default_stdin": "",
        "concepts": ["variables", "list", "for_loop", "conditionals"],
        "sort_order": 3,
    },
    {
        "slug": "while-loop-countdown",
        "title": "While Loop Digit Sum",
        "category": "Loops",
        "difficulty": "beginner",
        "description": "Observe while-loop condition checks, floor division, and loop termination.",
        "code_content": (
            "num = 452\n"
            "digit_sum = 0\n"
            "while num > 0:\n"
            "    digit = num % 10\n"
            "    digit_sum += digit\n"
            "    num = num // 10\n"
            "print('Digit Sum:', digit_sum)\n"
        ),
        "default_stdin": "",
        "concepts": ["variables", "while_loop", "arithmetic"],
        "sort_order": 4,
    },
    {
        "slug": "nested-loops-matrix",
        "title": "Nested Loops Trace",
        "category": "Loops",
        "difficulty": "intermediate",
        "description": "Step through outer and inner loop variables simultaneously.",
        "code_content": (
            "pairs = []\n"
            "for i in range(1, 3):\n"
            "    for j in range(1, 4):\n"
            "        pairs.append((i, j))\n"
            "print('Pairs:', pairs)\n"
        ),
        "default_stdin": "",
        "concepts": ["for_loop", "nested_loops", "list", "tuple"],
        "sort_order": 5,
    },
    {
        "slug": "recursion-factorial",
        "title": "Recursion (factorial call flow)",
        "category": "Functions",
        "difficulty": "intermediate",
        "description": "See each recursive call frame stack up and return values back to Main Block.",
        "code_content": (
            "def factorial(x):\n"
            "    if x == 1:\n"
            "        return 1\n"
            "    else:\n"
            "        return x * factorial(x - 1)\n\n"
            "num = 4\n"
            "print('Factorial of', num, 'is', factorial(num))\n"
        ),
        "default_stdin": "",
        "concepts": ["functions", "recursion", "conditionals", "variables"],
        "sort_order": 7,
    },
    {
        "slug": "functions-call-stack",
        "title": "Functions & Call Stack",
        "category": "Functions",
        "difficulty": "intermediate",
        "description": "Visualize parameters, local frames, function calls, return values, and call stack unwinding.",
        "code_content": (
            "def square(val):\n"
            "    ans = val * val\n"
            "    return ans\n\n"
            "def sum_of_squares(a, b):\n"
            "    first = square(a)\n"
            "    second = square(b)\n"
            "    return first + second\n\n"
            "result = sum_of_squares(3, 4)\n"
            "print('Result:', result)\n"
        ),
        "default_stdin": "",
        "concepts": ["functions", "arithmetic", "variables"],
        "sort_order": 6,
    },
    {
        "slug": "lists-tuples-sets",
        "title": "Lists, Tuples & Sets in Memory",
        "category": "Data Structures",
        "difficulty": "beginner",
        "description": "Inspect list indexing, shared references, tuple packing, and set deduplication.",
        "code_content": (
            "marks = [80, 90, 80]\n"
            "alias = marks\n"
            "marks.append(95)\n"
            "coords = (12, 24)\n"
            "unique_marks = set(marks)\n"
            "print('Alias sees:', alias)\n"
            "print('Unique count:', len(unique_marks))\n"
        ),
        "default_stdin": "",
        "concepts": ["list", "tuple", "set", "variables"],
        "sort_order": 7,
    },
    {
        "slug": "dictionary-frequency",
        "title": "Dictionary Frequency Counter",
        "category": "Data Structures",
        "difficulty": "intermediate",
        "description": "Trace how dictionary keys and values are inserted and updated inside a loop.",
        "code_content": (
            "words = ['python', 'code', 'python', 'flow', 'code', 'python']\n"
            "freq = {}\n"
            "for w in words:\n"
            "    freq[w] = freq.get(w, 0) + 1\n"
            "print('Frequencies:', freq)\n"
        ),
        "default_stdin": "",
        "concepts": ["dictionary", "list", "for_loop"],
        "sort_order": 8,
    },
]


def seed_default_visualization_templates(db: Session) -> None:
    """Idempotently seed curated DRISHTI Python example templates."""
    existing_slugs = {row.slug for row in db.query(VisualizationTemplate.slug).all()}
    added = False
    for spec in DEFAULT_TEMPLATES:
        if spec["slug"] in existing_slugs:
            continue
        db.add(VisualizationTemplate(**spec))
        added = True
    if added:
        db.commit()


class VisualizeExecuteRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=25000)
    stdin_input: str = Field(default="", max_length=8000)
    title: str = Field(default="Custom Python Program", max_length=200)
    template_id: Optional[str] = None


@router.get("/student/visualizer/templates")
def list_visualizer_templates(
    _student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    seed_default_visualization_templates(db)
    rows = (
        db.query(VisualizationTemplate)
        .filter(VisualizationTemplate.is_active.is_(True))
        .order_by(VisualizationTemplate.sort_order.asc(), VisualizationTemplate.title.asc())
        .all()
    )
    return [
        {
            "id": r.id,
            "slug": r.slug,
            "title": r.title,
            "category": r.category,
            "difficulty": r.difficulty,
            "description": r.description,
            "code_content": r.code_content,
            "default_stdin": r.default_stdin,
            "concepts": r.concepts or [],
        }
        for r in rows
    ]


@router.post(
    "/student/visualizer/execute",
    dependencies=[Depends(enforce_rate_limit("visualizer_execute", 120))],
)
def execute_and_trace_python(
    payload: VisualizeExecuteRequest,
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    """Execute Python code in an isolated sandbox and return step-by-step trace events."""
    trace = trace_python_execution(payload.code, payload.stdin_input)

    primary_link = (
        db.query(BatchStudent)
        .filter(BatchStudent.student_id == student.id)
        .order_by(BatchStudent.assigned_at.desc())
        .first()
    )
    batch_id = primary_link.batch_id if primary_link else None

    code_hash = hashlib.sha256(payload.code.encode("utf-8")).hexdigest()
    first_lines = "\n".join(payload.code.strip().splitlines()[:6])[:350]

    session = VisualizationSession(
        student_id=student.id,
        batch_id=batch_id,
        template_id=payload.template_id,
        title=(payload.title or "Custom Python Program").strip()[:200],
        code_hash=code_hash,
        source_code_preview=first_lines,
        concept_tags=list(trace.concepts or []),
        status=trace.status,
        error_type=trace.error_type,
        error_message=trace.error_message[:500] if trace.error_message else None,
        total_steps=len(trace.steps),
        execution_time_ms=trace.execution_time_ms,
    )
    db.add(session)
    db.flush()

    # Persist up to 250 steps cleanly for session inspection without bloating DB storage
    for st in trace.steps[:250]:
        db.add(
            VisualizationExecutionStep(
                session_id=session.id,
                step_index=int(st.get("step", 0)),
                line_number=int(st.get("line", 0)),
                event_type=str(st.get("event", "line"))[:30],
                function_name=str(st.get("function", "<module>"))[:120],
                variables_snapshot=dict(st.get("variables") or {}),
                call_stack=list(st.get("call_stack") or []),
                stdout_snapshot=str(st.get("stdout") or "")[:4000],
            )
        )

    for concept in (trace.concepts or ["basics"])[:8]:
        db.add(
            VisualizationActivity(
                student_id=student.id,
                batch_id=batch_id,
                session_id=session.id,
                concept=str(concept)[:80],
                event_action="template_run" if payload.template_id else "run",
            )
        )

    db.commit()

    return {
        "session_id": session.id,
        "status": trace.status,
        "error_type": trace.error_type,
        "error_message": trace.error_message,
        "error_line": trace.error_line,
        "execution_time_ms": trace.execution_time_ms,
        "concepts": trace.concepts,
        "source_lines": trace.source_lines,
        "stdout": trace.stdout,
        "total_steps": len(trace.steps),
        "steps": trace.steps,
        "total_teaching_steps": len(trace.teaching_steps),
        "teaching_steps": trace.teaching_steps,
        "error_guide": trace.error_guide,
    }


@router.get("/student/visualizer/history")
def get_student_visualizer_history(
    limit: int = Query(default=12, ge=1, le=50),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(VisualizationSession)
        .filter(VisualizationSession.student_id == student.id)
        .order_by(VisualizationSession.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "title": r.title,
            "template_id": r.template_id,
            "source_code_preview": r.source_code_preview,
            "concept_tags": r.concept_tags or [],
            "status": r.status,
            "error_type": r.error_type,
            "total_steps": r.total_steps,
            "execution_time_ms": r.execution_time_ms,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/student/profile")
def get_student_profile_and_progress(
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    batches = [
        {
            "id": link.batch.id,
            "name": link.batch.name,
            "course_name": link.batch.course_name,
        }
        for link in student.batch_links
        if link.batch is not None
    ]
    attempts = db.query(ExamAttempt).filter(ExamAttempt.student_id == student.id).all()
    completed_attempts = [a for a in attempts if a.status in ("submitted", "auto_submitted")]
    reports = db.query(ResultReport).filter(ResultReport.student_id == student.id).all()
    avg_pct = round(sum(r.percentage for r in reports) / len(reports), 2) if reports else 0.0

    viz_rows = (
        db.query(VisualizationSession)
        .filter(VisualizationSession.student_id == student.id)
        .order_by(VisualizationSession.created_at.desc())
        .all()
    )
    concept_counter: Counter = Counter()
    for vr in viz_rows:
        for tag in vr.concept_tags or []:
            concept_counter[tag] += 1

    return {
        "student": {
            "id": student.id,
            "student_code": student.student_code,
            "username": student.username,
            "email": student.email,
            "full_name": student.full_name,
            "phone": student.phone,
            "is_active": student.is_active,
            "created_at": student.created_at,
            "batches": batches,
        },
        "exam_stats": {
            "total_attempts": len(attempts),
            "completed_exams": len(completed_attempts),
            "average_score": avg_pct,
        },
        "visualization_stats": {
            "total_sessions": len(viz_rows),
            "total_steps_traced": sum(v.total_steps for v in viz_rows),
            "top_concepts": [{"concept": k, "count": cnt} for k, cnt in concept_counter.most_common(8)],
        },
    }


@router.get("/admin/visualizer/analytics")
def get_admin_visualizer_analytics(
    _admin: Admin = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Aggregate student, batch, concept, template, and error analytics for Code Visualization."""
    sessions = db.query(VisualizationSession).order_by(VisualizationSession.created_at.desc()).all()
    students = {s.id: s for s in db.query(Student).all()}
    batches = {b.id: b for b in db.query(Batch).all()}
    templates = {t.id: t for t in db.query(VisualizationTemplate).all()}

    total_sessions = len(sessions)
    active_student_ids = {s.student_id for s in sessions if s.student_id}
    total_steps_traced = sum(s.total_steps for s in sessions)
    error_sessions = [s for s in sessions if s.status != "completed"]
    error_rate_pct = round((len(error_sessions) / total_sessions) * 100.0, 2) if total_sessions else 0.0

    concept_counts: Counter = Counter()
    template_counts: Counter = Counter()
    template_meta: dict[str, dict] = {}
    error_counts: Counter = Counter()
    batch_stats: dict = defaultdict(lambda: {"sessions": 0, "students": set()})
    student_stats: dict = defaultdict(lambda: {"sessions": 0, "errors": 0, "steps": 0, "last_at": None, "concepts": Counter()})
    daily_stats: dict = defaultdict(lambda: {"sessions": 0, "errors": 0})

    for sess in sessions:
        for tag in sess.concept_tags or []:
            concept_counts[tag] += 1
        if sess.template_id and sess.template_id in templates:
            tpl = templates[sess.template_id]
            tpl_key = tpl.id
            template_counts[tpl_key] += 1
            template_meta[tpl_key] = {
                "template_id": tpl.id,
                "title": tpl.title,
                "category": tpl.category or "Python",
            }
        elif sess.title and sess.title != "Custom Python Program":
            tpl_key = f"custom:{sess.title}"
            template_counts[tpl_key] += 1
            template_meta[tpl_key] = {
                "template_id": tpl_key,
                "title": sess.title,
                "category": "Custom Program",
            }

        if sess.status != "completed":
            error_counts[sess.error_type or sess.status] += 1

        if sess.batch_id:
            batch_stats[sess.batch_id]["sessions"] += 1
            if sess.student_id:
                batch_stats[sess.batch_id]["students"].add(sess.student_id)

        if sess.student_id:
            st_row = student_stats[sess.student_id]
            st_row["sessions"] += 1
            st_row["steps"] += sess.total_steps
            if sess.status != "completed":
                st_row["errors"] += 1
            if st_row["last_at"] is None or (sess.created_at and sess.created_at > st_row["last_at"]):
                st_row["last_at"] = sess.created_at
            for tag in sess.concept_tags or []:
                st_row["concepts"][tag] += 1

        day_key = sess.created_at.strftime("%Y-%m-%d") if sess.created_at else datetime.now(timezone.utc).strftime("%Y-%m-%d")
        daily_stats[day_key]["sessions"] += 1
        if sess.status != "completed":
            daily_stats[day_key]["errors"] += 1

    # Build 14-day trend
    today = datetime.now(timezone.utc).date()
    trend: List[dict] = []
    for offset in range(13, -1, -1):
        d_str = str(today - timedelta(days=offset))
        trend.append({
            "date": d_str,
            "sessions": daily_stats[d_str]["sessions"],
            "errors": daily_stats[d_str]["errors"],
        })

    batch_activity = []
    for bid, b in batches.items():
        st_b = batch_stats.get(bid, {"sessions": 0, "students": set()})
        batch_activity.append({
            "batch_id": bid,
            "batch_name": b.name,
            "course_name": b.course_name,
            "total_students": len(b.student_links),
            "active_visualizer_students": len(st_b["students"]),
            "total_sessions": st_b["sessions"],
            "session_count": st_b["sessions"],
        })
    batch_activity.sort(key=lambda x: x["total_sessions"], reverse=True)

    student_activity = []
    for sid, st_data in student_stats.items():
        stu = students.get(sid)
        if not stu:
            continue
        b_names = [lk.batch.name for lk in stu.batch_links if lk.batch is not None]
        student_activity.append({
            "student_id": sid,
            "full_name": stu.full_name,
            "student_code": stu.student_code,
            "email": stu.email,
            "batches": b_names,
            "batch_name": ", ".join(b_names) if b_names else "Unassigned",
            "total_sessions": st_data["sessions"],
            "session_count": st_data["sessions"],
            "total_steps_traced": st_data["steps"],
            "total_steps": st_data["steps"],
            "error_sessions": st_data["errors"],
            "error_count": st_data["errors"],
            "last_visualized_at": st_data["last_at"],
            "last_active_at": st_data["last_at"],
            "top_concepts": [k for k, _ in st_data["concepts"].most_common(4)],
        })
    student_activity.sort(key=lambda x: x["total_sessions"], reverse=True)

    return {
        "summary": {
            "total_sessions": total_sessions,
            "active_students_using_visualizer": len(active_student_ids),
            "total_steps_traced": total_steps_traced,
            "error_count": len(error_sessions),
            "error_rate_pct": error_rate_pct,
        },
        "top_concepts": [{"concept": k, "count": cnt} for k, cnt in concept_counts.most_common(12)],
        "top_templates": [
            {
                **template_meta.get(k, {"template_id": k, "title": k, "category": "Python"}),
                "runs": cnt,
                "count": cnt,
            }
            for k, cnt in template_counts.most_common(10)
        ],
        "error_breakdown": [{"error_type": k, "count": cnt} for k, cnt in error_counts.most_common(8)],
        "batch_activity": batch_activity,
        "student_activity": student_activity[:50],
        "daily_trend": trend,
    }
