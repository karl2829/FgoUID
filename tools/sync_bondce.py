#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 fgo-wiki 的「从者-羁绊加成礼装」反查契约固化成 card/bondce.json。

数据源：``fgo-wiki/data/bondce.json``（schema_version=1；由 wiki
``scripts/gen_db_contracts.py`` 从 entities/bond-ce 生成）。
FGOUID 不再 import wiki card-render/cardkit/bondce.py。
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
OUT = ROOT / "card" / "bondce.json"
SCHEMA_VERSION = 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=ROOT / "data" / "fgo.db")
    ap.add_argument("--wiki", type=Path, default=DEFAULT_WIKI)
    ap.add_argument("-o", "--out", type=Path, default=OUT)
    a = ap.parse_args()

    src = a.wiki / "data" / "bondce.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}；先在 fgo-wiki 运行 scripts/gen_db_contracts.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ bondce.json schema_version 不是 {SCHEMA_VERSION}")
        return 1
    items = {str(k): v for k, v in (payload.get("items") or {}).items() if v}

    # 与旧行为一致：只固化当前 fgo.db 卡片表里实际存在的图鉴编号
    nos: set[str] = set()
    if a.db.is_file():
        con = sqlite3.connect(a.db)
        try:
            if con.execute("SELECT 1 FROM sqlite_master WHERE type='table'"
                           " AND name='servant_card_entities'").fetchone():
                for cur, latest in con.execute(
                        "SELECT current_data, latest_data FROM servant_card_entities"):
                    for blob in (cur, latest):
                        if not blob:
                            continue
                        try:
                            no = json.loads(zlib.decompress(blob)).get("no")
                            if no:
                                nos.add(str(int(no)))
                        except Exception:
                            pass
        finally:
            con.close()
    mapping = ({k: v for k, v in items.items() if k in nos} if nos else items)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(mapping, ensure_ascii=False, separators=(",", ":")),
                     encoding="utf-8")
    print(f"{a.out}  {len(mapping)} 个从者有羁绊礼装适性  {a.out.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
