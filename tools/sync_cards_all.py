#!/usr/bin/env python3
"""从者卡（单行存储，无区服副本）。

存储：servant_card_entities(id, current_data, latest_data)
数据源：fgo-wiki/data/servant_cards.json（CN/JP 两个投影；JP-only 试译投影 CN_TL）。
current_data 优先官方 CN，其次 CN_TL；latest_data 始终 JP 原文。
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


def _art_urls(wiki: Path, region: str, sid: str) -> list[str]:
    """从 wiki raw 取该区服的立绘池：四张再临 + 全部灵衣。"""
    p = wiki / "raw" / "servants" / region / f"{sid}.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []
    cg = ((data.get("extraAssets") or {}).get("charaGraph") or {})
    out: list[str] = []
    asc = cg.get("ascension") or {}
    for k in sorted(asc, key=lambda x: int(x) if str(x).isdigit() else 99):
        u = asc.get(k)
        if isinstance(u, str) and u:
            out.append(u)
    for u in (cg.get("costume") or {}).values():
        if isinstance(u, str) and u:
            out.append(u)
    return list(dict.fromkeys(out))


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
    manual: dict[tuple[str, str], tuple[bytes, str]] = {}

    now = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    rows = {}
    for sid, it in items.items():
        if sid in MANUAL_SERVANTS:
            continue
        regions = it.get("regions") or {}
        if not regions:
            continue
        current = regions.get("CN") or regions.get("CN_TL")
        latest = regions.get("JP")
        if current:
            current = dict(current)
            # CN_TL 是日服 raw 的中文试译投影：图标/立绘池仍取 JP raw
            asset_region = "JP" if current.get("translated") else "CN"
            current["art_urls"] = _art_urls(a.wiki, asset_region, sid)
        if latest:
            latest = dict(latest)
            latest["art_urls"] = _art_urls(a.wiki, "JP", sid)
        rows[sid] = (zlib.compress(json.dumps(current, ensure_ascii=False).encode(), 9)
                     if current else None,
                     zlib.compress(json.dumps(latest, ensure_ascii=False).encode(), 9)
                     if latest else None,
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
    if typ:                       # 旧库残留的 servant_cards 视图/表，迁移时清掉
        con.execute(f"DROP {typ[0].upper()} servant_cards")
    con.executescript("""
    DROP TABLE IF EXISTS servant_card_entities;
    CREATE TABLE servant_card_entities(
        id TEXT PRIMARY KEY, current_data BLOB, latest_data BLOB, built_at TEXT);
    """)
    con.executemany(
        "INSERT OR REPLACE INTO servant_card_entities VALUES (?,?,?,?)",
        [(sid, cur, latest, built) for sid, (cur, latest, built) in rows.items()])
    con.commit()
    print(f"servant_cards: {len(rows)} 行 → {DB}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
