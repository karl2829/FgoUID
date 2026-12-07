#!/usr/bin/env python3
"""从者卡数据（CN/JP 一次同步，来源 fgo-wiki 的单文件机器契约）。

数据源：``<wiki>/data/servant_cards.json``
结构：{schema_version, count, items: {sid: {regions: {CN: model, JP: model}}}}

写入 ``servant_cards`` 两个 region 行（表结构不变，下游查询不用改）。

用法：python3 tools/sync_cards_all.py [--wiki /path] [--check]
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
import zlib
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
DEFAULT_WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
SCHEMA_VERSION = 1
MIN_COUNT = {"CN": 400, "JP": 400}
MANUAL_SERVANTS = {"800100"}   # 手工维护；契约里没有，也不覆盖 DB 里的手工模型


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", type=Path, default=DEFAULT_WIKI)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    src = a.wiki / "data" / "servant_cards.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}\n  先在 wiki 里跑：python3 scripts/gen_servant_cards.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    items = payload.get("items") or {}
    if not items:
        print("✗ servant_cards.json 为空")
        return 1

    now = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    rows = {"CN": [], "JP": []}
    for sid, it in items.items():
        if str(sid) in MANUAL_SERVANTS:
            continue
        for region, model in (it.get("regions") or {}).items():
            if region not in rows or not model:
                continue
            blob = zlib.compress(json.dumps(model, ensure_ascii=False).encode("utf-8"), 9)
            rows[region].append((str(sid), region, blob, now))

    for region, rs in rows.items():
        if len(rs) < MIN_COUNT[region]:
            print(f"✗ {region} 从者卡只有 {len(rs)} 条，低于 {MIN_COUNT[region]}，疑似抓空")
            return 1
    print(f"servant_cards: CN {len(rows['CN'])} / JP {len(rows['JP'])}")
    if a.check:
        return 0

    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS servant_cards("
                "id TEXT NOT NULL, region TEXT NOT NULL DEFAULT 'CN',"
                " data BLOB NOT NULL, built_at TEXT, PRIMARY KEY (id, region))")
    with con:
        marks = ",".join("?" for _ in MANUAL_SERVANTS)
        for region in rows:
            con.execute(f"DELETE FROM servant_cards WHERE region=? AND id NOT IN ({marks})",
                        (region, *sorted(MANUAL_SERVANTS)))
            con.executemany(
                "INSERT OR REPLACE INTO servant_cards VALUES (?,?,?,?)", rows[region])
    print(f"  → {DB} (servant_cards)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
