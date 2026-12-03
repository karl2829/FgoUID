#!/usr/bin/env python3
"""按灵基同步从者属性/特性（修正 fgo-wiki 只记录基础灵基的问题）。

数据源：Atlas nice_servant 的 ``ascensionAdd.individuality.ascension``——
它按灵基给出 alignmentLawful / attributeMan / livingHuman 等标记，
正好覆盖「梣：秩序善 → 秩序中庸 → 秩序夏」「有珠：混沌善 → 混沌恶」这类复杂情况。

写入表 ``svt_ascension(svt_id, asc, alignment, attribute, traits)``：
- alignment: 秩序·善
- attribute: 人/地/星…
- traits: 中文特性串（含阵营、职阶），供羁绊礼装匹配
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
DB = PKG / "data" / "fgo.db"
CACHE = PKG / "data" / "cache" / "asc"
API = "https://api.atlasacademy.io/nice/CN/servant/{}"

ALIGN = {
    "alignmentLawful": "秩序", "alignmentChaotic": "混沌", "alignmentNeutral": "中立",
    "alignmentGood": "善", "alignmentEvil": "恶", "alignmentBalanced": "中庸",
    "alignmentSummer": "夏", "alignmentMad": "狂", "alignmentInsane": "狂",
}
ATTR = {
    "attributeMan": "人", "attributeSky": "天", "attributeEarth": "地",
    "attributeStar": "星", "attributeBeast": "兽",
}
CLASS = {
    "classSaber": "剑士", "classArcher": "弓兵", "classLancer": "枪兵",
    "classRider": "骑兵", "classCaster": "魔术师", "classAssassin": "暗杀者",
    "classBerserker": "狂战士", "classShielder": "盾兵", "classRuler": "裁定者",
    "classAvenger": "复仇者", "classAlterego": "他人格", "classMooncancer": "月之癌",
    "classForeigner": "降临者", "classPretender": "伪装者", "classBeast": "兽",
    "classGrandCaster": "魔术师",
}
SPECIAL = {
    "livingHuman": "活在当下的人类", "demonicBeastServant": "兽科从者",
    "standardClassServant": "七骑士职阶", "hasCostume": "拥有灵衣之人",
    "divine": "神性", "dragon": "龙", "king": "王",
    "genderFemale": "女性", "genderMale": "男性", "genderUnknown": "不明",
}


def fetch(sid: int, force: bool = False) -> dict | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    fp = CACHE / f"{sid}.json"
    if fp.is_file() and not force:
        try:
            return json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            pass
    for _ in range(3):
        try:
            req = urllib.request.Request(API.format(sid),
                                         headers={"User-Agent": "FGOUID/1.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                data = json.loads(r.read().decode())
            fp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            return data
        except Exception:
            time.sleep(1.5)
    return None


def rows_for(d: dict) -> list[tuple]:
    aa = ((d.get("ascensionAdd") or {}).get("individuality") or {}).get("ascension") or {}
    out = []
    if not aa:
        return out
    for asc, arr in aa.items():
        names = [t.get("name") for t in arr if t.get("name")]
        if not names:
            continue
        al = [ALIGN[n] for n in names if n in ALIGN]
        at = [ATTR[n] for n in names if n in ATTR]
        rest = [SPECIAL[n] for n in names if n in SPECIAL]
        rest += [CLASS[n] for n in names if n in CLASS]
        traits = "、".join(dict.fromkeys(al + at + rest))
        out.append((int(d["id"]), int(asc), "·".join(al), "".join(at), traits))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true", help="重新拉 Atlas 数据")
    args = ap.parse_args()

    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS svt_ascension(
        svt_id TEXT, asc INTEGER, alignment TEXT, attribute TEXT, traits TEXT,
        PRIMARY KEY (svt_id, asc))""")
    ids = [int(r[0]) for r in con.execute(
        "SELECT id FROM servants WHERE region='CN' ORDER BY CAST(id AS INTEGER)")]
    if args.limit:
        ids = ids[:args.limit]
    print(f"待同步 {len(ids)} 位从者…")

    out: list[tuple] = []
    done = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        for d in ex.map(lambda i: fetch(i, args.force), ids):
            done += 1
            if d:
                out.extend(rows_for(d))
            if done % 50 == 0:
                print(f"  {done}/{len(ids)}")
    con.executemany("INSERT OR REPLACE INTO svt_ascension VALUES (?,?,?,?,?)", out)
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM svt_ascension").fetchone()[0]
    svts = con.execute("SELECT COUNT(DISTINCT svt_id) FROM svt_ascension").fetchone()[0]
    con.close()
    print(f"写入 {n} 条灵基记录，覆盖 {svts} 位从者 → {DB}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
