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
    """按月聚合，**只出确定准确的部分**。

    能确定的范围（实测）：
      * 每月五星：``userSvtCollection.createdAt``，覆盖全部历史（含已卖掉的）
      * 每月抽数：``userGachaDrawHistory.createdAt``，游戏只保留约 60 天，
        所以只有最近 1~2 个月准；更早的月份不给抽数，也不去猜

    返回 {} 表示完全没数据。
    """
    model = model or {}
    meta = meta or {}

    # ---- 五星（全历史）----
    fives_by: dict[str, int] = {}
    mf = model.get("monthly_five") or {}
    if mf:
        for mo, n in mf.items():
            fives_by[str(mo)] = int(n or 0)
    else:
        for g in model.get("grid") or []:
            mo = _month_of(g.get("ts") or 0)
            if mo:
                fives_by[mo] = fives_by.get(mo, 0) + int(g.get("count") or 1)

    # ---- 抽数（只有逐抽记录覆盖的月份）----
    draws_by: dict[str, int] = {}
    hist = ((meta.get("sync") or {}).get("hist") or {})
    for rows in hist.values():
        for r in rows or []:
            try:
                ts = int(r[2])
            except (IndexError, TypeError, ValueError):
                continue
            mo = _month_of(ts)
            if mo:
                draws_by[mo] = draws_by.get(mo, 0) + 1

    if not fives_by and not draws_by:
        return {}

    # 时间轴：五星全历史（最多 24 个月），抽数只在覆盖范围内出现
    all_months = sorted(set(fives_by) | set(draws_by))
    axis = all_months[-24:] if len(all_months) > 24 else all_months
    # 补齐中间空月
    if axis:
        filled, y, m = [], int(axis[0][:4]), int(axis[0][5:])
        end = (int(axis[-1][:4]), int(axis[-1][5:]))
        while (y, m) <= end:
            filled.append(f"{y:04d}-{m:02d}")
            m += 1
            if m == 13:
                y, m = y + 1, 1
        axis = filled[-24:]

    rows = []
    for mo in axis:
        d = draws_by.get(mo)
        f = fives_by.get(mo, 0)
        rows.append({
            "month": mo, "five": f,
            "draws": d,                      # None = 这个月没有逐抽记录，不给数字
            "rate": (f / d * 100) if d else None,
        })

    draw_months = [r["month"] for r in rows if r["draws"] is not None]
    five_months = [r["month"] for r in rows if r["five"]]
    return {
        "rows": rows,
        "total_five": sum(r["five"] for r in rows),
        "draw_total_known": sum(r["draws"] or 0 for r in rows),
        "five_span": (f"{rows[0]['month']} ~ {rows[-1]['month']}" if rows else ""),
        "draw_span": (f"{draw_months[0]} ~ {draw_months[-1]}" if draw_months else ""),
        "max_five": max([r["five"] for r in rows] + [1]),
        "max_draws": max([r["draws"] or 0 for r in rows] + [1]),
        "draws_known": bool(draw_months),
        "five_known": bool(five_months),
        "cumulative": {
            "draws": int(model.get("draws") or 0),
            "five": int(model.get("coll_five") or model.get("five") or 0),
        },
    }
