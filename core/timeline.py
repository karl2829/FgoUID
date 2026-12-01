# -*- coding: utf-8 -*-
"""抽卡时间轴：按月统计「抽数 / 五星 / 出货率」。

数据来源（按精度从高到低）：
  1. ``meta.sync.hist`` —— 每个卡池的逐抽记录（giftType/objectId/createdAt），
     只有新版同步的账号才有，能精确到天
  2. ``model.pools[].last_ts`` + ``draws`` —— 老账号只有「卡池最后抽取时间 + 抽数」，
     按最后抽取时间归月（近似，误差集中在跨月卡池）
  3. ``model.grid[].ts`` —— 五星获得时间，精确

游戏端 ``userGachaDrawLog`` 只保留约 60 天，所以更早的数据只能靠卡池汇总。
"""
from __future__ import annotations

import time
from collections import defaultdict

MONTHS = 12          # 展示最近 12 个月


def _month_of(ts: int) -> str:
    try:
        return time.strftime("%Y-%m", time.localtime(int(ts)))
    except (ValueError, OSError):
        return ""


def _recent_months(n: int = MONTHS) -> list[str]:
    now = time.localtime()
    y, m = now.tm_year, now.tm_mon
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))


def build(model: dict, meta: dict | None = None, months: int = MONTHS) -> dict:
    """返回时间轴模型。

    只有「逐抽记录覆盖了总抽数」时才认为数据可信并出图；
    否则返回 ``{"insufficient": True, ...}``，调用方只提示重新同步，不画图。
    """
    model = model or {}
    meta = meta or {}
    draws_by = defaultdict(int)
    fives_by = defaultdict(int)
    exact = False

    # ① 逐抽记录（最准）
    hist = ((meta.get("sync") or {}).get("hist") or {})
    hist_rows = 0                      # 真正的逐抽条数（不含卡池兜底）
    for rows in hist.values():
        for r in rows or []:
            try:
                ts = int(r[2])
            except (IndexError, TypeError, ValueError):
                continue
            mo = _month_of(ts)
            if mo:
                draws_by[mo] += 1
                hist_rows += 1
                exact = True

    # ② 卡池汇总兜底
    if not exact:
        for p in model.get("pools") or []:
            ts = p.get("last_ts") or 0
            n = int(p.get("draws") or 0)
            mo = _month_of(ts)
            if mo and n:
                draws_by[mo] += n

    # ③ 五星：优先用同步时算好的按月汇总（含已卖掉的），老档案退回 grid
    mf = model.get("monthly_five") or {}
    if mf:
        for mo, n in mf.items():
            fives_by[mo] += int(n or 0)
    else:
        for g in model.get("grid") or []:
            mo = _month_of(g.get("ts") or 0)
            if mo:
                fives_by[mo] += int(g.get("count") or 1)

    # 数据完整性：逐抽记录的总数要能对上总抽数（差 2% 以内）
    hist_total = hist_rows
    expected = int(model.get("draws") or 0)
    ok = bool(exact) and hist_total > 0 and (
        expected == 0 or hist_total >= expected * 0.98)
    if not ok:
        return {"insufficient": True, "hist_total": hist_total, "expected": expected}

    if not draws_by and not fives_by:
        return {}

    # 固定看最近 12 个月（再往前柱子会挤成线，意义不大）
    axis = _recent_months(months)
    earliest = min([m for m in draws_by] + [m for m in fives_by] + axis)

    rows = []
    for mo in axis:
        d = draws_by.get(mo, 0)
        f = fives_by.get(mo, 0)
        rows.append({"month": mo, "draws": d, "five": f,
                     "rate": (f / d * 100) if d else 0.0})

    total_draws = sum(r["draws"] for r in rows)
    total_five = sum(r["five"] for r in rows)
    return {
        "rows": rows,
        "total_draws": total_draws,
        "total_five": total_five,
        "rate": (total_five / total_draws * 100) if total_draws else 0.0,
        "exact": exact,
        "max_draws": max([r["draws"] for r in rows] + [1]),
        "max_five": max([r["five"] for r in rows] + [1]),
        "span": f"{rows[0]['month']} ~ {rows[-1]['month']}",
        "active_months": len([r for r in rows if r["draws"]]),
    }
