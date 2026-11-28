#!/usr/bin/env python3
"""把 Atlas 的礼装名写进 fgo.db（ce_names），补 wiki 未收录的礼装。"""
from __future__ import annotations

import json
import sqlite3
import urllib.request
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
URL = "https://api.atlasacademy.io/export/CN/nice_equip.json"


def main() -> int:
    print("下载 nice_equip…")
    req = urllib.request.Request(URL, headers={"User-Agent": "FGOUID/0.1"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = json.load(r)
    rows = [(int(x["id"]), str(x.get("name") or "")) for x in data if x.get("id")]
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS ce_names(id INTEGER PRIMARY KEY, name TEXT)")
    con.execute("DELETE FROM ce_names")
    con.executemany("INSERT OR REPLACE INTO ce_names(id,name) VALUES (?,?)", rows)
    con.commit()
    print("礼装名写入", con.execute("SELECT COUNT(*) FROM ce_names").fetchone()[0], "条")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
