#!/usr/bin/env python3
"""校验羁绊加成礼装的国服/日服状态，并修正名称。

fgo-wiki 的国服进度会滞后（例如「迦勒底之人」12.1 已实装，wiki 仍标日服），
这里以 Atlas 的 CN 接口为准：
- ``nice/CN/equip/{id}`` 有数据 → 国服已实装，用国服译名
- 404 → 日服前瞻，保留日服名并在卡片上标注「日服」

用法::

    python tools/verify_bond_bonus.py [--dry]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
DB = PKG / "data" / "fgo.db"
API = "https://api.atlasacademy.io/nice/{region}/equip/{id}"


def fetch(region: str, ce_id: str) -> dict | None:
    try:
        with urllib.request.urlopen(API.format(region=region, id=ce_id), timeout=25) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    con = sqlite3.connect(DB)
    rows = [dict(zip(("ce_no", "name", "ce_id", "server"),
                     (r[0], r[1], r[2], r[3])))
            for r in con.execute(
                "SELECT ce_no, name, ce_id, server FROM bond_bonus"
                " ORDER BY CAST(ce_no AS INTEGER)")]

    def probe(row):
        cn = fetch("CN", row["ce_id"]) if row["ce_id"] else None
        jp = fetch("JP", row["ce_id"]) if row["ce_id"] else None
        return row, cn, jp

    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(probe, rows))

    changed = []
    for row, cn, jp in results:
        server = "国服" if cn else "日服"
        name = (cn or jp or {}).get("name") or row["name"]
        if server != row["server"] or name != row["name"]:
            changed.append((row["ce_no"], row["name"], row["server"], name, server))
            if not args.dry:
                con.execute("UPDATE bond_bonus SET name = ?, server = ? WHERE ce_no = ?",
                            (name, server, row["ce_no"]))
    if not args.dry:
        con.commit()
    con.close()

    for ce_no, old_name, old_srv, new_name, new_srv in changed:
        print(f"  {ce_no}: {old_name}({old_srv}) → {new_name}({new_srv})")
    print(f"共 {len(results)} 张，修正 {len(changed)} 张"
          + ("（dry run，未写入）" if args.dry else ""))
    jp_only = [r for r, cn, jp in results if not cn]
    print("日服前瞻：" + "、".join(f"{r['name']}({r['ce_no']})" for r in jp_only))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
