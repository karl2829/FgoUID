# -*- coding: utf-8 -*-
"""展示层：职阶/特性/特攻条目的中文名统一。

数据表里 `class_cn` 对特殊职阶给的是英文（Alterego/MoonCancer/Pretender/Beast…），
特性/特攻条目的 name 也有 `Alterego或MoonCancer`、`Saber职阶从者`、`id:10062` 这类
原始 key。这里只做**显示层**翻译，不改库、不改查询 key；原始英文名仍可查询。
"""
from __future__ import annotations

_CLASS_CN = {
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗杀者", "berserker": "狂战士",
    "alterego": "他人格",
    "mooncancer": "月之癌",
    "pretender": "伪装者",
    "foreigner": "降临者",
    "avenger": "复仇者",
    "ruler": "裁定者",
    "shielder": "盾兵",
    "beast": "兽",
}

_TRAIT_NAME_CN = {
    "alterego": "他人格",
    "mooncancer": "月之癌",
    "pretender": "伪装者",
    "foreigner": "降临者",
    "alterego或mooncancer": "他人格或月之癌",
    "saber职阶从者": "剑士职阶从者",
    "冠位caster": "冠位魔术师",
}


def class_cn(cls: str, label: str = "") -> str:
    """返回职阶显示名。cls 是内部 key（如 alterEgo / moonCancer），label 是表里的 class_cn。

    - 特殊职阶按内部 key 一律给中文；
    - Beast / BeastⅡ / Beast(…) 等保持子类编号，只把 Beast 前缀换成「兽」；
    - 其余保留 label（如「U-奥尔加玛丽(UnBeast)」这类专名）。
    """
    key = str(cls or "").strip().lower()
    s = str(label or "")
    if key in _CLASS_CN:
        return _CLASS_CN[key]
    if s.startswith("Beast"):
        return "兽" + s[5:]
    if s == "冠位Caster":
        return "冠位魔术师"
    return s


def trait_name(name: str) -> str:
    """特性/特攻条目名的显示翻译（保持原始 key 供查询）。"""
    s = str(name or "")
    low = s.lower()
    if low in _TRAIT_NAME_CN:
        return _TRAIT_NAME_CN[low]
    if s.startswith("Beast"):
        return "兽" + s[5:]
    return s


def is_unresolved_id(name: str) -> bool:
    """`id:10062` 这类未核实的内部目标 key（没有中文名，索引里不展示）。"""
    return str(name or "").lower().startswith("id:")
