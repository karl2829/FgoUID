#!/usr/bin/env python3
"""补全 servant_cno（图鉴编号 ↔ 内部 svtId）。

原来只有国服 458 条，日服独有的从者（约 487 个 id）没有映射，
导致羁绊加成礼装的达标名单里日服从者按不了图鉴编号 → 头像取不到。

用法：python3 tools/sync_servant_cno.py
"""
from __future__ import annotations

import json
import sqlite3
import urllib.request
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
URL = "https://api.atlas.chaldea.center/export/{}/basic_servant.json"


def fetch(region: str) -> list[dict]:
    req = urllib.request.Request(URL.format(region), headers={"User-Agent": "FGOUID-sync"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8"))


def main() -> int:
    rows = []
    for region in ("CN", "JP"):
        for s in fetch(region):
            cno = s.get("collectionNo")
            if cno:
                rows.append((int(s["id"]), int(cno)))
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS servant_cno(id INTEGER PRIMARY KEY, cno INTEGER)")
    con.executemany("INSERT OR REPLACE INTO servant_cno VALUES (?,?)", rows)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM servant_cno").fetchone()[0]
    con.close()
    print(f"servant_cno 已补到 {n} 条 → {DB}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
