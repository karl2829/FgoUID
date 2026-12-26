# -*- coding: utf-8 -*-
"""欧非评级：出货率 ÷ 官方 1% → 评级 + 一句话说明。

所有卡的欧非评级和出货率颜色都只从这里取：
``rating(rate)`` 返回 (评级, 说明, 等级色)；``style(rate)`` 返回渲染用的 CSS 声明
（普通等级为 ``color:#xxxxxx``，冠位欧皇为橙红→金文字渐变）。
各卡模板统一用 ``TIER_STYLE``（评级标签 + 出货率数字），不要再在各卡里写色值副本。
记录卡的「评级 + 百分比」放在同一个外层元素上，百分比用内层 span 控制字号；
渐变只加外层，不要分别给百分比再加渐变。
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

# 全 FGOUID 唯一的等级色表：普通等级一个纯色，按欧非程度递进。
# 群排行、抽卡记录、年记录、全部记录、时间轴、年终总结、档案共用。
PROGRESSIVE = {
    "终局非酋": "#800020",   # 勃艮第红（比 Oxblood 亮一档）
    "迦勒底非酋": "#D64545", # 红
    "平稳保底": "#FFFFFF",   # 白
    "人理守护者": "#FFF0C4", # 白中带金
    "迦勒底欧皇": "#C49435", # 深金（2026-12-26 调暗：和异闻带亮金拉开差距）
    "异闻带欧皇": "#F5D466", # 亮金（2026-12-26 下调一档：比 #FFF06B 柔和，仍明显亮于迦勒底深金）
    "冠位欧皇": "#4FC3F7",   # 兜底纯色（旧版；实际渲染用橙红→金渐变）
}

# 冠位欧皇专属文字渐变（群友最终参考：183deg，橙红 → 金）
TEXT_GRADIENTS = {
    "冠位欧皇": ("183deg", "#ff5a2a", "#fbe546"),
}


def _tier(rate: float) -> tuple[str, str]:
    """出货率（百分数）→ (评级, 说明)，官方基准 1%。"""
    ratio = (rate or 0) / 1.0
    for limit, name, desc in TIERS:
        if ratio >= limit:
            return name, desc
    return TIERS[-1][1], TIERS[-1][2]


def progressive(rate: float) -> str:
    """出货率 → 该等级的兜底纯色（兼容旧调用；渲染请用 style()）。

    每个等级一个纯色，不随文字位置变化；跨等级红 → 白 → 金递进。
    """
    return PROGRESSIVE.get(_tier(rate)[0], PROGRESSIVE["终局非酋"])


def rating(rate: float) -> tuple[str, str, str]:
    """评级数据入口：出货率（百分数）→ (评级, 说明, 兜底纯色)。

    渲染请用 :func:`style`；``color`` 仍保留给需要纯色兜底的旧调用/测试。
    """
    name, desc = _tier(rate)
    return name, desc, progressive(rate)


def style(rate: float) -> str:
    """渲染入口：出货率（百分数）→ 可直接放进 style 属性的 CSS 声明。

    普通等级返回 ``color:#xxxxxx``；冠位欧皇返回橙红→金文字渐变
    （``background:linear-gradient(183deg,#ff5a2a,#fbe546)`` +
    ``background-clip:text`` + ``color:transparent``）。
    """
    tier = _tier(rate)[0]
    g = TEXT_GRADIENTS.get(tier)
    if g:
        angle, c1, c2 = g
        # pytakumi 下 inline span 需要 inline-block 才吃 background-clip:text；
        # div 用 inline-block 也不会改变布局。
        return (f"display:inline-block;background:linear-gradient({angle},{c1},{c2});"
                "-webkit-background-clip:text;background-clip:text;color:transparent")
    return f"color:{PROGRESSIVE.get(tier, PROGRESSIVE['终局非酋'])}"


# 无数据/尚无五星的特殊状态（不属于 7 档评级，仍由这里统一维护）
SPECIAL_COLORS = {
    "暂无记录": "#8FB6D9",
    "人理待续": "#8FB6D9",
}
