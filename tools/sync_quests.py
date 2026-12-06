#!/usr/bin/env python3
"""关卡名（数据来自 fgo-wiki 机器契约，不再直连 Atlas）。

数据源：``<wiki>/data/quests.json``（来自 Atlas nice_war）。

用法：python3 tools/sync_quests.py [--wiki /path/to/fgo-wiki]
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
    src = a.wiki / "data" / "quests.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}\n  先在 wiki 里跑：python3 scripts/gen_machine_data.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ quests.json schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    rows = [(int(k), str(v.get("name") or ""), str(v.get("type") or ""),
             str(v.get("war") or ""), int(v.get("war_id") or 0))
            for k, v in (payload.get("items") or {}).items()]
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS quest_names("
                "id INTEGER PRIMARY KEY, name TEXT, type TEXT, war TEXT, war_id INTEGER)")
    con.execute("DELETE FROM quest_names")
    con.executemany("INSERT OR REPLACE INTO quest_names(id,name,type,war,war_id)"
                    " VALUES (?,?,?,?,?)", rows)
    con.commit()
    print(f"关卡名来自 wiki：{len(rows)} 条")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
