#!/usr/bin/env python3
"""从者卡（单行存储 + 进度视图）。

存储：servant_card_entities(id, current_data, latest_data)
兼容视图：servant_cards(region, data) —— 旧查询/旧同步脚本继续可用。
数据源：fgo-wiki/data/servant_cards.json（CN/JP 两个投影）。
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
import zlib
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
DEFAULT_WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
SCHEMA_VERSION = 1
MANUAL_SERVANTS = {"800100"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", type=Path, default=DEFAULT_WIKI)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    src = a.wiki / "data" / "servant_cards.json"
    payload = json.loads(src.read_text(encoding="utf-8"))
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        print(f"✗ schema 版本不匹配：{payload.get('schema_version')}")
        return 1
    items = payload.get("items") or {}
    if not items:
        print("✗ servant_cards.json 为空")
        return 1

    con = sqlite3.connect(DB)
    # 旧表里的手工模型（玛修）先取出来
    manual = {}
    try:
        for sid, region, data, built in con.execute(
                "SELECT id, region, data, built_at FROM servant_cards WHERE id IN ({})".format(
                    ",".join("?" * len(MANUAL_SERVANTS))), tuple(MANUAL_SERVANTS)):
            manual[(sid, region)] = (data, built)
    except sqlite3.Error:
        pass

    now = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    rows = {}
    for sid, it in items.items():
        if sid in MANUAL_SERVANTS:
            continue
        regions = it.get("regions") or {}
        if not regions:
            continue
        rows[sid] = (zlib.compress(json.dumps(regions.get("CN"), ensure_ascii=False).encode(), 9)
                     if regions.get("CN") else None,
                     zlib.compress(json.dumps(regions.get("JP"), ensure_ascii=False).encode(), 9)
                     if regions.get("JP") else None,
                     now)
    # 手工模型文件（玛修）：跨全量重建持久保留
    manual_file = Path(__file__).resolve().parent.parent / "data" / "manual_servant_cards.json"
    if manual_file.is_file():
        try:
            m = json.loads(manual_file.read_text(encoding="utf-8"))
            for region, model in m.items():
                manual[("800100", region)] = (
                    zlib.compress(json.dumps(model, ensure_ascii=False).encode(), 9), now)
        except Exception:
            pass
    for (sid, region), (data, built) in manual.items():
        cur = rows.get(sid, (None, None, now))
        rows[sid] = ((data if region == "CN" else cur[0]),
                     (data if region == "JP" else cur[1]), built or now)

    if a.check:
        print(f"servant_cards: {len(rows)} 行（含手工 {len(MANUAL_SERVANTS)}）")
        return 0

    typ = con.execute("SELECT type FROM sqlite_master WHERE name='servant_cards'").fetchone()
    if typ:
        con.execute(f"DROP {typ[0].upper()} servant_cards")
    con.executescript("""
    DROP TABLE IF EXISTS servant_card_entities;
    CREATE TABLE servant_card_entities(
        id TEXT PRIMARY KEY, current_data BLOB, latest_data BLOB, built_at TEXT);
    CREATE VIEW servant_cards AS
        SELECT id, 'CN' AS region, current_data AS data, built_at
          FROM servant_card_entities WHERE current_data IS NOT NULL
        UNION ALL
        SELECT id, 'JP' AS region, latest_data AS data, built_at
          FROM servant_card_entities WHERE latest_data IS NOT NULL;
    CREATE TRIGGER IF NOT EXISTS servant_cards_update
      INSTEAD OF UPDATE ON servant_cards BEGIN
        UPDATE servant_card_entities SET current_data = NEW.data, latest_data = NEW.data
         WHERE id = NEW.id;
      END;
    """)
    con.executemany(
        "INSERT OR REPLACE INTO servant_card_entities VALUES (?,?,?,?)",
        [(sid, cur, latest, built) for sid, (cur, latest, built) in rows.items()])
    con.commit()
    print(f"servant_cards: {len(rows)} 行 → {DB}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
