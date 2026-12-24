#!/usr/bin/env python3
"""素材掉落索引（来自 fgo-wiki 机器契约，不直连 Atlas）。

数据源：``<wiki>/data/material_drops.json``（schema_version=1）

写入：
  * ``material_drop_quests``：素材 → 日服常驻自由本掉落样本（TL 层查询）
  * ``item_names``：道具名/类型/图标（CN 名称优先，JP 兜底；供 `fgo素材` 与关卡配置卡共用）

用法：python3 tools/sync_material_drops.py [--wiki /path/to/fgo-wiki]
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
DEFAULT_WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
SCHEMA_VERSION = 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", type=Path, default=DEFAULT_WIKI)
    a = ap.parse_args()
    src = a.wiki / "data" / "material_drops.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}\n  先在 wiki 里跑：python3 scripts/gen_material_drops.py")
        return 1
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ material_drops.json schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    items = payload.get("items") or {}
    quests = payload.get("quests") or []
    if not isinstance(items, dict) or not items or not isinstance(quests, list):
        print("✗ material_drops.json 的 items/quests 为空或格式错误")
        return 1

    item_rows = []
    for key, it in items.items():
        if not isinstance(it, dict) or not str(it.get("name") or "").strip():
            print(f"✗ 道具 {key} 缺少 name")
            return 1
        try:
            iid = int(key)
        except (TypeError, ValueError):
            print(f"✗ 道具 id 非整数：{key}")
            return 1
        item_rows.append((
            iid,
            str(it.get("name") or ""),
            str(it.get("name_jp") or ""),
            str(it.get("name_region") or ""),
            str(it.get("type") or ""),
            str(it.get("icon") or ""),
            str(it.get("background") or ""),
            int(it.get("drop_priority") or 0),
            int(it.get("priority") or 0),
            int(bool(it.get("farmable"))),
            int(it.get("started_at") or 0),
            int(it.get("ended_at") or 0),
        ))

    drop_rows = []
    for q in quests:
        if not isinstance(q, dict):
            print("✗ quests 含非对象")
            return 1
        qid = int(q.get("quest_id") or 0)
        phase = int(q.get("phase") or 0)
        if qid <= 0 or phase <= 0:
            print(f"✗ 关卡字段非法：{q.get('quest_id')}/{q.get('phase')}")
            return 1
        category = str(q.get("category") or "free")
        if category not in ("free", "white_paper", "crown", "event"):
            print(f"✗ 关卡 {qid} 的 category 非法：{category}")
            return 1
        flags = json.dumps(q.get("flags") or [], ensure_ascii=False, separators=(",", ":"))
        consume_items = json.dumps(
            q.get("consume_items") or [], ensure_ascii=False, separators=(",", ":"))
        enemies = json.dumps(q.get("enemies") or [], ensure_ascii=False, separators=(",", ":"))
        for d in q.get("drops") or []:
            if not isinstance(d, dict):
                continue
            iid = int(d.get("item_id") or 0)
            if iid <= 0:
                continue
            drop_rows.append((
                iid, qid, phase, category,
                str(q.get("name_jp") or ""),
                str(q.get("war_jp") or ""),
                str(q.get("spot_jp") or ""),
                str(q.get("spot_cn") or ""),
                str(q.get("event_name_jp") or ""),
                int(q.get("event_start_at") or 0),
                int(q.get("event_end_at") or 0),
                str(q.get("recommend_lv") or ""),
                str(q.get("type") or "free"),
                flags,
                int(q.get("consume") or 0),
                str(q.get("consume_type") or ""),
                consume_items,
                enemies,
                int(d.get("runs") or 0),
                int(d.get("num") or 0),
                int(d.get("drop_count") or 0),
                float(d.get("drop_expected") or 0),
                float(d.get("drop_variance") or 0),
            ))

    con = sqlite3.connect(DB)
    try:
        con.executescript("""
        DROP TABLE IF EXISTS material_drop_quests;
        CREATE TABLE material_drop_quests(
            item_id INTEGER NOT NULL,
            quest_id INTEGER NOT NULL,
            phase INTEGER NOT NULL,
            category TEXT,
            name_jp TEXT,
            war_jp TEXT,
            spot_jp TEXT,
            spot_cn TEXT,
            event_name_jp TEXT,
            event_start_at INTEGER,
            event_end_at INTEGER,
            recommend_lv TEXT,
            quest_type TEXT,
            flags TEXT,
            consume INTEGER,
            consume_type TEXT,
            consume_items TEXT,
            enemies TEXT,
            runs INTEGER,
            num INTEGER,
            drop_count INTEGER,
            drop_expected REAL,
            drop_variance REAL,
            PRIMARY KEY(item_id, quest_id, phase, num)
        );
        CREATE INDEX idx_material_drop_item ON material_drop_quests(item_id);
        DROP TABLE IF EXISTS item_names;
        CREATE TABLE item_names(
            id INTEGER PRIMARY KEY,
            name TEXT,
            name_jp TEXT,
            name_region TEXT,
            type TEXT,
            icon TEXT,
            background TEXT,
            drop_priority INTEGER,
            priority INTEGER,
            farmable INTEGER,
            started_at INTEGER DEFAULT 0,
            ended_at INTEGER DEFAULT 0
        );
        """)
        con.executemany(
            "INSERT OR REPLACE INTO material_drop_quests VALUES "
            "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", drop_rows)
        con.executemany(
            "INSERT OR REPLACE INTO item_names(id,name,name_jp,name_region,type,icon,"
            "background,drop_priority,priority,farmable,started_at,ended_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            item_rows)
        con.commit()
    finally:
        con.close()
    print(f"素材掉落契约：道具 {len(item_rows)} 条，关卡 phase {len(quests)} 个，掉落索引 {len(drop_rows)} 行")
    print(f"  → {DB.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
