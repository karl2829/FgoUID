#!/usr/bin/env python3
"""从者素材需求（fgo-wiki data/servant_materials.json → fgo.db.servant_materials）。

存储：``servant_materials(servant_id, skill_count, append_skill_count, data, synced_at)``
``data`` 保存三个素材字段（ascension/skill/append_skill）的 JSON；阶段/QP/回退地区
都在 data/counts 中，运行期只读。契约见 fgo-wiki ``rules/servant_materials.md``。
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
DEFAULT_WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
SCHEMA_VERSION = 1
SECTION_KEYS = ("ascension", "skill", "append_skill")


def validate_payload(payload: dict) -> list[str]:
    """契约最小校验：schema/从者条目/三字段/阶段结构。"""
    errs: list[str] = []
    if not isinstance(payload, dict):
        return ["payload 不是对象"]
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        errs.append(f"schema 版本不匹配：{payload.get('schema_version')}")
    items = payload.get("items")
    if not isinstance(items, dict) or not items:
        return errs + ["items 为空"]
    for sid, item in items.items():
        if not isinstance(item, dict):
            errs.append(f"{sid}: 条目不是对象")
            continue
        for key in ("skill_count", "append_skill_count"):
            if type(item.get(key)) is not int or item[key] < 0:
                errs.append(f"{sid}: {key} 非法")
        for key in SECTION_KEYS:
            sec = item.get(key)
            if not isinstance(sec, dict):
                errs.append(f"{sid}: 缺少 {key}")
                continue
            region = sec.get("region")
            stages = sec.get("stages")
            if region not in ("", "CN", "JP"):
                errs.append(f"{sid}.{key}: region 非法")
            if not isinstance(stages, list):
                errs.append(f"{sid}.{key}: stages 不是列表")
                continue
            for row in stages:
                if not isinstance(row, dict):
                    errs.append(f"{sid}.{key}: 阶段不是对象")
                    continue
                if type(row.get("stage")) is not int or type(row.get("qp")) is not int:
                    errs.append(f"{sid}.{key}: 阶段/qp 不是整数")
                if not isinstance(row.get("items"), list):
                    errs.append(f"{sid}.{key}: items 不是列表")
                    continue
                for it in row["items"]:
                    if (not isinstance(it, dict) or type(it.get("id")) is not int
                            or it["id"] <= 0 or type(it.get("amount")) is not int
                            or it["amount"] <= 0):
                        errs.append(f"{sid}.{key}: item 非法")
    return errs


def build_rows(payload: dict, synced_at: str | None = None) -> list[tuple]:
    synced_at = synced_at or time.strftime("%Y-%m-%dT%H:%M:%S%z")
    out = []
    for sid, it in (payload.get("items") or {}).items():
        data = {key: it[key] for key in SECTION_KEYS}
        out.append((str(sid), int(it.get("skill_count") or 0),
                    int(it.get("append_skill_count") or 0),
                    json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                    synced_at))
    return out


def _write_db(rows: list[tuple]) -> None:
    con = sqlite3.connect(DB)
    try:
        con.execute("DROP TABLE IF EXISTS servant_materials")
        con.execute("""
            CREATE TABLE servant_materials(
                servant_id TEXT PRIMARY KEY,
                skill_count INTEGER NOT NULL,
                append_skill_count INTEGER NOT NULL,
                data TEXT NOT NULL,
                synced_at TEXT NOT NULL
            )
        """)
        con.executemany(
            "INSERT OR REPLACE INTO servant_materials VALUES (?,?,?,?,?)", rows)
        con.commit()
    finally:
        con.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", type=Path, default=DEFAULT_WIKI)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    src = a.wiki / "data" / "servant_materials.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}")
        return 1
    try:
        payload = json.loads(src.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"✗ 读取失败 {src}: {e}")
        return 1
    errs = validate_payload(payload)
    if errs:
        print("✗ 从者素材需求契约校验失败：")
        for e in errs[:20]:
            print("  !", e)
        return 1
    rows = build_rows(payload)
    if a.check:
        print(f"servant_materials: {len(rows)} 行（未写库）")
        return 0
    _write_db(rows)
    print(f"servant_materials: {len(rows)} 行 → {DB}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
