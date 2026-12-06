#!/usr/bin/env python3
"""礼装名（数据来自 fgo-wiki 的机器契约，不再直连 Atlas）。

数据源：``<wiki>/data/ce_names.json``（由 wiki 的 ``scripts/gen_machine_data.py`` 生成，
来自 raw/craft-essences，含 1~2★）。

用法：python3 tools/sync_ce_names.py [--wiki /path/to/fgo-wiki]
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
    src = a.wiki / "data" / "ce_names.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}\n  先在 wiki 里跑：python3 scripts/gen_machine_data.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ ce_names.json schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    rows = [(int(k), str(v)) for k, v in (payload.get("items") or {}).items()
            if str(k).isdigit() and v]
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS ce_names(id INTEGER PRIMARY KEY, name TEXT)")
    con.execute("DELETE FROM ce_names")
    con.executemany("INSERT OR REPLACE INTO ce_names(id,name) VALUES (?,?)", rows)
    con.commit()
    print(f"礼装名来自 wiki：{len(rows)} 条")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
