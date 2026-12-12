# -*- coding: utf-8 -*-
"""欧非评级：出货率 ÷ 官方 1% → 评级 + 一句话说明。

抽卡记录卡和时间轴卡共用同一套阈值，避免两边说法不一致；
抽卡排行额外用 ``gradient()`` 的等级渐进色给整行数据上色。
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

# 等级渐进色（抽卡排行用）：同一等级内从暗到亮，跨等级从非酋红 → 欧皇金。
# 三个色标分别给「暗端 / 中间 / 亮端」，用 CSS linear-gradient 做文字渐进色。
GRADIENTS = {
    "终局非酋": ("#B33A3A", "#E85D5D", "#FF9A9A"),
    "迦勒底非酋": ("#C0522A", "#EE7C4E", "#FFB27A"),
    "平稳保底": ("#7C8A9C", "#AEBACB", "#DCE4EF"),
    "人理守护者": ("#3F80AA", "#7FB8E8", "#CDEBFF"),
    "迦勒底欧皇": ("#A07A22", "#D4A93A", "#F2D68C"),
    "异闻带欧皇": ("#C08A10", "#F5C542", "#FFE9A8"),
    "冠位欧皇": ("#D9A020", "#FFD86B", "#FFFBE0"),
}


def gradient(rate: float) -> str:
    """出货率 → 该等级的 CSS 文字渐进色（linear-gradient 值）。

    抽卡排行用它给同一行的数据上色：什么等级，整行数据就是什么颜色。
    """
    name = rating(rate)[0]
    stops = GRADIENTS.get(name) or GRADIENTS["终局非酋"]
    return "linear-gradient(90deg," + ",".join(stops) + ")"


def mid_color(rate: float) -> str:
    """等级渐进色的中间色（给纯色场景用）。"""
    name = rating(rate)[0]
    stops = GRADIENTS.get(name) or GRADIENTS["终局非酋"]
    return stops[1]


def rating(rate: float) -> tuple[str, str, str]:
    """出货率（百分数）→ (评级, 说明, 颜色)。官方基准 1%。"""
    ratio = (rate or 0) / 1.0
    for limit, name, desc, color in TIERS:
        if ratio >= limit:
            return name, desc, color
    return TIERS[-1][1], TIERS[-1][2], TIERS[-1][3]
