#!/usr/bin/env python3
"""图鉴编号 ↔ 内部 svtId（数据来自 fgo-wiki 的机器契约，不再直连 Atlas）。

数据源：``<wiki>/data/servant_cno.json``（由 wiki 的 ``scripts/gen_machine_data.py`` 生成，
来自 raw 从者的 ``collectionNo``，CN+JP 合并）。

用法：python3 tools/sync_servant_cno.py [--wiki /path/to/fgo-wiki]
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
    src = a.wiki / "data" / "servant_cno.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}\n  先在 wiki 里跑：python3 scripts/gen_machine_data.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ servant_cno.json schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    rows = [(int(k), int(v)) for k, v in (payload.get("items") or {}).items()
            if str(k).isdigit() and str(v).lstrip("-").isdigit()]
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS servant_cno(id INTEGER PRIMARY KEY, cno INTEGER)")
    con.executemany("INSERT OR REPLACE INTO servant_cno VALUES (?,?)", rows)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM servant_cno").fetchone()[0]
    print(f"图鉴编号来自 wiki：{len(rows)} 条（表内 {n} 条）")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
