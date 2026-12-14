#!/usr/bin/env python3
"""把 fgo-wiki 的「羁绊加成礼装」索引解析进 fgo.db。

数据源：``~/fgo-wiki/entities/bond-ce/羁绊礼装：No.{cno} {name}.md``
（由 wiki 的 ``scripts/gen_bond_ce.py`` 生成，条件判定/达标从者名单都在里面，
 不要在插件这边重算——两套逻辑迟早会分叉）

产物：
- ``bond_bonus``     每张礼装：编号 / 名称 / 条件 / 未满破% / 满破% / 服务器 / 达标数
- ``bond_bonus_svt`` 达标从者：ce_no / svt_id / 名称 / 职阶 / 星级 / 是否日服限定

用法：python3 tools/sync_bond_bonus.py
"""
from __future__ import annotations

import os

import re
import sqlite3
from pathlib import Path

WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser() / "entities/bond-ce".rstrip("/")   # wiki 仓库（属主 mila，只读即可）
DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"

HEAD = re.compile(r"^# 羁绊礼装：No\.(\d+)\s+(.+)$")
CLS_SEC = re.compile(r"^###\s+(.+?)（(\d+)）\s*$")
# 行尾可能带「*」（日服限定）或「[仅部分形态：灵衣102830]」这类注解
SVT_LINE = re.compile(r"^- (★+)\s+(.+?)\(#(\d+)\)\s*(\*)?\s*(\[[^]]*\])?\s*$")


def main() -> int:
    if not WIKI.is_dir():
        print(f"没找到 {WIKI}")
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

    # 图鉴编号 → svtId（同名从者有多个 id 时优先取编号对应的那条）
    cno2svt = {}
    for cno, sid in con.execute("SELECT cno, id FROM servant_cno"):
        cno2svt.setdefault(str(cno), str(sid))

    # 图鉴编号 → 礼装内部 id（卡片要拿卡面图）
    name2id = {}
    for cid, cname, cname_jp in con.execute(
            "SELECT id, name, name_jp FROM craft_essences"):
        name2id.setdefault(cname, str(cid))
        name2id.setdefault(cname_jp, str(cid))
    id2art = {str(i): (u or "") for i, u in con.execute("SELECT id, art_url FROM ce_details")}

    ces, svts = [], []
    for fp in sorted(WIKI.glob("羁绊礼装：No.*.md")):
        text = fp.read_text(encoding="utf-8")
        m = HEAD.match(text.splitlines()[0].strip())
        if not m:
            continue
        no, name = m.group(1), m.group(2).strip()
        server = "日服" if "**服务器**: 日服" in text else "国服"
        cond = ""
        mc = re.search(r"\*\*加成对象条件\*\*:\s*(.+)", text)
        if mc:
            cond = mc.group(1).strip()
        base = mx = ""
        mb = re.findall(r"\*\*加成倍率\*\*:\s*(\d+)%", text)
        if len(mb) >= 2:
            base, mx = mb[0] + "%", mb[1] + "%"
        elif mb:
            base = mx = mb[0] + "%"

        cur_cls, cur_rarity, count = "", 0, 0
        for line in text.splitlines():
            line = line.rstrip()
            cs = CLS_SEC.match(line)
            if cs:
                cur_cls = cs.group(1).strip()
                continue
            sm = SVT_LINE.match(line)
            if sm and cur_cls:
                rarity = len(sm.group(1))
                sid = cno2svt.get(sm.group(3), "")
                svts.append((no, sid, sm.group(2).strip(), cur_cls, rarity,
                             1 if sm.group(4) else 0))
                count += 1
        cid = name2id.get(name, "")
        ces.append((no, name, cond, base, mx, server, count, cid,
                    "", id2art.get(cid, "")))

    # 按职阶限定的羁绊加成礼装（wiki 索引刻意没收录，因为职阶本身就是检索维度）。
    # 按职阶反查时这几张要排在最前面，达标的就是整个职阶，用职阶图标代替头像墙。
    for no, name, ce_id, cls, server in (
            ("2124", "手稿之翼", "9408060", "魔术师", "国服"),
            ("2142", "秘密任务", "9408220", "骑兵", "国服"),
            ("2607", "流転の剣聖", "9409320", "剑士", "日服")):
        if not any(c[0] == no for c in ces):
            ces.append((no, name, f"〔{cls}〕", "4%", "20%", server, 0, ce_id, cls,
                        id2art.get(ce_id, "")))
        else:
            ces = [c[:8] + (cls, c[9]) if c[0] == no else c for c in ces]

    con.executemany("INSERT OR REPLACE INTO bond_bonus (ce_no, name, cond, base, mx, server,"
                            " total, ce_id, cls_only, art_url) VALUES (?,?,?,?,?,?,?,?,?,?)", ces)
    con.executemany("INSERT INTO bond_bonus_svt VALUES (?,?,?,?,?,?)", svts)
    con.commit()
    con.close()
    print(f"羁绊加成礼装 {len(ces)} 张 / 达标从者 {len(svts)} 条 → {DB}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
