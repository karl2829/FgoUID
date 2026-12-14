#!/usr/bin/env python3
"""生成/更新卡池短名表 overrides/gacha_short.json。

卡片上只显示一行池名，原名太长放不下，所以给每个卡池维护一个短名：
- 本脚本按规则自动生成；
- 生成后可以手工改 JSON 里的任意条目（运行时会以 JSON 为准）。

用法：
    python tools/make_pool_short.py            # 只补缺失的
    python tools/make_pool_short.py --force    # 全部重算（会覆盖手工修改，慎用）
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PKG))

from core.poolname import short  # noqa: E402

DB = PKG / "data" / "fgo.db"
OUT = PKG / "overrides" / "gacha_short.json"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="全部重算，覆盖手工修改")
    args = ap.parse_args()

    old = {}
    if OUT.is_file():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            old = {}

    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        rows = list(con.execute(
            "SELECT id, name, featured FROM gacha_names GROUP BY id"))
        # 只把 5★ 当「UP 从者」：featured 里 4★ 常排在前面，用它会得到完全无关的短名
        names = {int(r[0]): (str(r[1] or ""), int(r[2] or 0)) for r in con.execute(
            "SELECT id, name_cn AS name, rarity FROM servant_entities WHERE cn_released=1")}
    finally:
        con.close()

    out = dict(old)
    added = 0
    for gid, gname, featured in rows:
        key = str(int(gid))
        if key in out and not args.force:
            continue
        up = ""
        try:
            ids = [int(x) for x in json.loads(featured or "[]")]
            five = [i for i in ids if names.get(i, ("", 0))[1] == 5]
            pick = (five or ids or [None])[0]
            if pick is not None:
                up = names.get(pick, ("", 0))[0]
        except Exception:
            pass
        out[key] = short(gname or "", up)
        added += 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    print(f"卡池短名表：{len(out)} 条（本次新增/更新 {added} 条）→ {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
