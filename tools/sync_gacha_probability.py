#!/usr/bin/env python3
"""抽卡概率规则同步（来自 fgo-wiki 机器契约，不直连 Atlas/Mooncell）。

数据源：``<wiki>/data/gacha_probability.json``（schema_version=1）

写入：
  * ``gacha_probability``：单行 JSON（id=1）+ schema_version/verified_at/synced_at

用法：python3 tools/sync_gacha_probability.py [--wiki /path/to/fgo-wiki]
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "fgo.db"
DEFAULT_WIKI = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
SCHEMA_VERSION = 1


def _validate(payload: dict) -> None:
    if not isinstance(payload, dict):
        raise ValueError("根节点不是对象")
    if int(payload.get("schema_version") or 0) != SCHEMA_VERSION:
        raise ValueError(f"schema_version 不是 {SCHEMA_VERSION}")
    pickup = payload.get("pickup_rates") or {}
    servant = pickup.get("servant") or {}
    for rarity in ("5", "4"):
        try:
            rate = float(servant[rarity]["1"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"缺少 pickup_rates.servant.{rarity}.1") from exc
        if not (0.0 < rate < 1.0):
            raise ValueError(f"pickup_rates.servant.{rarity}.1 非法")
    summon = payload.get("summon") or {}
    ten = summon.get("ten_pull") or {}
    try:
        draws = int(ten["total_draws"])
        cost = int(ten["cost_quartz"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("缺少 summon.ten_pull.total_draws/cost_quartz") from exc
    if draws <= 0 or cost <= 0:
        raise ValueError("十连抽数/圣晶石参数非法")
    pity = payload.get("pity") or {}
    if pity.get("target") != "featured_5star_servant" or int(pity.get("threshold_summons") or 0) <= 0:
        raise ValueError("缺少五星保底规则")
    if not isinstance(payload.get("sources"), list) or not payload.get("verified_at"):
        raise ValueError("缺少 sources/verified_at")
    if not isinstance(payload.get("unverified"), list):
        raise ValueError("缺少 unverified")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", type=Path, default=DEFAULT_WIKI)
    args = ap.parse_args()
    src = args.wiki / "data" / "gacha_probability.json"
    if not src.is_file():
        print(f"✗ 找不到 {src}\n  先在 wiki 里生成/提交：data/gacha_probability.json")
        return 1
    try:
        payload = json.loads(src.read_text(encoding="utf-8"))
        _validate(payload)
    except (OSError, ValueError, TypeError) as exc:
        print(f"✗ 抽卡概率契约无效：{exc}")
        return 1

    verified_at = str(payload.get("verified_at") or "")
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    con = sqlite3.connect(DB)
    try:
        con.execute("""CREATE TABLE IF NOT EXISTS gacha_probability(
            id INTEGER PRIMARY KEY CHECK(id = 1),
            schema_version INTEGER NOT NULL,
            verified_at TEXT,
            data TEXT NOT NULL,
            synced_at INTEGER
        )""")
        con.execute(
            "INSERT OR REPLACE INTO gacha_probability"
            "(id, schema_version, verified_at, data, synced_at) VALUES (1,?,?,?,?)",
            (SCHEMA_VERSION, verified_at, data, int(time.time())))
        con.commit()
    finally:
        con.close()
    print(f"抽卡概率契约来自 wiki：verified_at={verified_at or '-'} "
          f"（{len(data)} 字节）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
