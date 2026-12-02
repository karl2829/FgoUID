# -*- coding: utf-8 -*-
"""欧非评级：出货率 ÷ 官方 1% → 评级 + 一句话说明。

抽卡记录卡和时间轴卡共用同一套阈值，避免两边说法不一致。
"""
from __future__ import annotations

TIERS = (
    (1.40, "冠位欧皇", "冠位指定级别的运气，人理都在为你让路。", "#FFE9A8"),
    (1.20, "异闻带欧皇", "在错误的概率里活成了正确的样子。", "#F7E7B6"),
    (1.05, "迦勒底欧皇", "被抑止力眷顾的御主。", "#EFD58C"),
    (0.95, "人理守护者", "标准出率，稳如人理定础。", "#D8E3F0"),
    (0.85, "平稳保底", "不欧不非，圣晶石按计划燃烧。", "#B7C2D2"),
    (0.70, "迦勒底非酋", "每次出金都要先打一场圣杯战争。", "#F0A87C"),
    (0.0, "终局非酋", "抽卡记录已被编入异闻带。", "#EE8A8A"),
)


def rating(rate: float) -> tuple[str, str, str]:
    """出货率（百分数）→ (评级, 说明, 颜色)。官方基准 1%。"""
    ratio = (rate or 0) / 1.0
    for limit, name, desc, color in TIERS:
        if ratio >= limit:
            return name, desc, color
    return TIERS[-1][1], TIERS[-1][2], TIERS[-1][3]
