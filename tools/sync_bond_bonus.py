#!/usr/bin/env python3
"""把 fgo-wiki 的羁绊加成礼装契约灌进 fgo.db。

来源：``fgo-wiki/data/bond_bonus.json``（schema_version=1；由 wiki
``scripts/gen_db_contracts.py`` 从 entities/bond-ce 生成，条件与名单不在插件侧重算）。
插件侧只做本地 join：图鉴编号→svtId、礼装名→礼装 id、礼装 id→卡面图。

产物：
- ``bond_bonus``     每张礼装：编号 / 名称 / 条件 / 未满破% / 满破% / 服务器 / 达标数 / 礼装 id / 职阶限定 / 卡面
- ``bond_bonus_svt`` 达标从者：ce_no / svt_id / 名称 / 职阶 / 星级 / 是否日服限定

用法：python3 tools/sync_bond_bonus.py
"""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
SCHEMA_VERSION = 1


def main() -> int:
    src = WIKI / "data" / "bond_bonus.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}；先在 fgo-wiki 运行 scripts/gen_db_contracts.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ bond_bonus.json schema_version 不是 {SCHEMA_VERSION}")
        return 1

    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS bond_bonus("
                "ce_no TEXT PRIMARY KEY, name TEXT, cond TEXT, base TEXT, mx TEXT,"
                " server TEXT, total INT, ce_id TEXT, cls_only TEXT, art_url TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS bond_bonus_svt("
                "ce_no TEXT, svt_id TEXT, name TEXT, cls TEXT, rarity INT, jp INT)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_bb_svt ON bond_bonus_svt(svt_id)")
    con.execute("DELETE FROM bond_bonus")
    con.execute("DELETE FROM bond_bonus_svt")

    cno2svt = {}
    for cno, sid in con.execute("SELECT cno, id FROM servant_cno"):
        cno2svt.setdefault(str(cno), str(sid))
    name2id = {}
    for cid, cname, cname_jp in con.execute(
            "SELECT id, name, name_jp FROM craft_essences"):
        name2id.setdefault(cname, str(cid))
        name2id.setdefault(cname_jp, str(cid))
    id2art = {str(i): (u or "") for i, u in con.execute("SELECT id, art_url FROM ce_details")}

    ces, svts = [], []
    for it in payload.get("items") or []:
        no = str(it.get("ce_no") or "")
        name = str(it.get("name") or "")
        if not no:
            continue
        rows = it.get("svts") or []
        count = len(rows)
        for sv in rows:
            cno = str(sv.get("cno") or "")
            svts.append((no, cno2svt.get(cno, ""), str(sv.get("name") or ""),
                         str(sv.get("cls") or ""), int(sv.get("rarity") or 0),
                         1 if sv.get("jp") else 0))
        cid = str(it.get("ce_id") or name2id.get(name, ""))
        ces.append((no, name, str(it.get("cond") or ""), str(it.get("base") or ""),
                    str(it.get("mx") or ""), str(it.get("server") or "国服"), count,
                    cid, str(it.get("cls_only") or ""), id2art.get(cid, "")))

    con.executemany("INSERT OR REPLACE INTO bond_bonus (ce_no, name, cond, base, mx, server,"
                    " total, ce_id, cls_only, art_url) VALUES (?,?,?,?,?,?,?,?,?,?)", ces)
    con.executemany("INSERT INTO bond_bonus_svt VALUES (?,?,?,?,?,?)", svts)
    con.commit()
    con.close()
    print(f"羁绊加成礼装 {len(ces)} 张 / 达标从者 {len(svts)} 条 → {DB}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
