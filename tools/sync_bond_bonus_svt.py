#!/usr/bin/env python3
"""用 Mooncell 的「特性/属性」页面校订羁绊加成礼装的达标从者名单。

fgo-wiki 的列表会过期/漏人：有的从者只有穿特定灵衣才追加该特性，本地
``servants.traits`` 里没有这种条件特性，所以必须以 Mooncell 表格为准。

每张礼装声明它对应的页面（可多个，取并集）；「混沌且七骑士」这类组合页 Mooncell
已经合好，直接抓即可。

用法::

    python tools/sync_bond_bonus_svt.py            # 全部校订
    python tools/sync_bond_bonus_svt.py --dry      # 只看差异
    python tools/sync_bond_bonus_svt.py --only 1949
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import urllib.parse
import urllib.request
from pathlib import Path

CLS_CN = {
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗杀者", "berserker": "狂战士",
    "shielder": "盾兵", "ruler": "裁定者", "avenger": "复仇者",
    "alterego": "他人格", "mooncancer": "月之癌", "foreigner": "降临者",
    "pretender": "伪装者", "beast": "兽", "beastii": "兽", "beastiiir": "兽",
    "beastiiil": "兽", "beastiv": "兽", "beasth": "兽", "unknown": "未定",
}

PKG = Path(__file__).resolve().parent.parent
DB = PKG / "data" / "fgo.db"
UA = "Mozilla/5.0 (compatible; FGOUID/1.0)"

# 礼装 ce_no → Mooncell 页面标题（多个页取并集）
CE_PAGES: dict[str, list[str]] = {
    "1949": ["特性：兽科从者"],
    "2020": ["特性：活在当下的人类"],
    "2052": ["属性：秩序·善"],
    "2209": ["特性：持有灵衣之人"],
    "2233": ["特性：秩序的女性"],
    "2437": ["属性：恶", "副属性：星"],
    "2509": ["特性：混沌且七骑士"],
    "2583": ["属性：中立"],
}
# 条件里点名的从者（不在特性页里）
CE_NAME_EXTRA: dict[str, list[str]] = {"2509": ["所罗门"]}


def fetch_held_ids(title: str) -> list[int]:
    """抓页面上第一个 tabber（「持有该…的从者」）表格里的图鉴编号。"""
    url = "https://fgo.wiki/w/" + urllib.parse.quote(title)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as r:
        html = r.read().decode("utf-8", "ignore")
    marks = [m.start() for m in re.finditer(r'id="tabber-[^"]+"', html)
             if not m.group(0).endswith('-label"')]
    if not marks:
        return []
    seg = html[marks[0]:marks[1]] if len(marks) > 1 else html[marks[0]:]
    return sorted({int(x) for x in re.findall(r"Servant(\d{3})\.jpg", seg)})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--only", default="")
    args = ap.parse_args()

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    cols = [r[1] for r in con.execute("PRAGMA table_info(bond_bonus)")]
    if "verified" not in cols:
        con.execute("ALTER TABLE bond_bonus ADD COLUMN verified INTEGER DEFAULT 0")
        con.commit()

    cno = {int(r["cno"]): int(r["id"]) for r in con.execute(
        "SELECT id, cno FROM servant_cno WHERE cno > 0")}
    # 国服优先；国服没有（日服前瞻）用日服行并标 jp=1
    svt: dict[int, dict] = {}
    for r in con.execute(
            "SELECT id, name, servant_class, rarity, region FROM servants"):
        sid = int(r["id"])
        if sid in svt and svt[sid]["region"] == "CN":
            continue
        svt[sid] = dict(r)
    by_name = {v["name"]: k for k, v in svt.items() if v["region"] == "CN"}

    summary = []
    for ce_no, pages in CE_PAGES.items():
        if args.only and args.only != ce_no:
            continue
        ce = con.execute("SELECT ce_no, name, cond FROM bond_bonus WHERE ce_no = ?",
                         (ce_no,)).fetchone()
        if not ce:
            print(f"跳过 {ce_no}：库里没有这张礼装")
            continue
        ids: list[int] = []
        for title in pages:
            got = fetch_held_ids(title)
            print(f"  {title} → {len(got)} 位")
            ids.extend(got)
        want: list[int] = []
        missing: list[int] = []
        for n in ids:
            sid = cno.get(n)
            if sid and sid in svt:
                want.append(sid)
            else:
                missing.append(n)
        for nm in CE_NAME_EXTRA.get(ce_no, []):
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
