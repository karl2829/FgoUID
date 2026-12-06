#!/usr/bin/env python3
"""待强化清单（数据来自 fgo-wiki 机器契约）。

数据源：``<wiki>/data/strengthenings.json``（日服已开强化本、国服尚未开的技能/宝具）。
写入 ``svt_strengthening``，供「待强化」列表与「强化详情」查询。

用法：python3 tools/sync_strengthenings.py [--wiki /path]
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
    src = a.wiki / "data" / "strengthenings.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}\n  先在 wiki 里跑：python3 scripts/gen_strengthenings.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ strengthenings.json schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    items = payload.get("items") or {}
    rows = []
    for sid, v in items.items():
        for p in v.get("pending") or []:
            rows.append((
                str(sid), str(p.get("kind") or ""), int(p.get("num") or 0),
                str(p.get("name_cn") or ""), str(p.get("name_jp") or ""),
                int(p.get("quest_id") or 0),
                str((p.get("before") or {}).get("detail") or ""),
                str((p.get("after") or {}).get("detail") or ""),
                str(v.get("class") or ""), int(v.get("rarity") or 0),
                str(v.get("name_cn") or ""), str(v.get("name_jp") or ""),
                str(p.get("quest_name") or ""), int(p.get("opened_at") or 0),
                str(p.get("opened_date") or ""),
            ))
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS svt_strengthening(
        svt_id TEXT, kind TEXT, num INTEGER, name_cn TEXT, name_jp TEXT,
        quest_id INTEGER, detail_cn TEXT, detail_jp TEXT,
        cls TEXT, rarity INTEGER, svt_name_cn TEXT, svt_name_jp TEXT,
        quest_name TEXT, opened_at INTEGER, opened_date TEXT,
        PRIMARY KEY (svt_id, kind, num))""")
    cols = {r[1] for r in con.execute("PRAGMA table_info(svt_strengthening)")}
    for col, typ in (("quest_name", "TEXT"), ("opened_at", "INTEGER"), ("opened_date", "TEXT")):
        if col not in cols:
            con.execute(f"ALTER TABLE svt_strengthening ADD COLUMN {col} {typ}")
    con.execute("DELETE FROM svt_strengthening")
    con.executemany("INSERT OR REPLACE INTO svt_strengthening VALUES "
                    "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM svt_strengthening").fetchone()[0]
    svts = con.execute("SELECT COUNT(DISTINCT svt_id) FROM svt_strengthening").fetchone()[0]
    print(f"待强化来自 wiki：{n} 条 / {svts} 位从者")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
