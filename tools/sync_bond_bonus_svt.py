#!/usr/bin/env python3
"""用 Mooncell 的「特性：XXX」页面校订羁绊加成礼装的达标从者名单。

fgo-wiki 的羁绊加成列表会过期/漏人（例如「兽科从者」少了 20 位，
还混进了不持有该特性的从者）。这里直接抓 Mooncell 特性页的「持有该特性的从者」表格，
按图鉴编号映射到本地 servants，再重写 bond_bonus_svt。

用法::

    python tools/sync_bond_bonus_svt.py            # 校订所有可解析的特性礼装
    python tools/sync_bond_bonus_svt.py --dry      # 只看差异
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import urllib.parse
import urllib.request
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
DB = PKG / "data" / "fgo.db"
UA = "Mozilla/5.0 (compatible; FGOUID/1.0)"

# 礼装条件里的特性名 → Mooncell 特性页标题
TRAIT_PAGES = {
    "兽科从者": "特性：兽科从者",
}


def fetch_trait_ids(title: str) -> list[int]:
    """抓特性页「持有该特性的从者」表格里的图鉴编号。"""
    url = "https://fgo.wiki/w/" + urllib.parse.quote(title)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as r:
        html = r.read().decode("utf-8", "ignore")
    start = html.find("Servant", 40000)
    end = html.rfind("未持有该特性的从者")
    seg = html[start:end] if end > start else html[start:]
    ids = sorted({int(x) for x in re.findall(r"Servant(\d{3})\.jpg", seg)})
    return ids


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    cols = [r[1] for r in con.execute("PRAGMA table_info(bond_bonus)")]
    if "verified" not in cols:
        con.execute("ALTER TABLE bond_bonus ADD COLUMN verified INTEGER DEFAULT 0")
        con.commit()
    cno = {int(r["cno"]): int(r["id"]) for r in
           con.execute("SELECT id, cno FROM servant_cno WHERE cno > 0")}
    # 国服优先；国服没有的（日服前瞻从者）用日服行并标 jp=1
    svt: dict[int, dict] = {}
    for r in con.execute("SELECT id, name, servant_class, rarity, region FROM servants"):
        sid = int(r["id"])
        if sid in svt and svt[sid]["region"] == "CN":
            continue
        svt[sid] = dict(r)

    total = 0
    for trait, title in TRAIT_PAGES.items():
        ce = con.execute("SELECT ce_no, name, cond FROM bond_bonus WHERE cond LIKE ?",
                         (f"%{trait}%",)).fetchone()
        if not ce:
            print(f"跳过 {trait}：库里没有对应礼装")
            continue
        ids = fetch_trait_ids(title)
        want: list[int] = []
        missing: list[int] = []
        for n in ids:
            sid = cno.get(n)
            if sid and sid in svt:
                want.append(sid)
            else:
                missing.append(n)
        cur = {int(r[0]) for r in con.execute(
            "SELECT svt_id FROM bond_bonus_svt WHERE ce_no = ?", (ce["ce_no"],))}
        want = list(dict.fromkeys(want))          # 图鉴号可能撞车，去重
        add = sorted(set(want) - cur)
        drop = sorted(cur - set(want))
        print(f"{ce['name']}（{trait}）：wiki 现有 {len(cur)}，Mooncell {len(ids)} 位，"
              f"补 {len(add)}，删 {len(drop)}")
        if missing:
            print(f"  本地缺图鉴号（跳过）：{missing}")
        if args.dry:
            continue
        con.execute("DELETE FROM bond_bonus_svt WHERE ce_no = ?", (ce["ce_no"],))
        for sid in want:
            s = svt[sid]
            con.execute(
                "INSERT INTO bond_bonus_svt (ce_no, svt_id, name, cls, rarity, jp)"
                " VALUES (?,?,?,?,?,?)",
                (ce["ce_no"], str(sid), s["name"], s["servant_class"], s["rarity"],
                 0 if s["region"] == "CN" else 1))
        con.execute("UPDATE bond_bonus SET verified = 1 WHERE ce_no = ?", (ce["ce_no"],))
        total += len(want)
    if not args.dry:
        con.commit()
    con.close()
    print(f"完成，写入 {total} 条" if not args.dry else "dry run，未写入")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
