# -*- coding: utf-8 -*-
"""游戏年度边界（跨年以新年卡池开池时刻为准，不是自然年 1 月 1 日）。

规则：
  * 年度 year = [新年{year} 卡池最早开池时间, 新年{year+1} 卡池最早开池时间)
  * 从 ``gacha_names`` 的 CN 行读取 ``新年{year}...`` 的最早 ``started_at``；
  * 取不到记录时回退到 ``year-1`` 年 12-29 00:00（2026-12-29 开新年2027 起，
    旧的固定 12-30/12-31 边界废弃；后续年份开池日变化时改这里与测试）。
"""
from __future__ import annotations

import re
import time

from . import db

YEAR_PREFIX = "新年"
FALLBACK_MONTH = 12
FALLBACK_DAY = 29
_YEAR_RE = re.compile(r"^\s*新年\s*(\d{4})")


def _parse_year(name: object) -> int | None:
    m = _YEAR_RE.match(str(name or ""))
    if not m:
        return None
    try:
        return int(m.group(1))
    except (TypeError, ValueError):
        return None


def newyear_starts() -> dict[int, int]:
    """从 gacha_names 取各年度新年卡池最早开池时间戳：{year: ts}。"""
    out: dict[int, int] = {}
    try:
        con = db._conn()
        try:
            rows = con.execute(
                "SELECT name, started_at FROM gacha_names"
                " WHERE COALESCE(region, 'CN') = 'CN'"
                " AND name LIKE '新年%' AND started_at > 0").fetchall()
        finally:
            con.close()
    except Exception:
        return out
    for row in rows:
        year = _parse_year(row[0])
        try:
            ts = int(row[1] or 0)
        except (TypeError, ValueError):
            continue
        if year and ts > 0 and (year not in out or ts < out[year]):
            out[year] = ts
    return out


def _fallback_start(year: int) -> int:
    return int(time.mktime((int(year) - 1, FALLBACK_MONTH, FALLBACK_DAY,
                            0, 0, 0, 0, 0, -1)))


def year_start(year: int, starts: dict[int, int] | None = None) -> int:
    """年度 year 的起点时间戳；无新年池记录时回退 12-29 00:00。"""
    y = int(year)
    table = newyear_starts() if starts is None else starts
    ts = table.get(y)
    return int(ts) if ts else _fallback_start(y)


def year_bounds(year: int, starts: dict[int, int] | None = None) -> tuple[int, int]:
    """年度 year 的 [start, end) 时间戳。"""
    y = int(year)
    table = newyear_starts() if starts is None else starts
    return year_start(y, table), year_start(y + 1, table)


def year_of(ts: int, starts: dict[int, int] | None = None) -> int:
    """时间戳所属游戏年度；0/非法返回 0。"""
    try:
        value = int(ts)
    except (TypeError, ValueError):
        return 0
    if value <= 0:
        return 0
    table = newyear_starts() if starts is None else starts
    try:
        cal = time.localtime(value).tm_year
    except (OverflowError, OSError, ValueError):
        return 0
    if value >= year_start(cal + 1, table):
        return cal + 1
    return cal


def current_year(now: float | int | None = None,
                 starts: dict[int, int] | None = None) -> int:
    return year_of(int(time.time() if now is None else now), starts)


def month_key(ts: int, starts: dict[int, int] | None = None) -> str:
    """时间戳 → 统计月份键；12 月底的新年池数据归到次年 01 月。"""
    try:
        value = int(ts)
    except (TypeError, ValueError):
        return ""
    if value <= 0:
        return ""
    year = year_of(value, starts)
    if not year:
        return ""
    try:
        lt = time.localtime(value)
    except (OverflowError, OSError, ValueError):
        return ""
    if lt.tm_year + 1 == year:
        return f"{year}-01"
    return f"{lt.tm_year}-{lt.tm_mon:02d}"
