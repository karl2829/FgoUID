#!/usr/bin/env python3
"""羁绊加成礼装的达标从者名单（数据来自 fgo-wiki 机器契约，不再直连 Mooncell）。

数据源：``<wiki>/data/bond_bonus_svt.json``（wiki 用 Mooncell 特性页校订后的图鉴编号）；
名称/职阶/星级/日服标记由本地 ``servants`` 表补齐。

用法：
  python3 tools/sync_bond_bonus_svt.py [--wiki /path] [--dry] [--only 1949]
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
CLS_CN = {
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗杀者", "berserker": "狂战士",
    "shielder": "盾兵", "ruler": "裁定者", "avenger": "复仇者",
    "alterego": "他人格", "mooncancer": "月之癌", "foreigner": "降临者",
    "pretender": "伪装者", "beast": "兽", "beastii": "兽", "beastiiir": "兽",
    "beastiiil": "兽", "beastiv": "兽", "beasth": "兽", "unknown": "未定",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", type=Path, default=DEFAULT_WIKI)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    src = args.wiki / "data" / "bond_bonus_svt.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}\n  先在 wiki 里跑：python3 scripts/gen_bond_bonus_data.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ bond_bonus_svt.json schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    items = payload.get("items") or {}
    name_extra = payload.get("name_extra") or {}

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    cols = [r[1] for r in con.execute("PRAGMA table_info(bond_bonus)")]
    if "verified" not in cols:
        con.execute("ALTER TABLE bond_bonus ADD COLUMN verified INTEGER DEFAULT 0")
        con.commit()

    cno = {int(r["cno"]): int(r["id"]) for r in con.execute(
        "SELECT id, cno FROM servant_cno WHERE cno > 0")}
    svt: dict[int, dict] = {}
    for r in con.execute(
            "SELECT id, name_cn AS name, servant_class, rarity, cn_released"
            " FROM servant_entities"):
        sid = int(r["id"])
        d = dict(r)
        d["region"] = "CN" if d.pop("cn_released") else "JP"
        svt[sid] = d
    by_name = {v["name"]: k for k, v in svt.items() if v["region"] == "CN"}

    summary = []
    for ce_no, info in items.items():
        if args.only and args.only != ce_no:
            continue
        ce = con.execute("SELECT ce_no, name, cond FROM bond_bonus WHERE ce_no = ?",
                         (ce_no,)).fetchone()
        if not ce:
            print(f"跳过 {ce_no}：库里没有这张礼装")
            continue
        want: list[int] = []
        missing: list[int] = []
        for n in info.get("cnos") or []:
            sid = cno.get(int(n))
            if sid and sid in svt:
                want.append(sid)
            else:
                missing.append(int(n))
        for nm in name_extra.get(ce_no, []):
            sid = by_name.get(nm)
            if sid:
                want.append(sid)
        want = list(dict.fromkeys(want))

        cur = {int(r[0]) for r in con.execute(
            "SELECT svt_id FROM bond_bonus_svt WHERE ce_no = ?", (ce_no,))}
        add, drop = sorted(set(want) - cur), sorted(cur - set(want))
        summary.append((ce["name"], len(cur), len(want), len(add), len(drop)))
        print(f"{ce['name']}（{ce['cond']}）：现有 {len(cur)} → {len(want)}"
              f"（补 {len(add)}，删 {len(drop)}）")
        if missing:
            print(f"  本地缺图鉴号（跳过）：{missing}")
        if args.dry:
            continue
        con.execute("DELETE FROM bond_bonus_svt WHERE ce_no = ?", (ce_no,))
        for sid in want:
            s = svt[sid]
            con.execute(
                "INSERT INTO bond_bonus_svt (ce_no, svt_id, name, cls, rarity, jp)"
                " VALUES (?,?,?,?,?,?)",
                (ce_no, str(sid), s["name"],
                 CLS_CN.get(str(s["servant_class"]).lower(), s["servant_class"]), s["rarity"],
                 0 if s["region"] == "CN" else 1))
        con.execute("UPDATE bond_bonus SET verified = 1 WHERE ce_no = ?", (ce_no,))
    if not args.dry:
        con.commit()
    con.close()

    print("\n汇总：")
    for name, old, new, add, drop in summary:
        print(f"  {name:14s} {old:4d} → {new:4d}   +{add} -{drop}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
