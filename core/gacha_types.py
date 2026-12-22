# -*- coding: utf-8 -*-
"""卡池分类与五星来源判定。

池类型（展示口径，友情点池仍内部排除）：
- 限定：短期限时、有 UP 从者的圣晶石池（不看到 UP 从者本身的获取方式）；
- 特殊：非福袋、无 UP、但有池内可获得从者名单的池（如 OTS/PV/英灵极点）；
- 福袋：付费石池（chargeStone）；
- 常驻：长期开放的剧情召唤链（Atlas 按剧情更新拆成多个 id，但属于同一常驻池）。
"""
from __future__ import annotations

KIND_LIMITED = "限定"
KIND_SPECIAL = "特殊"
KIND_BAG = "福袋"
KIND_NORMAL = "常驻"
KIND_FRIEND = "友情"
KIND_UNKNOWN = "未分类"


def is_story_pool(name: str) -> bool:
    """是否长期开放的剧情/常驻池。"""
    nm = (name or "").replace("\n", " ").strip()
    return "剧情召唤" in nm or "剧情池" in nm


def classify_pool(gtype: str, name: str, featured=None, available=None) -> str:
    """根据数据库字段判定池类型；调用方应优先传入已解析的集合。"""
    gtype = str(gtype or "")
    name = name or ""
    if gtype == "friendPoint":
        return KIND_FRIEND
    if gtype == "chargeStone" or "福袋" in name:
        return KIND_BAG
    if is_story_pool(name):
        return KIND_NORMAL
    feats = featured or ()
    avail = available or ()
    if not feats and avail:
        return KIND_SPECIAL
    return KIND_LIMITED


def source_for(kind: str, featured=None, available=None, sid: int = 0) -> str:
    """单个五星从者在某池中的来源标记：up/off/bag/normal/unknown。

    特殊池没有 UP，池内可获得从者按用户口径计入 up，池外计入 off。
    """
    sid = int(sid or 0)
    feats = featured or ()
    if kind == KIND_BAG:
        return "bag"
    if sid in feats:
        return "up"
    if kind == KIND_NORMAL:
        return "normal"
    if kind == KIND_SPECIAL:
        return "up" if sid in (available or ()) else "off"
    return "off" if feats else "unknown"
