#!/usr/bin/env python3
"""按战斗形象同步从者属性/特性（数据来自 fgo-wiki 的机器契约，不再直连 Atlas）。

数据源：``<wiki>/data/ascension.json``（由 wiki 的 ``scripts/gen_machine_data.py`` 生成）。
- ``items``：旧契约的 asc 行，写入 ``svt_ascension``（兼容旧查询/文本输出）
- ``forms``：战斗形象表（第1/2/3阶段 + 灵衣 + 特殊形态），写入 ``svt_forms``。
  已含属性覆盖、traitAdd、Mooncell 灵衣名；兼容逐形态匹配/显示。

``svt_forms`` 字段：svt_id / ord / form_key / kind / label / stage / costume_id /
alignment / attribute / traits。traits 是中文特性串（含阵营、属性、职阶、兽科等）。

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
    forms = payload.get("forms")
    if not isinstance(forms, dict) or not forms:
        print("✗ ascension.json 缺少 forms（战斗形象表）")
        return 1
    out: list[tuple] = []
    for sid, rows in items.items():
        for r in rows or []:
            out.append((str(sid), int(r["asc"]), str(r.get("alignment") or ""),
                        str(r.get("attribute") or ""), str(r.get("traits") or "")))
    form_out: list[tuple] = []
    for sid, item in forms.items():
        if not isinstance(item, dict):
            continue
        for ord_i, f in enumerate(item.get("forms") or []):
            form_out.append((
                str(sid), ord_i, str(f.get("key") or ""), str(f.get("kind") or ""),
                str(f.get("label") or ""), int(f.get("stage") or 0),
                str(f.get("costume_id") or ""), str(f.get("alignment") or ""),
                str(f.get("attribute") or ""), str(f.get("traits") or ""),
            ))

    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS svt_ascension(
        svt_id TEXT, asc INTEGER, alignment TEXT, attribute TEXT, traits TEXT,
        PRIMARY KEY (svt_id, asc))""")
    con.execute("""CREATE TABLE IF NOT EXISTS svt_forms(
        svt_id TEXT, ord INTEGER, form_key TEXT, kind TEXT, label TEXT,
        stage INTEGER, costume_id TEXT, alignment TEXT, attribute TEXT, traits TEXT,
        PRIMARY KEY (svt_id, form_key))""")
    con.execute("DELETE FROM svt_ascension")
    con.execute("DELETE FROM svt_forms")
    con.executemany("INSERT OR REPLACE INTO svt_ascension VALUES (?,?,?,?,?)", out)
    con.executemany("INSERT OR REPLACE INTO svt_forms VALUES (?,?,?,?,?,?,?,?,?,?)", form_out)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM svt_ascension").fetchone()[0]
    svts = con.execute("SELECT COUNT(DISTINCT svt_id) FROM svt_ascension").fetchone()[0]
    nf = con.execute("SELECT COUNT(*) FROM svt_forms").fetchone()[0]
    fsvts = con.execute("SELECT COUNT(DISTINCT svt_id) FROM svt_forms").fetchone()[0]
    con.close()
    print(f"灵基/战斗形象数据来自 wiki：asc {len(items)} 位 → {n} 条（覆盖 {svts} 位）；"
          f"forms {fsvts} 位 → {nf} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
