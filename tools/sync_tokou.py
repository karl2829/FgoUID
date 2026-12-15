#!/usr/bin/env python3
"""特攻从者 / 目标同步（只读 fgo-wiki 的 data/tokou.json）。"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "fgo.db"
DEFAULT_WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
SCHEMA_VERSION = 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", type=Path, default=DEFAULT_WIKI)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    src = a.wiki / "data" / "tokou.json"
    try:
        payload = json.loads(src.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"✗ 读取 tokou.json 失败：{e}")
        return 1
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    items = payload.get("items") or {}
    targets = payload.get("targets") or {}
    if not items:
        print("✗ tokou.json 为空")
        return 1
    if a.check:
        print(f"tokou: {len(items)} 位从者 / {len(targets)} 个目标")
        return 0
    now = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    item_rows = []
    for sid, it in sorted(items.items(), key=lambda kv: (
            int(kv[1].get("collection_no") or 0) if isinstance(kv[1], dict) else 0,
            str(kv[0]))):
        if not isinstance(it, dict):
            continue
        item_rows.append((
            str(it.get("id") or sid), int(it.get("collection_no") or 0),
            str(it.get("name") or ""), str(it.get("class") or ""),
            json.dumps(it, ensure_ascii=False), now,
        ))
    target_rows = []
    for key, t in targets.items():
        if not isinstance(t, dict):
            continue
        target_rows.append((
            str(t.get("key") or key), str(t.get("name") or ""),
            str(t.get("kind") or ""), int(t.get("count") or 0),
            json.dumps(t, ensure_ascii=False), now,
        ))
    con = sqlite3.connect(DB)
    con.executescript("""
    DROP TABLE IF EXISTS tokou_entities;
    DROP TABLE IF EXISTS tokou_targets;
    CREATE TABLE tokou_entities(
        id TEXT PRIMARY KEY, collection_no INTEGER, name TEXT, class TEXT,
        data TEXT, built_at TEXT);
    CREATE TABLE tokou_targets(
        key TEXT PRIMARY KEY, name TEXT, kind TEXT, count INTEGER,
        data TEXT, built_at TEXT);
    """)
    con.executemany(
        "INSERT OR REPLACE INTO tokou_entities VALUES (?,?,?,?,?,?)", item_rows)
    con.executemany(
        "INSERT OR REPLACE INTO tokou_targets VALUES (?,?,?,?,?,?)", target_rows)
    con.commit()
    con.close()
    print(f"tokou: {len(item_rows)} 位从者 / {len(target_rows)} 个目标 → {DB}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
