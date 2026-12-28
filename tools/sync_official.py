#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 wiki 的 official_announcements.json 导入 fgo.db（只读数据）。

官网公告的抓取/清洗/写入在 fgo-wiki（scripts/fetch_official_announcements.py）；
FGOUID 构建期只读 wiki 产物，并校验 schema_version=1；缺失或坏契约直接失败（不置空旧表）。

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


SCHEMA_VERSION = 1


def main() -> int:
    if not SRC.exists():
        print(f"✗ 缺少 wiki 契约：{SRC}（先跑 fgo-wiki scripts/sync_all.py）")
        return 1
    try:
        data = json.loads(SRC.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"✗ wiki 契约读取失败：{SRC}（{e}）")
        return 1
    if not isinstance(data, dict):
        print(f"✗ wiki 契约格式异常：{SRC}")
        return 1
    if data.get("schema_version") != SCHEMA_VERSION:
        print(f"✗ official_announcements.json schema_version="
              f"{data.get('schema_version')!r}，期望 {SCHEMA_VERSION}")
        return 1
    events = data.get("events") or []
    gacha = data.get("gacha") or []
    incur = 0
    for r in events:
        if (r.get("kind") or "") not in ("event", "maint") or not r.get("id"):
            incur += 1
    for r in gacha:
        if not r.get("id"):
            incur += 1
    if incur:
        print(f"✗ official_announcements.json 有 {incur} 条缺少 id/kind 非法")
        return 1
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
