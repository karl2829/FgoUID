#!/usr/bin/env python3
"""游戏 gachaId → 卡池名/UP/可获得从者（数据来自 fgo-wiki 机器契约，不再直连 Atlas）。

数据源：``<wiki>/data/gacha_ids.json``（来自 Atlas nice_gacha，CN）。

用法：python3 tools/sync_gacha_ids.py [--wiki /path/to/fgo-wiki]
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
DEFAULT_WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
SCHEMA_VERSION = 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", type=Path, default=DEFAULT_WIKI)
    a = ap.parse_args()
    src = a.wiki / "data" / "gacha_ids.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}\n  先在 wiki 里跑：python3 scripts/gen_machine_data.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ gacha_ids.json schema 版本不匹配：{payload.get('schema_version')}")
        return 1

    rows = []
    now = int(time.time())
    for gid, g in (payload.get("items") or {}).items():
        try:
            opened = int(g.get("opened_at") or 0)
            closed = int(g.get("closed_at") or 0)
            # 常驻/剧情池在 Atlas 里可能用「2030-07-30」当占位（开=关），不是真实开池
            if opened > now + 30 * 86400 and abs(opened - closed) <= 86400:
                opened = closed = 0
            rows.append((int(gid), str(g.get("name") or ""), str(g.get("type") or ""),
                         opened, closed,
                         json.dumps(g.get("featured") or [], ensure_ascii=False),
                         json.dumps(g.get("available") or [], ensure_ascii=False), "CN"))
        except (TypeError, ValueError):
            continue
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS gacha_names(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, gacha_type TEXT,
        started_at INTEGER, ended_at INTEGER, featured TEXT, available TEXT)""")
    cols = {r[1] for r in con.execute("PRAGMA table_info(gacha_names)")}
    if "region" not in cols:
        con.execute("ALTER TABLE gacha_names ADD COLUMN region TEXT DEFAULT 'CN'")
    if "available" not in cols:
        con.execute("ALTER TABLE gacha_names ADD COLUMN available TEXT DEFAULT '[]'")
    con.execute("DELETE FROM gacha_names")          # 只保留国服口径，整表以 wiki 产物为准
    con.executemany("INSERT OR REPLACE INTO gacha_names"
                    "(id,name,gacha_type,started_at,ended_at,featured,available,region)"
                    " VALUES (?,?,?,?,?,?,?,?)", rows)
    con.commit()
    print(f"卡池映射来自 wiki：{len(rows)} 条")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
