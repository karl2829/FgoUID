# -*- coding: utf-8 -*-
"""欧非评级：出货率 ÷ 官方 1% → 评级 + 一句话说明。

抽卡记录卡和时间轴卡共用同一套阈值，避免两边说法不一致；
抽卡排行额外用 ``progressive()`` 的等级色给整行数据上色（每个等级一个纯色）。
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

# 抽卡排行的等级色：每个等级只有一个纯色，按欧非程度递进：
# 红得发黑 → 红中带紫 → 白里一丝红 → 白中有金 → 金 → 亮金。
# 欧皇三段是「暗金 → 正常金 → 亮金」，整体只围绕红 / 白 / 金三种基色。
PROGRESSIVE = {
    "终局非酋": "#800020",   # 勃艮第红（比 Oxblood 亮一档）
    "迦勒底非酋": "#D64545", # 红
    "平稳保底": "#FFFFFF",   # 白
    "人理守护者": "#FFF0C4", # 白中带金
    "迦勒底欧皇": "#E3C36B", # 金（原异闻带色）
    "异闻带欧皇": "#FFE17A", # 亮金（原冠位色）
    "冠位欧皇": "#5BD6FF",   # 蓝金：亮蓝填充 + 金色描边/金边渐变
}


# 特殊档位的描边（色, 线宽）：冠位=粗金边蓝金，终局=暗红边勃艮第红。
STROKES = {
    "终局非酋": ("#B03A55", "0.5px"),
    "冠位欧皇": ("#FFE066", "1.2px"),
}

# 冠位额外加一层「金→蓝→金」渐变填充，让金元素更多、更闪。
SHINE = {
    "冠位欧皇": ("linear-gradient(90deg,#FFD86B 0%,#FFE9A8 12%,"
                "#5BD6FF 36%,#5BD6FF 64%,#FFE9A8 88%,#FFD86B 100%)"),
}


def progressive(rate: float) -> str:
    """出货率 → 该等级的唯一颜色（抽卡排行用）。

    每个等级一个纯色，不随文字位置变化；跨等级红 → 白 → 金递进。
    """
    return PROGRESSIVE.get(rating(rate)[0], PROGRESSIVE["终局非酋"])


def stroke(rate: float) -> tuple[str, str]:
    """该等级的（描边色, 线宽）；普通档返回空串。"""
    return STROKES.get(rating(rate)[0], ("", ""))


def shine(rate: float) -> str:
    """该等级的金边渐变填充（目前只有冠位）；普通档返回空串。"""
    return SHINE.get(rating(rate)[0], "")


def rating(rate: float) -> tuple[str, str, str]:
    """出货率（百分数）→ (评级, 说明, 颜色)。官方基准 1%。"""
    ratio = (rate or 0) / 1.0
    for limit, name, desc, color in TIERS:
        if ratio >= limit:
            return name, desc, color
    return TIERS[-1][1], TIERS[-1][2], TIERS[-1][3]
