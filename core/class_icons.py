# -*- coding: utf-8 -*-
"""职阶图标统一入口。

唯一规范素材：``assets/cls_<key>.png``（金）、``assets/cls_<key>_silver.png``、
``assets/cls_<key>_bronze.png``，统一为官方菱形职阶徽章，来自解包
``DownloadClassIconsAtlas`` 切片（``tools/make_class_icons.py``）；``assets/cls_unknown.png``
是未知/未定位问号占位（解包暂无官方 unknown 切片，缺图时提醒维护者补充）。
所有卡片/模块不要自己拼 ``cls_<原始职阶>.png``，一律先经这里归一化并做存在性兜底。
"""
from __future__ import annotations

import re
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent
ASSETS = PKG / "assets"

# 标准/特殊职阶 + 未知
CANONICAL_CLASSES = {
    "saber", "archer", "lancer", "rider", "caster", "assassin", "berserker",
    "shielder", "ruler", "alterego", "avenger", "mooncancer", "foreigner",
    "pretender", "beast",
}

# 非标准职阶 → 规范职阶；未命中的原始值按「未知」兜底。
CLASS_ALIASES = {
    "loregrandcaster": "caster",
    "grandcaster": "caster",
}


def normalize_class(raw: object) -> str:
    """任意职阶写法 → 规范图标 key。

    - 所有 ``Beast*``（BeastIV / BeastEresh / Beasta / …）→ ``beast``
    - ``loreGrandCaster`` / ``grandCaster`` → ``caster``（普通职阶图标；冠位专用图标另走
      ``grand_view`` 的 Atlas 冠位图标）
    - ``UnBeast`` / ``U-OlgaMarie*`` → ``unknown``（避免误用兽阶图标）
    - 其它未知值 → ``unknown``
    """
    s = re.sub(r"[^a-z0-9]", "", str(raw or "").lower())
    if not s:
        return "unknown"
    if s.startswith("beast"):
        return "beast"
    if s.startswith("unbeast") or "uolga" in s:
        return "unknown"
    if s in CLASS_ALIASES:
        return CLASS_ALIASES[s]
    return s if s in CANONICAL_CLASSES else "unknown"


def tier_for_rarity(rarity: object) -> str:
    """稀有度 → 职阶图标档位：4/5★ 金、3★ 银、其余铜；未给稀有度默认金。"""
    if rarity is None:
        return "gold"
    try:
        r = int(rarity)
    except (TypeError, ValueError):
        return "gold"
    if r >= 4:
        return "gold"
    if r == 3:
        return "silver"
    return "bronze"


def icon_name(raw_cls: object, rarity: object = None, *, tier: str | None = None) -> str:
    """返回 ``assets/`` 下实际存在的职阶图标文件名（不含目录）。"""
    key = normalize_class(raw_cls)
    if key == "unknown":
        return "cls_unknown.png"
    t = tier if tier in ("gold", "silver", "bronze") else tier_for_rarity(rarity)
    candidates = (
        f"cls_{key}.png" if t == "gold" else f"cls_{key}_{t}.png",
        f"cls_{key}.png",
        "cls_unknown.png",
    )
    for name in candidates:
        if (ASSETS / name).is_file():
            return name
    return "cls_unknown.png"
