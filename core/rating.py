# -*- coding: utf-8 -*-
"""欧非评级：出货率 ÷ 官方 1% → 评级 + 一句话说明。

所有卡的欧非评级和出货率颜色都只从这里取：
``rating(rate)`` 返回 (评级, 说明, 等级色)；等级色就是群排行的 PROGRESSIVE 纯色。
各卡模板统一用这个颜色（评级标签 + 出货率数字），不要再在各卡里写色值副本。
"""
from __future__ import annotations

TIERS = (
    (1.40, "冠位欧皇", "冠位指定级别的运气，人理都在为你让路。"),
    (1.20, "异闻带欧皇", "在错误的概率里活成了正确的样子。"),
    (1.05, "迦勒底欧皇", "被抑止力眷顾的御主。"),
    (0.95, "人理守护者", "标准出率，稳如人理定础。"),
    (0.85, "平稳保底", "不欧不非，圣晶石按计划燃烧。"),
    (0.70, "迦勒底非酋", "每次出金都要先打一场圣杯战争。"),
    (0.0, "终局非酋", "抽卡记录已被编入异闻带。"),
)

# 全 FGOUID 唯一的等级色表：每个等级一个纯色，按欧非程度递进。
# 群排行、抽卡记录、年记录、全部记录、时间轴、年终总结、档案共用。
PROGRESSIVE = {
    "终局非酋": "#800020",   # 勃艮第红（比 Oxblood 亮一档）
    "迦勒底非酋": "#D64545", # 红
    "平稳保底": "#FFFFFF",   # 白
    "人理守护者": "#FFF0C4", # 白中带金
    "迦勒底欧皇": "#E3C36B", # 金（原异闻带色）
    "异闻带欧皇": "#FFE17A", # 亮金（原冠位色）
    "冠位欧皇": "#4FC3F7",   # 亮蓝金：单色亮蓝（金交给徽章/卡框）
}


def _tier(rate: float) -> tuple[str, str]:
    """出货率（百分数）→ (评级, 说明)，官方基准 1%。"""
    ratio = (rate or 0) / 1.0
    for limit, name, desc in TIERS:
        if ratio >= limit:
            return name, desc
    return TIERS[-1][1], TIERS[-1][2]


def progressive(rate: float) -> str:
    """出货率 → 该等级的唯一颜色（兼容旧调用；所有卡片统一走 rating()）。

    每个等级一个纯色，不随文字位置变化；跨等级红 → 白 → 金递进。
    """
    return PROGRESSIVE.get(_tier(rate)[0], PROGRESSIVE["终局非酋"])


def rating(rate: float) -> tuple[str, str, str]:
    """统一评级入口：出货率（百分数）→ (评级, 说明, 等级色)。

    等级色与群排行完全一致；卡片不要自行另起色表。
    """
    name, desc = _tier(rate)
    return name, desc, progressive(rate)


# 无数据/尚无五星的特殊状态（不属于 7 档评级，仍由这里统一维护）
SPECIAL_COLORS = {
    "暂无记录": "#8FB6D9",
    "人理待续": "#8FB6D9",
}
