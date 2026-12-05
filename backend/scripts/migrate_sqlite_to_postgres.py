"""Idempotent data migration script: Local SQLite -> Supabase PostgreSQL.

Preserves all admins, settings, AI provider configurations, students, batches,
exams, question bank items, pre-generated papers, access codes, attempts,
answers, coding evaluations, monitoring events, and result reports.

Usage:
    python scripts/migrate_sqlite_to_postgres.py --sqlite-path ./brightinfotech_local.db --postgres-url "postgresql+psycopg://..."
    python scripts/migrate_sqlite_to_postgres.py --dry-run
"""

import argparse
from datetime import date, datetime, time, timezone
import json
import os
import sqlite3
import sys
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, JSON, Time, create_engine, inspect, text

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import get_settings
from app.core.database import Base, _create_engine_from_url
from app.models import models  # noqa: F401


def _normalize_pg_url(url: str) -> str:
    clean = url.strip()
    if clean.startswith("postgres://"):
        return "postgresql+psycopg://" + clean[len("postgres://"):]
    if clean.startswith("postgresql://"):
        return "postgresql+psycopg://" + clean[len("postgresql://"):]
    return clean


def _coerce_value(val: Any, sa_type: Any) -> Any:
    if val is None:
        return None
    if isinstance(sa_type, Boolean):
        return bool(val) if not isinstance(val, str) else val.lower() in ("1", "true", "yes")
    if isinstance(sa_type, JSON):
        if isinstance(val, (dict, list)):
            return val
        if isinstance(val, str):
            s = val.strip()
            if not s:
                return []
            return json.loads(s)
        return val
    if isinstance(sa_type, DateTime):
        if isinstance(val, datetime):
            return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
        if isinstance(val, str):
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    if isinstance(sa_type, Date) and not isinstance(sa_type, DateTime):
        if isinstance(val, str):
            return date.fromisoformat(val[:10])
    if isinstance(sa_type, Time):
        if isinstance(val, str):
            return time.fromisoformat(val)
    return val


def migrate_sqlite_to_postgres(
    sqlite_path: str,
    postgres_url: str,
    *,
    dry_run: bool = False,
) -> dict[str, dict[str, int]]:
    if not os.path.exists(sqlite_path):
        raise FileNotFoundError(f"SQLite database not found at: {sqlite_path}")

    pg_url = _normalize_pg_url(postgres_url)
    if pg_url.startswith("sqlite"):
        raise ValueError("Target URL must be a PostgreSQL connection string, not SQLite.")

    src = sqlite3.connect(sqlite_path)
    src.row_factory = sqlite3.Row
    pg_engine = None
    pg_inspector = None
    existing_pg_tables: set[str] = set()
    if not dry_run:
        pg_engine = _create_engine_from_url(pg_url, pool_size=2, max_overflow=2)
        Base.metadata.create_all(bind=pg_engine)
        pg_inspector = inspect(pg_engine)
        existing_pg_tables = set(pg_inspector.get_table_names())
    src_tables = {
        r[0]
        for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }

    summary: dict[str, dict[str, int]] = {}
    try:
        # Base.metadata.sorted_tables respects foreign-key dependency order automatically
        for table in Base.metadata.sorted_tables:
            tname = table.name
            if tname not in src_tables:
                continue
            rows = src.execute(f'SELECT * FROM "{tname}"').fetchall()
            if not rows:
                summary[tname] = {"source": 0, "inserted": 0, "skipped": 0}
                continue

            if dry_run or pg_engine is None or pg_inspector is None:
                summary[tname] = {"source": len(rows), "inserted": len(rows), "skipped": 0}
                continue

            if tname not in existing_pg_tables:
                summary[tname] = {"source": len(rows), "inserted": 0, "skipped": len(rows)}
                continue

            pg_cols = {c["name"] for c in pg_inspector.get_columns(tname)}
            model_cols = {c.name: c.type for c in table.columns if c.name in pg_cols}
            pk_cols = [c.name for c in table.primary_key.columns]

            existing_pks: set[tuple] = set()
            if pk_cols:
                pk_select = ", ".join(f'"{c}"' for c in pk_cols)
                with pg_engine.connect() as conn:
                    for pk_row in conn.execute(text(f'SELECT {pk_select} FROM "{tname}"')).fetchall():
                        existing_pks.add(tuple(pk_row))

            to_insert: list[dict[str, Any]] = []
            skipped = 0
            for raw_row in rows:
                row_dict = dict(raw_row)
                if pk_cols:
                    pk_key = tuple(row_dict.get(c) for c in pk_cols)
                    if pk_key in existing_pks:
                        skipped += 1
                        continue
                clean_row = {}
                for col_name, sa_type in model_cols.items():
                    if col_name in row_dict:
                        clean_row[col_name] = _coerce_value(row_dict[col_name], sa_type)
                to_insert.append(clean_row)

            if to_insert:
                with pg_engine.begin() as conn:
                    conn.execute(table.insert(), to_insert)

            summary[tname] = {"source": len(rows), "inserted": len(to_insert), "skipped": skipped}
    finally:
        src.close()
        if pg_engine is not None:
            pg_engine.dispose()

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate BrightInfoTech SQLite data to Supabase PostgreSQL.")
    parser.add_argument("--sqlite-path", default="./brightinfotech_local.db", help="Path to source SQLite DB file.")
    parser.add_argument("--postgres-url", default=None, help="Target Supabase PostgreSQL URL (defaults to DATABASE_URL env).")
    parser.add_argument("--dry-run", action="store_true", help="Inspect source rows without writing to PostgreSQL.")
    args = parser.parse_args()

    pg_url = args.postgres_url or get_settings().normalized_database_url
    if not pg_url or pg_url.startswith("sqlite"):
        raise SystemExit("ERROR: Provide --postgres-url or set DATABASE_URL to your Supabase PostgreSQL URI.")

    result = migrate_sqlite_to_postgres(args.sqlite_path, pg_url, dry_run=args.dry_run)
    print("Migration Summary:" + (" [DRY RUN]" if args.dry_run else ""))
    for tbl, counts in result.items():
        if counts["source"] > 0 or counts["inserted"] > 0:
            print(f"  {tbl:32s} source={counts['source']:4d} inserted={counts['inserted']:4d} skipped={counts['skipped']:4d}")


if __name__ == "__main__":
    main()
