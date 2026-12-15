#!/usr/bin/env python3
"""特性索引 / 成员同步（只读 fgo-wiki 的 data/traits.json）。"""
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
    src = a.wiki / "data" / "traits.json"
    try:
        payload = json.loads(src.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"✗ 读取 traits.json 失败：{e}")
        return 1
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    items = payload.get("items") or {}
    if not items:
        print("✗ traits.json 为空")
        return 1
    if a.check:
        print(f"traits: {len(items)} 条")
        return 0
    now = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    rows = []
    for idx, (key, it) in enumerate(items.items()):
        if not isinstance(it, dict):
            continue
        rows.append((
            str(it.get("key") or key), idx, str(it.get("name") or ""),
            json.dumps(it.get("aliases") or [], ensure_ascii=False),
            str(it.get("kind") or ""), int(it.get("count") or 0),
            int(it.get("jp_only") or 0),
            json.dumps(it, ensure_ascii=False), now,
        ))
    con = sqlite3.connect(DB)
    con.executescript("""
    DROP TABLE IF EXISTS trait_entities;
    DROP TABLE IF EXISTS trait_meta;
    CREATE TABLE trait_entities(
        key TEXT PRIMARY KEY, ord INTEGER, name TEXT, aliases TEXT, kind TEXT,
        count INTEGER, jp_only INTEGER, data TEXT, built_at TEXT);
    CREATE TABLE trait_meta(key TEXT PRIMARY KEY, value TEXT);
    """)
    con.executemany(
        "INSERT OR REPLACE INTO trait_entities VALUES (?,?,?,?,?,?,?,?,?)", rows)
    meta = {
        "counts": payload.get("counts") or {},
        "generated_at": payload.get("generated_at") or "",
    }
    con.executemany(
        "INSERT OR REPLACE INTO trait_meta VALUES (?,?)",
        [(k, json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v)
         for k, v in meta.items()])
    con.commit()
    con.close()
    print(f"traits: {len(rows)} 条 → {DB}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
