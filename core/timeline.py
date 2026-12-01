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

MONTHS = 12          # 只展示最近一年
NON_GACHA_FIVE = 4   # 非抽卡获得的五星（自选/赠送/兑换），和抽卡记录同口径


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


def _rate(model: dict) -> float:
    """累计出货率：和「抽卡记录」卡完全同口径。

    = (五星总数 - 福袋五星 - 非抽卡五星) / 石抽数
    直接用 model["rate"]（那边算好的），拿不到才自己按同公式算。
    """
    r = model.get("rate")
    if isinstance(r, (int, float)) and r:
        return float(r)
    coll = int(model.get("coll_five") or 0)
    bag = int(model.get("bag_five") or 0)
    stone = int(model.get("stone_draws") or 0)
    pure = max(coll - bag - NON_GACHA_FIVE, 1)
    return (pure / stone * 100) if stone else 0.0


def build(model: dict, meta: dict | None = None, months: int = MONTHS) -> dict:
    """按月统计五星（全历史），窗口取最近一年。

    只出确定准确的数据：五星获得时间来自 ``userSvtCollection.createdAt``，
    覆盖全部历史且含已卖掉的；抽数游戏只保留约 60 天，所以不画、不猜。
    """
    model = model or {}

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

    if not fives_by:
        return {}

    axis = _recent_months(months)
    rows = [{"month": mo, "five": fives_by.get(mo, 0)} for mo in axis]
    top = max(rows, key=lambda r: r["five"]) if rows else {"month": "", "five": 0}
    return {
        "rows": rows,
        "span": f"{rows[0]['month']} ~ {rows[-1]['month']}",
        "window_total": sum(r["five"] for r in rows),
        "max_five": max([r["five"] for r in rows] + [1]),
        "best_month": top["month"],
        "best_five": top["five"],
        "active_months": len([r for r in rows if r["five"]]),
        "cumulative": {
            "five": int(model.get("coll_five") or model.get("five") or 0),
            "draws": int(model.get("draws") or 0),
            "rate": _rate(model),
        },
    }
