#!/usr/bin/env python3
"""把从者召唤台词从 fgo-wiki 契约灌进 fgo.db（只取文字，不碰音频）。

来源：``fgo-wiki/data/voices.json``（schema_version=1；CN 优先，JP 只补 CN 没有的从者）。
FGOUID 不再直接读取 wiki raw/servants。

用法：python3 tools/sync_voice.py
"""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
SCHEMA_VERSION = 1


def main() -> int:
    src = WIKI / "data" / "voices.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}；先在 fgo-wiki 运行 scripts/gen_db_contracts.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ voices.json schema_version 不是 {SCHEMA_VERSION}")
        return 1
    rows = {str(k): str(v) for k, v in (payload.get("items") or {}).items() if v}

    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS svt_voice(id TEXT PRIMARY KEY, text TEXT)")
    con.execute("DELETE FROM svt_voice")
    con.executemany("INSERT OR REPLACE INTO svt_voice VALUES (?,?)", list(rows.items()))
    con.commit()
    con.close()
    print(f"召唤台词 {len(rows)} 条 → {DB}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
