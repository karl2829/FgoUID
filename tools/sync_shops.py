#!/usr/bin/env python3
"""把 Atlas 的商店表写进 fgo.db（shop_names），用于识别每月兑换项。"""
from __future__ import annotations

import json
import sqlite3
import urllib.request
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
URL = "https://api.atlasacademy.io/export/CN/nice_shop.json"


def main() -> int:
    req = urllib.request.Request(URL, headers={"User-Agent": "FGOUID/0.1"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = json.load(r)
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS shop_names(id INTEGER PRIMARY KEY, name TEXT, pay_type TEXT)")
    con.execute("DELETE FROM shop_names")
    con.executemany("INSERT OR REPLACE INTO shop_names(id,name,pay_type) VALUES (?,?,?)",
                    [(int(x["id"]), str(x.get("name") or ""), str(x.get("payType") or ""))
                     for x in data if x.get("id")])
    con.commit()
    print("商店写入", con.execute("SELECT COUNT(*) FROM shop_names").fetchone()[0], "条")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
