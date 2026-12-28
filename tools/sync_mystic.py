#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""御主礼装（魔术礼装）入库。

来源：``fgo-wiki/data/mystic_codes.json``（schema_version=1；由 wiki
``scripts/gen_db_contracts.py`` 从 entities/mystic-codes + raw/mystic-codes 生成）。
FGOUID 不再直接读取 wiki MD 或 raw。
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "fgo.db"
SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS mystic_codes(
    id TEXT PRIMARY KEY,
    name TEXT,
    name_jp TEXT,
    lv_max INTEGER,
    detail TEXT,
    icon_url TEXT,
    figure_url TEXT,
    skills TEXT,
    file TEXT
);
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", default=os.environ.get("FGO_WIKI", "~/fgo-wiki"))
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    a = ap.parse_args()
    src = Path(a.wiki) / "data" / "mystic_codes.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}；先在 fgo-wiki 运行 scripts/gen_db_contracts.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ mystic_codes.json schema_version 不是 {SCHEMA_VERSION}")
        return 1
    rows = []
    for mid, r in (payload.get("items") or {}).items():
        skills = r.get("skills") or []
        rows.append((
            str(mid), r.get("name") or "", r.get("name_jp") or "",
            int(r.get("lv_max") or 0), r.get("detail") or "",
            r.get("icon_url") or "", r.get("figure_url") or "",
            json.dumps(skills, ensure_ascii=False) if not isinstance(skills, str) else skills,
            r.get("file") or "",
        ))
    con = sqlite3.connect(a.db)
    try:
        con.executescript(SCHEMA)
        con.execute("DELETE FROM aliases WHERE entity_type = 'mystic'")
        con.execute("DELETE FROM mystic_codes")
        con.executemany("INSERT OR REPLACE INTO mystic_codes VALUES (?,?,?,?,?,?,?,?,?)", rows)
        con.commit()
        size = a.db.stat().st_size
    finally:
        con.close()
    print(f"御主衣服：入库 {len(rows)} 件 → {a.db}；DB {size / 1024 / 1024:.2f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
