"""Central permission resolver for batch-wise and student-wise Data Analytics access control.

Precedence rules:
1. Inactive student accounts never have access.
2. Explicit individual student restriction (`override_mode == 'restrict'`) overrides batch access -> DENIED.
3. Explicit individual student grant (`override_mode == 'grant'`) grants access even when batch is disabled -> ALLOWED.
4. Otherwise (`override_mode == 'inherit'` or no row), access follows active batch permissions (`AnalyticsBatchAccess.is_enabled`).
All batches default to disabled (`is_enabled=False`, `learning_status='not_started'`) unless explicitly enabled by an admin.
"""

from typing import Any, Dict, List, Optional, Sequence
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.models import (
    AnalyticsBatchAccess,
    AnalyticsStudentAccess,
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
    prefetched_override: Optional[AnalyticsStudentAccess] = None,
    prefetched_batch_access_by_id: Optional[Dict[str, AnalyticsBatchAccess]] = None,
    prefetched_active_batch_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Resolve effective Data Analytics tab visibility & allowed libraries for one student."""
    if not student or not getattr(student, "is_active", False):
        return {
            "has_access": False,
            "access_source": "inactive_student",
            "override_mode": "inherit",
            "learning_status": "not_started",
            "enabled_libraries": [],
            "eligible_batch_ids": [],
            "reason": "Student account is inactive.",
        }

    override = (
        prefetched_override
        if prefetched_override is not None
        else db.query(AnalyticsStudentAccess).filter(AnalyticsStudentAccess.student_id == student.id).first()
    )
    override_mode = (override.override_mode if override else "inherit") or "inherit"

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

    # 1. Explicit restriction overrides any enabled batch
    if override_mode == "restrict":
        return {
            "has_access": False,
            "access_source": "student_restricted",
            "override_mode": "restrict",
            "learning_status": "restricted",
            "enabled_libraries": [],
            "eligible_batch_ids": [],
            "reason": override.reason if override else "Restricted by administrator.",
        }

    # Resolve active enabled batch permissions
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

    # 2. Explicit individual student grant provides access even if batch is disabled
    if override_mode == "grant":
        explicit_libs = normalize_analytics_libraries(override.enabled_libraries if override else [])
        effective_libs = explicit_libs or batch_libs or [m["id"] for m in CORE_ANALYTICS_MODULES]
        return {
            "has_access": True,
            "access_source": "student_granted",
            "override_mode": "grant",
            "learning_status": best_status if enabled_batch_rows else "learning",
            "enabled_libraries": effective_libs,
            "eligible_batch_ids": [b.batch_id for b in enabled_batch_rows],
            "reason": override.reason if override else "Individually granted by administrator.",
        }

    # 3. Standard batch-level access
    if enabled_batch_rows:
        return {
            "has_access": True,
            "access_source": "batch_enabled",
            "override_mode": "inherit",
            "learning_status": best_status,
            "enabled_libraries": batch_libs,
            "eligible_batch_ids": [b.batch_id for b in enabled_batch_rows],
            "reason": None,
        }

    return {
        "has_access": False,
        "access_source": "batch_disabled",
        "override_mode": "inherit",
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
    """Enforce backend 403 rejection whenever student lacks Data Analytics or specific library permission."""
    access = resolve_student_analytics_access(db, student)
    if not access["has_access"]:
        raise HTTPException(
            status_code=403,
            detail="Data Analytics Practice is not enabled for your batch or account.",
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
    """Compute batch-wise & student-override visibility summary for Admin Data Analytics Management."""
    batches = db.query(Batch).order_by(Batch.name.asc()).all()
    students = db.query(Student).filter(Student.is_active.is_(True)).order_by(Student.full_name.asc()).all()
    links = db.query(BatchStudent).all()
    batch_access_rows = {row.batch_id: row for row in db.query(AnalyticsBatchAccess).all()}
    student_overrides = {row.student_id: row for row in db.query(AnalyticsStudentAccess).all()}

    active_batch_ids_all = {b.id for b in batches if b.is_active}
    batch_student_map: Dict[str, List[str]] = {}
    student_batch_ids: Dict[str, List[str]] = {}
    batch_name_map = {b.id: b.name for b in batches}
    for ln in links:
        batch_student_map.setdefault(ln.batch_id, []).append(ln.student_id)
        if ln.batch_id in active_batch_ids_all:
            student_batch_ids.setdefault(ln.student_id, []).append(ln.batch_id)

    effective_by_student: Dict[str, Dict[str, Any]] = {}
    for st in students:
        effective_by_student[st.id] = resolve_student_analytics_access(
            db,
            st,
            prefetched_override=student_overrides.get(st.id),
            prefetched_batch_access_by_id=batch_access_rows,
            prefetched_active_batch_ids=student_batch_ids.get(st.id, []),
        )

    batch_rows = []
    enabled_batches_count = 0
    for b in batches:
        ba = batch_access_rows.get(b.id)
        info = serialize_batch_access_row(b, ba)
        if info["is_enabled"]:
            enabled_batches_count += 1
        member_ids = [sid for sid in batch_student_map.get(b.id, []) if sid in effective_by_student]
        eligible_in_batch = sum(1 for sid in member_ids if effective_by_student[sid]["has_access"])
        restricted_in_batch = sum(
            1 for sid in member_ids if student_overrides.get(sid) and student_overrides[sid].override_mode == "restrict"
        )
        granted_in_batch = sum(
            1 for sid in member_ids if student_overrides.get(sid) and student_overrides[sid].override_mode == "grant"
        )
        batch_rows.append({
            **info,
            "course_name": b.course_name,
            "is_batch_active": b.is_active,
            "total_students": len(member_ids),
            "eligible_students": eligible_in_batch,
            "restricted_students": restricted_in_batch,
            "granted_students": granted_in_batch,
        })

    student_map = {s.id: s for s in students}
    override_rows = []
    granted_total = 0
    restricted_total = 0
    for st in students:
        ov = student_overrides.get(st.id)
        eff = effective_by_student[st.id]
        if ov and ov.override_mode in ("grant", "restrict"):
            if ov.override_mode == "grant":
                granted_total += 1
            else:
                restricted_total += 1
            raw_b_ids = [ln.batch_id for ln in links if ln.student_id == st.id]
            override_rows.append({
                "student_id": st.id,
                "student_code": st.student_code,
                "full_name": st.full_name,
                "username": st.username,
                "batches": [{"id": bid, "name": batch_name_map.get(bid, "")} for bid in raw_b_ids if bid in batch_name_map],
                "override_mode": ov.override_mode,
                "enabled_libraries": normalize_analytics_libraries(ov.enabled_libraries),
                "reason": ov.reason,
                "effective_has_access": eff["has_access"],
                "updated_at": ov.updated_at.isoformat() if ov.updated_at else None,
            })

    total_eligible_students = sum(1 for eff in effective_by_student.values() if eff["has_access"])

    return {
        "summary": {
            "total_batches": len(batches),
            "enabled_batches": enabled_batches_count,
            "not_started_batches": len(batches) - enabled_batches_count,
            "total_eligible_students": total_eligible_students,
            "individually_granted_students": granted_total,
            "individually_restricted_students": restricted_total,
        },
        "available_libraries": CORE_ANALYTICS_MODULES + [{"id": "projects", "label": "Real-World Projects"}],
        "learning_statuses": sorted(VALID_BATCH_LEARNING_STATUSES),
        "batches": batch_rows,
        "student_overrides": override_rows,
    }
