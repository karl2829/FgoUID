#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""礼装（概念礼装）补充数据：卡面图、未破/满破效果、ATK/HP、图鉴编号、解说。

来源：``fgo-wiki/data/ce_details.json``（schema_version=1；由 wiki
``scripts/gen_db_contracts.py`` 从 raw/craft-essences + entities + acquisition 生成）。
FGOUID 不再直接读取 wiki raw/craft-essences 或 entities/craft-essences。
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
CREATE TABLE IF NOT EXISTS ce_details(
    id TEXT PRIMARY KEY,
    collection_no INTEGER,
    name_jp TEXT,
    art_url TEXT,
    icon_url TEXT,
    atk_base INTEGER, atk_max INTEGER,
    hp_base INTEGER, hp_max INTEGER,
    lv_max INTEGER,
    effects TEXT,
    acquisition TEXT,
    lore TEXT
);
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", default=os.environ.get("FGO_WIKI", "~/fgo-wiki"))
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    a = ap.parse_args()
    src = Path(a.wiki) / "data" / "ce_details.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}；先在 fgo-wiki 运行 scripts/gen_db_contracts.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ ce_details.json schema_version 不是 {SCHEMA_VERSION}")
        return 1
    rows = []
    for cid, r in (payload.get("items") or {}).items():
        effects = r.get("effects") or []
        rows.append((
            str(cid), r.get("collection_no"), r.get("name_jp") or "",
            r.get("art_url") or "", r.get("icon_url") or "",
            int(r.get("atk_base") or 0), int(r.get("atk_max") or 0),
            int(r.get("hp_base") or 0), int(r.get("hp_max") or 0),
            int(r.get("lv_max") or 0),
            json.dumps(effects, ensure_ascii=False) if not isinstance(effects, str) else effects,
            r.get("acquisition") or "", r.get("lore") or "",
        ))
    con = sqlite3.connect(a.db)
    try:
        con.execute("DROP TABLE IF EXISTS ce_details")
        con.executescript(SCHEMA)
        con.executemany(
            "INSERT OR REPLACE INTO ce_details (id, collection_no, name_jp, art_url, icon_url,"
            " atk_base, atk_max, hp_base, hp_max, lv_max, effects, acquisition, lore)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        con.commit()
        size = a.db.stat().st_size
    finally:
        con.close()
    print(f"礼装补充：契约 {len(rows)} 条 → {a.db}；DB {size / 1024 / 1024:.2f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
