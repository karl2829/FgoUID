#!/usr/bin/env python3
"""日服从者卡模型（数据来自 fgo-wiki 机器契约）。

数据源：``<wiki>/data/servant_cards_jp.json``（card-render 按日服 MD 解析的模型）。
写入 ``servant_cards(region='JP')``，供「数据区服=日服」时查询。

用法：python3 tools/sync_cards_jp.py [--wiki /path]
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
import zlib
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
DEFAULT_WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
SCHEMA_VERSION = 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", type=Path, default=DEFAULT_WIKI)
    a = ap.parse_args()
    src = a.wiki / "data" / "servant_cards_jp.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}\n  先在 wiki 里跑：python3 scripts/gen_cards_jp.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ servant_cards_jp.json schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    items = payload.get("items") or {}
    if not items:
        print("✗ 日服卡模型为空")
        return 1
    now = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    rows = []
    for sid, model in items.items():
        blob = zlib.compress(json.dumps(model, ensure_ascii=False).encode("utf-8"), 9)
        rows.append((str(sid), "JP", blob, now))
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS servant_cards("
                "id TEXT NOT NULL, region TEXT NOT NULL DEFAULT 'CN',"
                " data BLOB NOT NULL, built_at TEXT, PRIMARY KEY (id, region))")
    con.execute("DELETE FROM servant_cards WHERE region='JP'")
    # 只保留 servants 里仍存在的 JP 从者（cno=0 占位/删除的从者不留卡）
    con.executemany("INSERT OR REPLACE INTO servant_cards (id, region, data, built_at)"
                    " VALUES (?,?,?,?)", rows)
    con.execute("DELETE FROM servant_cards WHERE region='JP'"
                " AND id NOT IN (SELECT id FROM servants WHERE region='JP')")
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM servant_cards WHERE region='JP'").fetchone()[0]
    print(f"日服从者卡来自 wiki：{n} 条")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
