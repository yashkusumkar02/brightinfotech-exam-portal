"""Central permission resolver for direct batch-wise Data Analytics access control.

Rules:
1. Inactive student accounts never have access.
2. Access is controlled directly at the batch level (`AnalyticsBatchAccess`):
   - A student can see Data Analytics Practice if and only if at least one of their active batches has Data Analytics enabled (`is_enabled=True`).
   - Allowed libraries are the union of `enabled_libraries` across the student's enabled active batches.
3. All existing and newly created batches default to disabled (`is_enabled=False`, `learning_status='not_started'`) until explicitly enabled by an admin.
"""

from typing import Any, Dict, List, Optional, Sequence
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.models import (
    AnalyticsBatchAccess,
    Batch,
    BatchStudent,
    Student,
)

CORE_ANALYTICS_MODULES = [
    {"id": "python_foundation", "label": "Python Foundation"},
    {"id": "numpy", "label": "NumPy"},
    {"id": "pandas", "label": "Pandas"},
    {"id": "matplotlib", "label": "Matplotlib"},
    {"id": "seaborn", "label": "Seaborn"},
]
VALID_ANALYTICS_LIBRARY_IDS = {
    "python_foundation",
    "numpy",
    "pandas",
    "matplotlib",
    "seaborn",
    "projects",
}
LIBRARY_ORDER = [
    "python_foundation",
    "numpy",
    "pandas",
    "matplotlib",
    "seaborn",
    "projects",
]
VALID_BATCH_LEARNING_STATUSES = {
    "not_started",
    "learning",
    "practicing",
    "completed",
    "paused",
}
_STATUS_RANK = {
    "learning": 5,
    "practicing": 4,
    "completed": 3,
    "paused": 2,
    "not_started": 1,
}


def normalize_analytics_libraries(libs: Optional[Sequence[str]]) -> List[str]:
    """Return canonical deduplicated library IDs preserving curriculum stage order."""
    raw = {str(x).strip().lower() for x in (libs or []) if x}
    valid = raw.intersection(VALID_ANALYTICS_LIBRARY_IDS)
    return [lib for lib in LIBRARY_ORDER if lib in valid]


def normalize_learning_status(status_val: Optional[str], *, is_enabled: bool) -> str:
    """Normalize batch learning status while keeping disabled batches cleanly at not_started/paused."""
    clean = (status_val or "").strip().lower()
    if clean in VALID_BATCH_LEARNING_STATUSES:
        if not is_enabled and clean in ("learning", "practicing"):
            return "not_started"
        if is_enabled and clean == "not_started":
            return "learning"
        return clean
    return "learning" if is_enabled else "not_started"


def serialize_batch_access_row(batch: Batch, row: Optional[AnalyticsBatchAccess]) -> Dict[str, Any]:
    """Serialize batch-level Data Analytics access with safe disabled defaults when unconfigured."""
    if row is None:
        return {
            "batch_id": batch.id,
            "batch_name": batch.name,
            "is_enabled": False,
            "learning_status": "not_started",
            "enabled_libraries": [],
            "updated_at": None,
        }
    return {
        "batch_id": batch.id,
        "batch_name": batch.name,
        "is_enabled": bool(row.is_enabled),
        "learning_status": row.learning_status or ("learning" if row.is_enabled else "not_started"),
        "enabled_libraries": normalize_analytics_libraries(row.enabled_libraries if row.is_enabled else []),
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def resolve_student_analytics_access(
    db: Session,
    student: Optional[Student],
    *,
    prefetched_batch_access_by_id: Optional[Dict[str, AnalyticsBatchAccess]] = None,
    prefetched_active_batch_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Resolve effective Data Analytics tab visibility & allowed libraries directly from active batch permissions."""
    if not student or not getattr(student, "is_active", False):
        return {
            "has_access": False,
            "access_source": "inactive_student",
            "learning_status": "not_started",
            "enabled_libraries": [],
            "eligible_batch_ids": [],
            "reason": "Student account is inactive.",
        }

    if prefetched_active_batch_ids is not None:
        active_batch_ids = list(prefetched_active_batch_ids)
    else:
        rows = (
            db.query(BatchStudent.batch_id)
            .join(Batch, Batch.id == BatchStudent.batch_id)
            .filter(BatchStudent.student_id == student.id, Batch.is_active.is_(True))
            .all()
        )
        active_batch_ids = [r[0] for r in rows]

    enabled_batch_rows: List[AnalyticsBatchAccess] = []
    if active_batch_ids:
        if prefetched_batch_access_by_id is not None:
            for bid in active_batch_ids:
                row = prefetched_batch_access_by_id.get(bid)
                if row and row.is_enabled:
                    enabled_batch_rows.append(row)
        else:
            enabled_batch_rows = (
                db.query(AnalyticsBatchAccess)
                .filter(AnalyticsBatchAccess.batch_id.in_(active_batch_ids), AnalyticsBatchAccess.is_enabled.is_(True))
                .all()
            )

    batch_libs_set = set()
    best_status = "not_started"
    for b_row in enabled_batch_rows:
        for lib in normalize_analytics_libraries(b_row.enabled_libraries):
            batch_libs_set.add(lib)
        st = b_row.learning_status or "learning"
        if _STATUS_RANK.get(st, 0) > _STATUS_RANK.get(best_status, 0):
            best_status = st

    batch_libs = [lib for lib in LIBRARY_ORDER if lib in batch_libs_set]

    if enabled_batch_rows:
        return {
            "has_access": True,
            "access_source": "batch_enabled",
            "learning_status": best_status,
            "enabled_libraries": batch_libs,
            "eligible_batch_ids": [b.batch_id for b in enabled_batch_rows],
            "reason": None,
        }

    return {
        "has_access": False,
        "access_source": "batch_disabled",
        "learning_status": "not_started",
        "enabled_libraries": [],
        "eligible_batch_ids": [],
        "reason": "Data Analytics learning is not enabled for your batch.",
    }


def require_student_analytics_access(
    db: Session,
    student: Student,
    *,
    library: Optional[str] = None,
) -> Dict[str, Any]:
    """Enforce backend 403 rejection whenever student's batches lack Data Analytics or specific library permission."""
    access = resolve_student_analytics_access(db, student)
    if not access["has_access"]:
        raise HTTPException(
            status_code=403,
            detail="Data Analytics Practice is not enabled for your batch.",
        )
    if library:
        clean_lib = library.strip().lower()
        allowed_set = set(access.get("enabled_libraries") or [])
        if clean_lib not in allowed_set:
            raise HTTPException(
                status_code=403,
                detail=f"The '{library}' module is not enabled for your batch yet.",
            )
    return access


def build_admin_analytics_access_report(db: Session) -> Dict[str, Any]:
    """Compute batch-wise Data Analytics visibility summary for Admin Management."""
    batches = db.query(Batch).order_by(Batch.name.asc()).all()
    active_students = db.query(Student).filter(Student.is_active.is_(True)).all()
    active_student_ids = {s.id for s in active_students}
    links = db.query(BatchStudent).all()
    batch_access_rows = {row.batch_id: row for row in db.query(AnalyticsBatchAccess).all()}

    active_batch_ids_all = {b.id for b in batches if b.is_active}
    batch_student_map: Dict[str, List[str]] = {}
    student_batch_ids: Dict[str, List[str]] = {}
    for ln in links:
        if ln.student_id not in active_student_ids:
            continue
        batch_student_map.setdefault(ln.batch_id, []).append(ln.student_id)
        if ln.batch_id in active_batch_ids_all:
            student_batch_ids.setdefault(ln.student_id, []).append(ln.batch_id)

    effective_by_student: Dict[str, Dict[str, Any]] = {
        st.id: resolve_student_analytics_access(
            db,
            st,
            prefetched_batch_access_by_id=batch_access_rows,
            prefetched_active_batch_ids=student_batch_ids.get(st.id, []),
        )
        for st in active_students
    }

    batch_rows = []
    enabled_batches_count = 0
    for b in batches:
        ba = batch_access_rows.get(b.id)
        info = serialize_batch_access_row(b, ba)
        if info["is_enabled"]:
            enabled_batches_count += 1
        member_ids = batch_student_map.get(b.id, [])
        eligible_in_batch = sum(1 for sid in member_ids if effective_by_student.get(sid, {}).get("has_access"))
        batch_rows.append({
            **info,
            "course_name": b.course_name,
            "is_batch_active": b.is_active,
            "total_students": len(member_ids),
            "eligible_students": eligible_in_batch,
        })

    total_eligible_students = sum(1 for eff in effective_by_student.values() if eff["has_access"])

    return {
        "summary": {
            "total_batches": len(batches),
            "enabled_batches": enabled_batches_count,
            "not_started_batches": len(batches) - enabled_batches_count,
            "total_eligible_students": total_eligible_students,
        },
        "available_libraries": CORE_ANALYTICS_MODULES + [{"id": "projects", "label": "Real-World Projects"}],
        "learning_statuses": sorted(VALID_BATCH_LEARNING_STATUSES),
        "batches": batch_rows,
    }
