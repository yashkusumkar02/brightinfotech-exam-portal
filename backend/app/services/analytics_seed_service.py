"""Idempotent curriculum & synthetic dataset seeder for DRISHTI Data Analytics."""

import csv
import io
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.ai.analytics_curriculum import DEFAULT_COURSE_TEMPLATE, SAMPLE_ANALYTICS_DATASETS
from app.models.models import (
    AnalyticsCourse,
    AnalyticsDataset,
    AnalyticsDatasetVersion,
    AnalyticsLesson,
    AnalyticsModule,
    AnalyticsTopic,
)


def inspect_csv_metadata(csv_content: str) -> Dict[str, Any]:
    """Compute column names, inferred types, missing counts, row count, and sample rows cleanly."""
    raw = (csv_content or "").strip()
    if not raw:
        return {"row_count": 0, "column_count": 0, "columns_meta": [], "sample_rows": [], "file_size_bytes": 0}

    reader = list(csv.reader(io.StringIO(raw)))
    if not reader:
        return {"row_count": 0, "column_count": 0, "columns_meta": [], "sample_rows": [], "file_size_bytes": len(raw.encode("utf-8"))}

    headers = [h.strip() or f"col_{idx+1}" for idx, h in enumerate(reader[0])]
    data_rows = reader[1:]
    col_count = len(headers)

    columns_meta: List[Dict[str, Any]] = []
    for col_idx, name in enumerate(headers):
        vals = [row[col_idx].strip() if col_idx < len(row) else "" for row in data_rows]
        missing = sum(1 for v in vals if v == "" or v.lower() in ("na", "nan", "null", "none"))
        non_empty = [v for v in vals if v != "" and v.lower() not in ("na", "nan", "null", "none")]
        inferred = "text"
        if non_empty:
            all_int = True
            all_float = True
            for v in non_empty:
                try:
                    int(v)
                except ValueError:
                    all_int = False
                try:
                    float(v)
                except ValueError:
                    all_float = False
            if all_int:
                inferred = "int64"
            elif all_float:
                inferred = "float64"
        columns_meta.append({"name": name, "dtype": inferred, "missing": missing})

    sample_rows = [
        [row[c] if c < len(row) else "" for c in range(col_count)]
        for row in data_rows[:12]
    ]
    return {
        "row_count": len(data_rows),
        "column_count": col_count,
        "columns_meta": columns_meta,
        "sample_rows": sample_rows,
        "file_size_bytes": len(csv_content.encode("utf-8")),
    }


def seed_default_analytics_curriculum(db: Session) -> None:
    """Seed the Python for Data Analytics roadmap template and 7 sample synthetic CSV datasets idempotently."""
    course = db.query(AnalyticsCourse).filter(AnalyticsCourse.slug == DEFAULT_COURSE_TEMPLATE["slug"]).first()
    if not course:
        course = AnalyticsCourse(
            slug=DEFAULT_COURSE_TEMPLATE["slug"],
            title=DEFAULT_COURSE_TEMPLATE["title"],
            description=DEFAULT_COURSE_TEMPLATE["description"],
            is_published=False,  # Instructor publishes explicitly
            is_archived=False,
        )
        db.add(course)
        db.flush()

        for mod_idx, m_spec in enumerate(DEFAULT_COURSE_TEMPLATE["modules"], start=1):
            mod = AnalyticsModule(
                course_id=course.id,
                slug=m_spec["slug"],
                title=m_spec["title"],
                library=m_spec["library"],
                stage_number=m_spec["stage_number"],
                sort_order=mod_idx,
                description=m_spec["description"],
                is_published=False,  # Template starts locked until admin teaches & publishes
                is_archived=False,
                published_levels=[],
            )
            db.add(mod)
            db.flush()

            topic_sort = 1
            for les_idx, l_spec in enumerate(m_spec.get("lessons", []), start=1):
                les = AnalyticsLesson(
                    module_id=mod.id,
                    slug=l_spec["slug"],
                    title=l_spec["title"],
                    sort_order=les_idx,
                    learning_objectives=l_spec.get("learning_objectives", []),
                    concept_what=l_spec.get("concept_what", ""),
                    concept_why=l_spec.get("concept_why", ""),
                    concept_when=l_spec.get("concept_when", ""),
                    analogy=l_spec.get("analogy", ""),
                    example_code=l_spec.get("example_code", ""),
                    example_expected_output=l_spec.get("example_expected_output", ""),
                    line_explanations=l_spec.get("line_explanations", []),
                    predict_code=l_spec.get("predict_code", ""),
                    predict_options=l_spec.get("predict_options", []),
                    predict_answer=l_spec.get("predict_answer", ""),
                    predict_explanation=l_spec.get("predict_explanation", ""),
                    summary_takeaways=l_spec.get("summary_takeaways", []),
                    common_mistakes=l_spec.get("common_mistakes", []),
                    is_published=False,
                )
                db.add(les)
                db.flush()

                for t_spec in l_spec.get("topics", []):
                    topic = AnalyticsTopic(
                        module_id=mod.id,
                        lesson_id=les.id,
                        name=t_spec["name"],
                        sort_order=topic_sort,
                        status="not_taught",  # Admin explicitly marks Taught before generating/publishing
                        allowed_functions=t_spec.get("allowed_functions", []),
                        allowed_concepts=t_spec.get("allowed_concepts", []),
                        prerequisite_topic_ids=[],
                    )
                    db.add(topic)
                    topic_sort += 1

        db.commit()

    # Seed 7 sample synthetic CSV datasets if missing
    created_ds = False
    for ds_spec in SAMPLE_ANALYTICS_DATASETS:
        existing_ds = db.query(AnalyticsDataset).filter(AnalyticsDataset.slug == ds_spec["slug"]).first()
        if existing_ds:
            continue
        meta = inspect_csv_metadata(ds_spec["csv_content"])
        ds = AnalyticsDataset(
            slug=ds_spec["slug"],
            name=ds_spec["name"],
            filename=ds_spec["filename"],
            category=ds_spec["category"],
            difficulty=ds_spec["difficulty"],
            description=ds_spec["description"],
            row_count=meta["row_count"],
            column_count=meta["column_count"],
            columns_meta=meta["columns_meta"],
            sample_rows=meta["sample_rows"],
            file_size_bytes=meta["file_size_bytes"],
            csv_content=ds_spec["csv_content"],
            is_published=True,
        )
        db.add(ds)
        db.flush()
        db.add(
            AnalyticsDatasetVersion(
                dataset_id=ds.id,
                version_number=1,
                csv_content=ds_spec["csv_content"],
                row_count=meta["row_count"],
            )
        )
        created_ds = True
    if created_ds:
        db.commit()
