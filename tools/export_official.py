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
import re
import sqlite3
import sys
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
WIKI = Path(os.environ.get("FGO_WIKI", str(Path.home() / "fgo-wiki"))).expanduser()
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


def merge_records(old: dict, data: dict, current_ids: set[str]) -> dict[str, dict]:
    """合并新数据与旧归档。

    旧归档里仍在本次 news 源行集合中的 ID，如果本次分类不再收录（如旧版误收的
    PV/维护预告），必须随本次导出移除；源库已裁剪、不在 current_ids 里的旧条目
    继续保留，用来凑满一年历史数据。
    """
    merged: dict[str, dict] = {"events": {}, "gacha": {}}
    for key in ("events", "gacha"):
        for r in old.get(key) or []:
            rid = str(r.get("id") or "")
            if rid and rid not in current_ids:
                merged[key][rid] = r
        for r in data[key]:
            rid = str(r.get("id") or "")
            if rid:
                merged[key][rid] = r
    return merged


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

    # 列表接口的正文是截断的：缺日期的公告补抓详情页，避免官网有日期而我们丢数据
    filled = 0
    for row in rows:
        if row.get("start_at") and row.get("img_url"):
            continue
        html = news.fetch_detail(str(row.get("id") or ""))
        if not html:
            continue
        plain = re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", html))
        plain = plain.replace("&nbsp;", " ")
        try:
            sched = news.pick_main_range(news.parse_schedule(plain))
            if sched:
                row["start_at"] = sched["start"]
                row["end_at"] = sched["end"]
            elif not row.get("start_at"):
                st, en = news.parse_span(plain, row.get("ctime") or "")
                row["start_at"], row["end_at"] = st, en
        except (ValueError, TypeError) as e:
            print(f"  ⚠ 详情解析跳过 {row.get('id')}: {e}")
        if not row.get("img_url"):
            for u in re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html):
                if u.startswith("//"):
                    u = "https:" + u
                if u.startswith("http") and "hdslb" in u:
                    row["img_url"] = u
                    break
        filled += 1
        time.sleep(0.8)
    if filled:
        print(f"补抓详情 {filled} 条（补日期/横幅）")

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
    current_ids = {str(r.get("id")) for r in rows if r.get("id")}
    merged = merge_records(old, data, current_ids)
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
