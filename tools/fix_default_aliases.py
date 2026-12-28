#!/usr/bin/env python3
"""把「同名从者」里指错本体的默认别名挪回编号最小的那位。

例外表来自 fgo-wiki 契约 `data/alias_exceptions.json`（schema_version=1；
由 wiki `scripts/gen_db_contracts.py` 从 `overrides/alias_exceptions.json` 生成）。

背景：wiki 的 ``data/alias_map.json`` 按名字合并别名，同名（不同职阶/泳装）时
容易挂到编号更大的那一位上。例如「蓝呆/吾王/棉被王」被记到了
阿尔托莉雅·潘德拉贡〔Ruler，No.265〕，正确应是〔Saber，No.2〕。

规则：同一名字有多个从者时，
  * 别名里带变体关键词（弓/枪/术/杀/狂/骑/裁/泳装/兔/圣诞…）→ 视为有意为之，不动
  * 纯数字（图鉴编号）→ 不动
  * 其余 → 指回编号最小的那位（本体）

用法：
    python3 tools/fix_default_aliases.py --dry-run   # 只看会改什么
    python3 tools/fix_default_aliases.py             # 落到 fgo.db
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
SCHEMA_VERSION = 1
EXCEPTIONS = WIKI / "data" / "alias_exceptions.json"

# 别名里出现的职阶词 → 目标职阶（这类别名直接按职阶找，而不是简单回本体）
CLASS_HINTS = {
    "剑": "saber", "saber": "saber", "弓": "archer", "archer": "archer",
    "枪": "lancer", "槍": "lancer", "lancer": "lancer",
    "骑": "rider", "騎": "rider", "rider": "rider",
    "术": "caster", "術": "caster", "caster": "caster",
    "杀": "assassin", "殺": "assassin", "assassin": "assassin",
    "狂": "berserker", "berserker": "berserker",
    "裁": "ruler", "ruler": "ruler", "仇": "avenger", "avenger": "avenger",
    "月": "mooncancer", "mooncancer": "mooncancer",
    "降": "foreigner", "foreigner": "foreigner",
    "伪": "pretender", "偽": "pretender", "pretender": "pretender",
    "盾": "shielder", "shielder": "shielder",
}

# 没有职阶词时，带这些字的别名认为是「指向某个变体」，不做本体纠正
VARIANT_WORDS = (
    "水", "泳", "兔", "弓", "枪", "槍", "术", "術", "杀", "殺", "狂", "骑", "騎",
    "裁", "仇", "月", "降", "伪", "偽", "alter", "black", "白", "黑", "圣诞", "聖誕",
    "新", "周年", "狮", "龍", "龙", "神", "魔", "妖", "兽", "獸", "幼", "大", "小",
    "圣", "杯", "夏", "春", "秋", "冬", "旅", "祭", "学", "夢", "梦", "嫁", "花",
    "服", "装", "衣", "忍", "剑", "劍", "鲸", "貞", "贞", "狐", "猫", "貓", "鬼",
    "王", "娘", "总", "總", "泳装", "圣诞",
)


def load(db: sqlite3.Connection):
    info, byname = {}, collections.defaultdict(list)
    for r in db.execute(
            "SELECT s.id, s.name_cn AS name, s.servant_class, c.cno FROM servant_entities s"
            " LEFT JOIN servant_cno c ON c.id = CAST(s.id AS INTEGER)"
            " WHERE s.cn_released=1"):
        i = str(r[0])
        info[i] = (r[1], r[2], r[3] or 9999)
        byname[r[1]].append(i)
    return info, byname


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    skip = set()
    if not EXCEPTIONS.is_file():
        print(f"✗ 找不到 {EXCEPTIONS}；先在 fgo-wiki 运行 scripts/gen_db_contracts.py")
        return 1
    payload = json.loads(EXCEPTIONS.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ alias_exceptions.json schema_version 不是 {SCHEMA_VERSION}")
        return 1
    skip = set(payload.get("keep") or [])

    db = sqlite3.connect(DB)
    info, byname = load(db)
    rows = db.execute(
        "SELECT alias, entity_id FROM aliases WHERE entity_type='servant'").fetchall()

    alias2ids = collections.defaultdict(set)
    for a, eid in rows:
        alias2ids[a].add(str(eid))

    def class_hint(alias: str) -> str:
        low = alias.lower()
        for word, cls in CLASS_HINTS.items():
            if word in low:
                return cls
        return ""

    plan = []
    for alias, ids in alias2ids.items():
        if alias in skip or alias.isdigit():
            continue
        names = {info[i][0] for i in ids if i in info}
        if len(names) != 1:
            continue
        name = next(iter(names))
        group = byname.get(name) or []
        if len(group) < 2:
            continue
        base = min(group, key=lambda i: info[i][2])

        hint = class_hint(alias)
        if hint:
            cands = [i for i in group if info[i][1].lower() == hint]
            if len(cands) != 1:
                continue          # 职阶对不上或有多位，交给人看
            want = cands[0]
        else:
            if any(w in alias for w in VARIANT_WORDS):
                continue
            want = base
        if want in ids:
            continue
        for old in ids:
            if old in info:
                plan.append((alias, name, old, info[old][1], info[old][2],
                             want, info[want][1], info[want][2]))

    if not plan:
        print("没有需要纠正的别名")
        return 0

    print(f"待纠正 {len(plan)} 条：")
    for alias, name, old, ocls, ocno, base, bcls, bcno in plan:
        print(f"  {alias:<12s} {name[:12]:<14s} "
              f"{ocls}(No.{ocno}) → {bcls}(No.{bcno})")

    if args.dry_run:
        print("\n（dry-run，没有写入）")
        return 0

    for alias, _n, old, _oc, _ocn, base, _bc, _bcn in plan:
        db.execute("UPDATE aliases SET entity_id=? WHERE entity_type='servant'"
                   " AND alias=? AND entity_id=?", (base, alias, old))
    db.commit()
    print(f"\n已更新 {len(plan)} 条 → {DB}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
