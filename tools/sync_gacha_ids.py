#!/usr/bin/env python3
"""用 Atlas 的 nice_gacha 补齐「游戏里的 gachaId → 卡池名」映射。

问题：``userGacha`` 只有 gachaId（如 59000004），wiki 的卡池一览是按日期命名的，
两边对不上，于是福袋、新池在卡片上会显示成「早期卡池 #59000004」。

做法：拉 ``api.atlasacademy.io/export/{CN,JP}/nice_gacha.json``，
把 id / name / type / openedAt / closedAt / featuredSvtIds 写进 ``gacha_names``，
已存在的行只补空字段（不覆盖 wiki 的正式名）。

用法：python3 tools/sync_gacha_ids.py
"""
from __future__ import annotations

import json
import sqlite3
import urllib.request
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
REGIONS = ("CN",)          # 只同步国服：日服池混进来会污染国服判定与抽数统计
URL = "https://api.atlasacademy.io/export/{region}/nice_gacha.json"


def fetch(region: str) -> list[dict]:
    req = urllib.request.Request(URL.format(region=region),
                                 headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def main() -> int:
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS gacha_names(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, gacha_type TEXT,
        started_at INTEGER, ended_at INTEGER, featured TEXT)""")
    # 之前误同步进来的日服行清掉，只保留国服
    con.execute("DELETE FROM gacha_names WHERE region='JP'")
    cols = {r[1] for r in con.execute("PRAGMA table_info(gacha_names)")}
    if "region" not in cols:                      # 区分国服/日服，避免日服池混进国服判定
        con.execute("ALTER TABLE gacha_names ADD COLUMN region TEXT DEFAULT 'CN'")
        con.execute("UPDATE gacha_names SET region='CN' WHERE region IS NULL")
    total_new = total_fix = 0
    for region in REGIONS:
        try:
            rows = fetch(region)
        except Exception as e:
            print(f"  ✗ {region}: {e}")
            continue
        new = fix = 0
        for g in rows:
            try:
                gid = int(g.get("id") or 0)
            except (TypeError, ValueError):
                continue
            name = str(g.get("name") or "").strip()
            if not gid or not name:
                continue
            feats = g.get("featuredSvtIds") or []
            feat_json = json.dumps([int(x) for x in feats]) if feats else "[]"
            cur = con.execute("SELECT name FROM gacha_names WHERE id=?", (gid,)).fetchone()
            if cur is None:
                con.execute("INSERT INTO gacha_names(id,name,gacha_type,started_at,ended_at,"
                            "featured,region) VALUES (?,?,?,?,?,?,?)",
                            (gid, name, g.get("type") or "", int(g.get("openedAt") or 0),
                             int(g.get("closedAt") or 0), feat_json, region))
                new += 1
            else:
                # 已有行不翻region：同 id 的日服行不能把国服行改掉
                pass
                # 已有行：只在名字是占位/为空时覆盖，其余只补空的 up 名单
                bad = not cur[0] or cur[0].startswith("早期卡池")
                if bad:
                    con.execute("UPDATE gacha_names SET name=? WHERE id=?", (name, gid))
                    fix += 1
                if feat_json != "[]":
                    con.execute("UPDATE gacha_names SET featured=? WHERE id=? AND "
                                "(featured IS NULL OR featured IN ('','[]'))", (feat_json, gid))
        con.commit()
        print(f"  {region}: 新增 {new}，修正占位名 {fix}")
        total_new += new
        total_fix += fix
    con.close()
    print(f"完成：新增 {total_new} 条，修正 {total_fix} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
