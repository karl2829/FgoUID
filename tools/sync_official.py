#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 wiki 的 official_announcements.json 导入 fgo.db（只读数据）。

表：
    official_events(id, kind, title, raw_title, start_at, end_at, detail_url, banner_url, source, built_at)
    official_gacha (id, title, raw_title, start_at, end_at, banner_url, source, built_at)

events 含 kind=event（活动）与 kind=maint（维护）；gacha 为卡池。
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WIKI = Path(os.environ.get("FGO_WIKI", str(Path.home() / "fgo-wiki"))).expanduser()
SRC = WIKI / "data" / "official_announcements.json"
DB = ROOT / "data" / "fgo.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS official_events(
    id TEXT PRIMARY KEY, kind TEXT, title TEXT, raw_title TEXT,
    start_at TEXT, end_at TEXT, detail_url TEXT, banner_url TEXT,
    source TEXT, built_at TEXT);
CREATE TABLE IF NOT EXISTS official_gacha(
    id TEXT PRIMARY KEY, title TEXT, raw_title TEXT,
    start_at TEXT, end_at TEXT, banner_url TEXT, source TEXT, built_at TEXT);
"""


def main() -> int:
    data = {}
    if SRC.exists():
        data = json.loads(SRC.read_text(encoding="utf-8"))
    else:
        print(f"警告：{SRC} 不存在，official_* 置空（先跑 tools/export_official.py）")
    events = data.get("events") or []
    gacha = data.get("gacha") or []
    built = data.get("built_at") or ""
    con = sqlite3.connect(DB)
    try:
        con.executescript(SCHEMA)
        con.execute("DELETE FROM official_events")
        con.execute("DELETE FROM official_gacha")
        for r in events:
            con.execute(
                "INSERT OR REPLACE INTO official_events VALUES (?,?,?,?,?,?,?,?,?,?)",
                (str(r.get("id")), r.get("kind") or "event", r.get("title") or "",
                 r.get("raw_title") or "", r.get("start_at") or "", r.get("end_at") or "",
                 r.get("detail_url") or "", r.get("banner_url") or "",
                 r.get("source") or "official", built))
        for r in gacha:
            con.execute(
                "INSERT OR REPLACE INTO official_gacha VALUES (?,?,?,?,?,?,?,?)",
                (str(r.get("id")), r.get("title") or "", r.get("raw_title") or "",
                 r.get("start_at") or "", r.get("end_at") or "",
                 r.get("banner_url") or "", r.get("source") or "official", built))
        con.commit()
        print(f"official_events={len(events)} official_gacha={len(gacha)} built_at={built}")
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
