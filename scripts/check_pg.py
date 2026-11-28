from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

url = os.environ.get("DATABASE_URL", "").strip()
if not url:
    print("未设置 DATABASE_URL。示例：export DATABASE_URL=postgresql://user:pass@host:5432/resume")
    raise SystemExit(1)

try:
    import psycopg
except ImportError:
    print("缺少驱动，请先安装：pip install 'psycopg[binary]'")
    raise SystemExit(2)

with psycopg.connect(url) as conn:
    with conn.cursor() as cur:
        cur.execute("select version()")
        print("connected:", (cur.fetchone() or [""])[0][:60])
        cur.execute(
            "select count(*) from information_schema.tables"
            " where table_name in ('profiles','versions','applications')"
        )
        print("tables found:", cur.fetchone()[0])