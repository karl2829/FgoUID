#!/usr/bin/env python3
"""按灵基同步从者属性/特性（数据来自 fgo-wiki 的机器契约，不再直连 Atlas）。

数据源：``<wiki>/data/ascension.json``（由 wiki 的 ``scripts/gen_machine_data.py`` 生成，
来自 Atlas nice_servant 的 ``ascensionAdd.individuality``）。

写入表 ``svt_ascension(svt_id, asc, alignment, attribute, traits)``：
- alignment: 秩序·善
- attribute: 人/地/星…
- traits: 中文特性串（含阵营、职阶），供羁绊礼装匹配

用法：python3 tools/sync_ascension.py [--wiki /path/to/fgo-wiki]
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
DB = PKG / "data" / "fgo.db"
DEFAULT_WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
SCHEMA_VERSION = 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", type=Path, default=DEFAULT_WIKI)
    a = ap.parse_args()
    src = a.wiki / "data" / "ascension.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}\n  先在 wiki 里跑：python3 scripts/gen_machine_data.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ ascension.json schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    items = payload.get("items") or {}
    out: list[tuple] = []
    for sid, rows in items.items():
        for r in rows or []:
            out.append((str(sid), int(r["asc"]), str(r.get("alignment") or ""),
                        str(r.get("attribute") or ""), str(r.get("traits") or "")))

    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS svt_ascension(
        svt_id TEXT, asc INTEGER, alignment TEXT, attribute TEXT, traits TEXT,
        PRIMARY KEY (svt_id, asc))""")
    con.execute("DELETE FROM svt_ascension")
    con.executemany("INSERT OR REPLACE INTO svt_ascension VALUES (?,?,?,?,?)", out)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM svt_ascension").fetchone()[0]
    svts = con.execute("SELECT COUNT(DISTINCT svt_id) FROM svt_ascension").fetchone()[0]
    con.close()
    print(f"灵基数据来自 wiki：{len(items)} 位从者 → 写入 {n} 条（覆盖 {svts} 位）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
