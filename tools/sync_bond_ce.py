#!/usr/bin/env python3
"""羁绊礼装 ↔ 从者映射（数据来自 fgo-wiki 机器契约，不再直连 Atlas）。

数据源：``<wiki>/data/bond_ce.json``（来自 Atlas basic_equip 的 bondEquipOwner）。

用法：python3 tools/sync_bond_ce.py [--wiki /path/to/fgo-wiki]
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
DEFAULT_WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
SCHEMA_VERSION = 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", type=Path, default=DEFAULT_WIKI)
    a = ap.parse_args()
    src = a.wiki / "data" / "bond_ce.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}\n  先在 wiki 里跑：python3 scripts/gen_machine_data.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ bond_ce.json schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    rows = [(str(k), str(v.get("svt_id") or ""), str(v.get("name") or ""))
            for k, v in (payload.get("items") or {}).items()]
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS bond_ce("
                "ce_id TEXT PRIMARY KEY, svt_id TEXT, name TEXT)")
    con.execute("DELETE FROM bond_ce")
    con.executemany("INSERT OR REPLACE INTO bond_ce VALUES (?,?,?)", rows)
    con.execute("CREATE INDEX IF NOT EXISTS idx_bond_svt ON bond_ce(svt_id)")
    con.commit()
    print(f"羁绊礼装映射来自 wiki：{len(rows)} 条")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
