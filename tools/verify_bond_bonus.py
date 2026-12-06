#!/usr/bin/env python3
"""校验羁绊加成礼装的国服/日服状态与译名（数据来自 fgo-wiki 机器契约，不再直连 Atlas）。

数据源：``<wiki>/data/ce_regions.json`` —— 礼装 id → 国服/日服名称。
有 `name_cn` = 国服已实装（用国服译名）；否则用日服名并标「日服」。

用法：python3 tools/verify_bond_bonus.py [--wiki /path] [--dry]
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
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    src = args.wiki / "data" / "ce_regions.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}\n  先在 wiki 里跑：python3 scripts/gen_machine_data.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ ce_regions.json schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    regions = payload.get("items") or {}

    con = sqlite3.connect(DB)
    rows = [dict(zip(("ce_no", "name", "ce_id", "server"),
                     (r[0], r[1], r[2], r[3])))
            for r in con.execute(
                "SELECT ce_no, name, ce_id, server FROM bond_bonus"
                " ORDER BY CAST(ce_no AS INTEGER)")]

    changed = []
    jp_only = []
    for row in rows:
        info = regions.get(str(row["ce_id"])) or {}
        name_cn, name_jp = info.get("name_cn"), info.get("name_jp")
        if name_cn:
            server, name = "国服", name_cn
        elif name_jp:
            server, name = "日服", name_jp
        else:
            continue
        if server != row["server"] or name != row["name"]:
            changed.append((row["ce_no"], row["name"], row["server"], name, server))
            if not args.dry:
                con.execute("UPDATE bond_bonus SET name = ?, server = ? WHERE ce_no = ?",
                            (name, server, row["ce_no"]))
        if not name_cn:
            jp_only.append(row)
    if not args.dry:
        con.commit()
    con.close()

    for ce_no, old_name, old_srv, new_name, new_srv in changed:
        print(f"  {ce_no}: {old_name}({old_srv}) → {new_name}({new_srv})")
    print(f"共 {len(rows)} 张，修正 {len(changed)} 张"
          + ("（dry run，未写入）" if args.dry else ""))
    print("日服前瞻：" + "、".join(f"{r['name']}({r['ce_no']})" for r in jp_only))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
