from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 与 deploy/postgres-schema.sql 中的列保持一致
TABLE_COLUMNS = {
    "profiles": (
        "id", "name", "email", "phone", "snapshot_json", "created_at", "updated_at",
    ),
    "versions": (
        "id", "profile_key", "profile_name", "session_id", "target_jd", "template",
        "ats_score", "score_json", "files_json", "resume_json", "profile_json", "created_at",
    ),
    "applications": (
        "id", "version_id", "company", "position", "status", "note", "created_at", "updated_at",
    ),
}
TIME_COLUMNS = {"created_at", "updated_at"}
SQLITE_DB = ROOT / "data" / "app.db"
SCHEMA_SQL = ROOT / "deploy" / "postgres-schema.sql"


def _load_psycopg():
    try:
        import psycopg
    except ImportError:
        print("缺少驱动，请先安装：pip install 'psycopg[binary]'")
        raise SystemExit(2)
    return psycopg


def _check(url: str, psycopg) -> None:
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute("select version()")
            print("connected:", (cur.fetchone() or [""])[0][:60])
            cur.execute(
                "select count(*) from information_schema.tables"
                " where table_name in ('profiles','versions','applications')"
            )
            print("tables found:", cur.fetchone()[0])


def _parse_time(value):
    if not value or not isinstance(value, str):
        return value
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _migrate(url: str, psycopg) -> None:
    if not SQLITE_DB.exists():
        print(f"未找到 SQLite 数据库：{SQLITE_DB}")
        raise SystemExit(3)

    src = sqlite3.connect(str(SQLITE_DB))
    src.row_factory = sqlite3.Row
    try:
        existing = {
            row[0] for row in src.execute("select name from sqlite_master where type='table'")
        }
        missing = [name for name in TABLE_COLUMNS if name not in existing]
        if missing:
            print("SQLite 缺少表：" + "、".join(missing))
            raise SystemExit(3)
        rows_by_table = {
            name: src.execute(f"select {', '.join(cols)} from {name}").fetchall()
            for name, cols in TABLE_COLUMNS.items()
        }
    finally:
        src.close()

    if not SCHEMA_SQL.exists():
        print(f"未找到 PostgreSQL 建表脚本：{SCHEMA_SQL}")
        raise SystemExit(3)

    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
            for name, cols in TABLE_COLUMNS.items():
                placeholders = ", ".join(["%s"] * len(cols))
                updates = ", ".join(f"{col}=EXCLUDED.{col}" for col in cols if col != "id")
                insert_sql = (
                    f"insert into {name} ({', '.join(cols)}) values ({placeholders})"
                    f" on conflict (id) do update set {updates}"
                )
                payload = [
                    tuple(
                        _parse_time(row[col]) if col in TIME_COLUMNS else row[col]
                        for col in cols
                    )
                    for row in rows_by_table[name]
                ]
                if payload:
                    cur.executemany(insert_sql, payload)
                print(f"迁移 {name}: {len(payload)} 行")


def main() -> None:
    parser = argparse.ArgumentParser(description="检查 PostgreSQL 连接，或迁移 SQLite 数据")
    parser.add_argument(
        "--migrate",
        action="store_true",
        help="将 data/app.db 的 profiles/versions/applications 迁移到 DATABASE_URL",
    )
    args = parser.parse_args()

    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        print("未设置 DATABASE_URL。示例：export DATABASE_URL=postgresql://user:pass@host:5432/resume")
        raise SystemExit(1)

    psycopg = _load_psycopg()
    if args.migrate:
        _migrate(url, psycopg)
    else:
        _check(url, psycopg)


if __name__ == "__main__":
    main()
