#!/usr/bin/env python3
"""把 Atlas 的关卡名写进 fgo.db（通关一览用）。

数据量较大（23MB），只在需要时手动跑：python tools/sync_quests.py
"""
from __future__ import annotations

import json
import sqlite3
import urllib.request
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
URL = "https://api.atlasacademy.io/export/CN/nice_war.json"


def main() -> int:
    print("下载 nice_war…")
    req = urllib.request.Request(URL, headers={"User-Agent": "FGOUID/0.1"})
    with urllib.request.urlopen(req, timeout=300) as r:
        wars = json.load(r)
    print("war 数:", len(wars))

    rows = {}

    def walk(quests, war_name, war_id):
        for q in quests or []:
            qid = q.get("id")
            if not qid:
                continue
            rows[int(qid)] = (str(q.get("name") or ""), str(q.get("type") or ""),
                              str(war_name or ""), int(war_id or 0))

    for w in wars:
        name, wid = w.get("longName") or w.get("name") or "", w.get("id") or 0
        walk(w.get("quests"), name, wid)
        for spot in w.get("spots") or []:
            walk(spot.get("quests"), name, wid)

    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS quest_names("
                "id INTEGER PRIMARY KEY, name TEXT, type TEXT, war TEXT, war_id INTEGER)")
    con.execute("DELETE FROM quest_names")
    con.executemany("INSERT OR REPLACE INTO quest_names(id,name,type,war,war_id) VALUES (?,?,?,?,?)",
                    [(qid, n, t, w, wi) for qid, (n, t, w, wi) in rows.items()])
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM quest_names").fetchone()[0]
    con.close()
    print("写入关卡", n, "条 →", DB)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
