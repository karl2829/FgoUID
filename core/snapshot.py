# -*- coding: utf-8 -*-
"""年度快照：每年存一份五星「累计获得次数」，用于来年算年度增量。

游戏只给「累计次数」，没有分年明细，所以必须自己攒：
每次登录把当年的 totalGetNum 覆盖写入当年的快照，跨年后旧快照就固化成
上一年末的值，下一年用「当前值 − 上一年快照」就能精确算出今年新增几只。
"""
from __future__ import annotations

import time

from . import game_year

KEEP_YEARS = 3


def build(rep: dict) -> dict[str, int]:
    """从登录返回里取五星累计次数：{从者ID: totalGetNum}"""
    snap: dict[str, int] = {}
    for r in rep.get("userSvtCollection") or []:
        try:
            sid = int(r["svtId"])
            got = max(int(r.get("totalGetNum") or 0), int(r.get("getNum") or 0))
        except (TypeError, ValueError, KeyError):
            continue
        if got > 0:
            snap[str(sid)] = got
    return snap


def update(meta: dict, snap: dict[str, int], year: str | None = None,
           now: int | None = None) -> dict:
    """把本次快照写进 meta，并只保留最近 KEEP_YEARS 年。"""
    now = int(now or time.time())
    year = str(year or game_year.current_year(now))
    snaps = dict(meta.get("snapshots") or {})
    snaps[year] = dict(snap)
    for k in sorted(snaps)[:-KEEP_YEARS]:
        snaps.pop(k, None)
    meta["snapshots"] = snaps
    at = dict(meta.get("snapshots_at") or {})
    at[year] = now
    meta["snapshots_at"] = {k: v for k, v in at.items() if k in snaps}
    return meta


def summary(meta: dict) -> str:
    """给诊断用的描述。"""
    snaps = (meta or {}).get("snapshots") or {}
    ats = (meta or {}).get("snapshots_at") or {}
    if not snaps:
        return "无"
    parts = []
    for y in sorted(snaps):
        n = len(snaps.get(y) or {})
        ts = int(ats.get(y) or 0)
        when = time.strftime("%Y-%m-%d", time.localtime(ts)) if ts else "未记录"
        parts.append(f"{y}（{n} 只，{when} 更新）")
    return "　".join(parts)
