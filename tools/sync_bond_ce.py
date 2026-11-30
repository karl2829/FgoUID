#!/usr/bin/env python3
"""同步「羁绊礼装 ↔ 从者」映射到 fgo.db。

Atlas 的 basic_equip.json 里每条羁绊礼装带 ``bondEquipOwner``（归属从者的 svtId），
一次请求就能拿全，不需要逐条查 nice/equip。

用法：python3 tools/sync_bond_ce.py
"""
from __future__ import annotations

import json
import sqlite3
import urllib.request
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
URL = "https://api.atlas.chaldea.center/export/CN/basic_equip.json"


def main() -> int:
    req = urllib.request.Request(URL, headers={"User-Agent": "FGOUID-sync"})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = json.loads(r.read().decode("utf-8"))

    rows = []
    for it in data:
        owner = it.get("bondEquipOwner")
        if owner and str(it.get("id", "")).startswith("93"):
            rows.append((str(it["id"]), str(owner), it.get("name") or ""))

    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS bond_ce("
                "ce_id TEXT PRIMARY KEY, svt_id TEXT, name TEXT)")
    con.execute("DELETE FROM bond_ce")
    con.executemany("INSERT OR REPLACE INTO bond_ce VALUES (?,?,?)", rows)
    con.execute("CREATE INDEX IF NOT EXISTS idx_bond_svt ON bond_ce(svt_id)")
    con.commit()
    con.close()
    print(f"已写入 {len(rows)} 条羁绊礼装映射 → {DB}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
