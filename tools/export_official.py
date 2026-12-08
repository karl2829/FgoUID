#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把官网公告清洗成 fgo-wiki 的数据文件（保留最近一年）。

用法：
    python3 tools/export_official.py                 # 抓官网 → 写 wiki data/official_announcements.json
    python3 tools/export_official.py --from-db       # 不抓网，用当前 fgouid.db 里的 news 行
    python3 tools/export_official.py --dry-run       # 只打印统计

产物：
    <wiki>/data/official_announcements.json
    {"schema_version":1,"built_at":...,"events":[...],"gacha":[...]}
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
WIKI = Path(os.environ.get("FGO_WIKI", "/home/mila/fgo-wiki"))
OUT = WIKI / "data" / "official_announcements.json"


def _rows_from_db(db_path: Path, days: int = 400) -> list[dict]:
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    try:
        rows = con.execute(
            "SELECT id,title,kind,ctime,start_at,end_at,img_url FROM news"
            " WHERE (ctime >= ? OR start_at >= ? OR end_at >= ?)"
            " ORDER BY ctime DESC", (cutoff, cutoff, cutoff)).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-db", action="store_true", help="不抓官网，用现有 fgouid.db")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--pages", type=int, default=12)
    ap.add_argument("--details", type=int, default=60)
    ap.add_argument("--db", default="", help="指定 news/fgouid 库路径（默认运行时库）")
    args = ap.parse_args()

    from core import news
    from core.official import split_records, within_year

    if not args.from_db:
        print(f"抓取官网公告 pages={args.pages} details={args.details} …")
        news.sync(pages=args.pages, details=args.details)

    db = Path(args.db) if args.db else Path(news.file(news.DB))
    rows = _rows_from_db(db)
    data = split_records(rows)
    print(f"公告行 {len(rows)} → 活动 {len(data['events'])} / 卡池 {len(data['gacha'])}")
    if args.dry_run:
        for r in data["events"][:5]:
            print("  E", r["id"], r["title"], r["start_at"], r["end_at"])
        for r in data["gacha"][:5]:
            print("  G", r["id"], r["title"], r["start_at"], r["end_at"])
        return 0

    OUT.parent.mkdir(parents=True, exist_ok=True)
    # 与已有文件合并：官网列表接口只给最近公告，靠每天累积才能保留一年
    old = {}
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            old = {}
    merged = {"events": {}, "gacha": {}}
    for key in ("events", "gacha"):
        for r in (old.get(key) or []) + data[key]:
            if r.get("id"):
                merged[key][str(r["id"])] = r
    for key in merged:
        merged[key] = [r for r in merged[key].values() if within_year(r)]
        merged[key].sort(key=lambda r: (r.get("start_at") or "9999-12-31", r.get("id") or ""))
    payload = {
        "schema_version": 1,
        "built_at": date.today().isoformat(),
        "source": "official",
        "events": merged["events"],
        "gacha": merged["gacha"],
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
