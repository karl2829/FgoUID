# -*- coding: utf-8 -*-
"""个人数据卡片的统一时间戳。

规则：
- 第一行：卡片生成日期（本地时区，`YYYY-MM-DD　周X`）
- 第二行：数据截至时间，**必须带年月日**（`YYYY-MM-DD HH:MM`）
- 超过 24 小时：模板给 `at` 加 `warn` 类，显示琥珀色提示数据较旧
"""
from __future__ import annotations

from datetime import datetime

STALE_SECONDS = 24 * 3600
WEEK = "一二三四五六日"


def labels(saved_at: int | str | None = 0, now: datetime | None = None) -> tuple[str, str, bool]:
    """返回 (生成日期, 数据截至, 是否超过 24 小时)。"""
    now = now or datetime.now()
    today = now.strftime("%Y-%m-%d") + "　周" + WEEK[now.weekday()]
    try:
        ts = int(saved_at or 0)
    except (TypeError, ValueError):
        ts = 0
    if ts <= 0:
        return today, "上次同步", True
    d = datetime.fromtimestamp(ts)
    return today, d.strftime("%Y-%m-%d %H:%M"), (now - d).total_seconds() > STALE_SECONDS


def cls(saved_at: int | str | None = 0, now: datetime | None = None) -> str:
    """模板 class：旧数据返回 ``warn``，否则空串。"""
    return "warn" if labels(saved_at, now)[2] else ""
