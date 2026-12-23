# -*- coding: utf-8 -*-
"""我的道具：个人登录快照中的持有道具清单。

数据来源：
  * ``meta.items_raw``：同步/导入时从 ``rep.userItem`` 落盘的 ``{itemId: num}``（只存 >0）；
  * ``model.base``：``userGame`` 的 QP / 免费石 / 付费石 / 魔力棱镜 / 稀有魔力棱镜，
    作为虚拟道具并入；
  * ``data/fgo.db::item_names``：道具名称（CN 优先、JP 兜底）、``type`` 分类、``icon``。

只读快照与本地 wiki 数据，不写库、不联网。只展示数量 > 0 的道具；
当前展示 4 个分组（货币与资源 / 消耗品 / 兑换与选择券 / 强化素材），
从者硬币、活动与道具、未收录及未映射类型不展示，组内按重要度/类型排序。
"""
from __future__ import annotations

import hashlib
import sqlite3
from collections import defaultdict

from .db import DB_PATH

# itemId -> model.base 字段（userGame 货币）
VIRTUAL_BASE = {
    "1": "qp",
    "2": "free_stone",
    "3": "mana",
    "6": "charge_stone",
    "18": "rare_pri",
}
VIRTUAL_NAMES = {
    "2": "圣晶石（免费）",
    "6": "圣晶石（付费）",
}
# 图标别名：圣晶片 id 11 的官方 icon 曾变成「2倍!!」活动宣传图，改用 id 16 的图标
ICON_ID_ALIAS = {"11": 16}

# 展示分组（由官方 item_names.type 映射）；按用户确认顺序输出，未列入不展示
GROUP_META = {
    "currency": ("货币与资源", 10),
    "consumable": ("消耗品", 20),
    "exchange": ("兑换与选择券", 30),
    "material": ("强化素材", 40),
    # 隐藏分组：不参与展示/计数（保留映射便于后续再启）
    "servant": ("从者硬币", 90),
    "event": ("活动与道具", 91),
    "uncollected": ("未收录", 92),
}
VISIBLE_GROUPS = ("currency", "consumable", "exchange", "material")
TYPE_GROUP = {
    "qp": "currency", "stone": "currency", "chargeStone": "currency",
    "aniplexPlusChargeStone": "currency", "stoneFragments": "currency",
    "mana": "currency", "rarePri": "currency", "purePri": "currency",
    "purePriShopReset": "currency", "friendPoint": "currency",
    "gachaTicket": "currency", "anonymous": "currency", "stormpod": "currency",
    "revivalItem": "currency",
    "skillLvUp": "material", "tdLvUp": "material", "commandCardPrmUp": "material",
    "boostItem": "material", "friendshipUpItem": "material",
    "classBoardResetItem": "material",
    "apRecover": "consumable", "apAdd": "consumable", "continueItem": "consumable",
    "battleItem": "consumable", "rpAdd": "consumable",
    "svtCoin": "servant", "exchangeSvtCoin": "servant",
    "itemSelect": "exchange",
    "eventItem": "event", "eventPoint": "event", "costumeRelease": "event",
    "tradeAp": "event", "reduceTradeTime": "event", "dice": "event",
    "eventPassiveSkillGiven": "event", "euqipSkillUseItem": "event",
    "questRewardQp": "event",
}
# 货币与资源：圣晶石 → 呼符 → 稀有棱镜 → 魔力棱镜 → 纯净/重置券 → 其他
CURRENCY_ORDER = {
    "stone": 0, "chargeStone": 1, "aniplexPlusChargeStone": 2,
    "stoneFragments": 3,
    "gachaTicket": 10, "rarePri": 20, "mana": 30,
    "purePri": 40, "purePriShopReset": 50,
    "qp": 60, "friendPoint": 62,
    "anonymous": 63, "stormpod": 64, "revivalItem": 65,
}
# 消耗品：果实（金→银→红→铜）→ 续关/灵脉石等
CONSUMABLE_ORDER = {
    "apRecover": 0, "apAdd": 1, "continueItem": 2,
    "battleItem": 3, "rpAdd": 4,
}
# 强化素材最优先的固定道具
MATERIAL_FIXED = {
    "7999": 0,   # 圣杯
    "7998": 1,   # 圣杯之滴
    "6999": 2,   # 传承结晶
    "1000": 3,   # 迦勒底梦火
    "2000": 4,   # 兽之足迹
}
# 后续金银铜道具按卡面背景色：金 → 银 → 铜
BACKGROUND_ORDER = {"gold": 0, "silver": 1, "bronze": 2}
TYPE_ORDER = {
    "skillLvUp": 20, "tdLvUp": 21, "commandCardPrmUp": 22, "boostItem": 23,
    "friendshipUpItem": 24, "classBoardResetItem": 25,
    "apRecover": 30, "apAdd": 31, "continueItem": 32, "battleItem": 33,
    "rpAdd": 34,
}
UNCOLLECTED = "uncollected"
UNKNOWN_ORDER = 500

def extract_items_raw(rep: dict | None) -> dict[str, int]:
    """从 topLogin 快照的 ``userItem`` 提取 {itemId: num}：只留 >0，重复取最大。"""
    out: dict[str, int] = {}
    for row in (rep or {}).get("userItem") or []:
        if not isinstance(row, dict):
            continue
        try:
            iid = int(row.get("itemId"))
            num = int(row.get("num") or 0)
        except (TypeError, ValueError):
            continue
        if iid <= 0 or num <= 0:
            continue
        key = str(iid)
        if num > out.get(key, 0):
            out[key] = num
    return {k: out[k] for k in sorted(out, key=lambda x: int(x))}


def _load_item_table() -> dict[int, dict]:
    try:
        con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT id,name,name_jp,type,icon,background FROM item_names").fetchall()
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return {}
    out: dict[int, dict] = {}
    for iid, name, name_jp, typ, icon, background in rows:
        try:
            out[int(iid)] = {
                "name": str(name or "").strip(),
                "name_jp": str(name_jp or "").strip(),
                "type": str(typ or "").strip(),
                "icon": str(icon or "").strip(),
                "background": str(background or "").strip(),
            }
        except (TypeError, ValueError):
            continue
    return out


def _icon_asset(iid: int, url: str) -> str:
    if not url:
        return ""
    return f"item_{int(iid)}_{hashlib.sha1(url.encode('utf-8')).hexdigest()[:8]}.png"


def _sort_key(group_key: str, item: dict) -> tuple:
    """组内排序：按用户确认的重要度/道具类型顺序，同项按 itemId。"""
    iid = int(item["id"])
    typ = str(item.get("type") or "")
    bg = str(item.get("background") or "")
    if group_key == "currency":
        return (CURRENCY_ORDER.get(typ, UNKNOWN_ORDER), iid)
    if group_key == "consumable":
        return (CONSUMABLE_ORDER.get(typ, UNKNOWN_ORDER), iid)
    if group_key == "exchange":
        return (0, iid)
    if group_key == "material":
        fixed = MATERIAL_FIXED.get(str(iid))
        if fixed is not None:
            return (0, fixed, 0, iid)
        if typ == "commandCardPrmUp":
            return (0, 5, 0, iid)       # 其余兽之足迹变体紧跟本尊
        if typ == "friendshipUpItem":
            return (1, 0, 0, iid)       # 占星茶壶
        return (2, BACKGROUND_ORDER.get(bg, 9),
                TYPE_ORDER.get(typ, UNKNOWN_ORDER), iid)
    return (0, iid)


def build(meta: dict | None, profile: dict | None = None, saved_at: int = 0,
          owner: dict | None = None) -> dict:
    """构造我的道具模型；旧档无 ``items_raw`` 返回 ``{"missing": True}``。"""
    meta = meta or {}
    raw_in = meta.get("items_raw")
    if not isinstance(raw_in, dict):
        return {"missing": True, "saved_at": int(saved_at or 0), "owner": owner or {}}

    raw: dict[str, int] = {}
    for key, value in raw_in.items():
        try:
            iid = int(key)
            num = int(value or 0)
        except (TypeError, ValueError):
            continue
        if iid > 0 and num > 0:
            raw[str(iid)] = max(raw.get(str(iid), 0), num)

    base = (profile or {}).get("base") or {}
    for iid, field in VIRTUAL_BASE.items():
        if field in base:
            try:
                raw[iid] = max(int(base.get(field) or 0), 0)
            except (TypeError, ValueError):
                raw[iid] = 0

    table = _load_item_table()
    grouped: dict[str, list[dict]] = defaultdict(list)
    group_info: dict[str, tuple[str, int]] = {}
    for key, num in raw.items():
        if num <= 0:
            continue
        iid = int(key)
        info = table.get(iid) or {}
        typ = str(info.get("type") or "")
        if not info or not typ:
            group_key = UNCOLLECTED
        elif typ in TYPE_GROUP:
            group_key = TYPE_GROUP[typ]
        else:
            group_key = f"raw:{typ}"
        if group_key not in VISIBLE_GROUPS:
            continue
        group_info[group_key] = GROUP_META[group_key]
        name = VIRTUAL_NAMES.get(key) or info.get("name") or info.get("name_jp") or f"未收录道具 #{iid}"
        icon_info = table.get(ICON_ID_ALIAS.get(str(iid), iid)) or info
        icon_url = str(icon_info.get("icon") or info.get("icon") or "")
        grouped[group_key].append({
            "id": iid,
            "name": name,
            "num": int(num),
            "type": typ or UNCOLLECTED,
            "background": str(info.get("background") or ""),
            "icon": _icon_asset(iid, icon_url),
            "icon_url": icon_url,
        })

    groups = []
    for key, items in grouped.items():
        label, order = group_info[key]
        items.sort(key=lambda x: _sort_key(key, x))
        groups.append({
            "key": key,
            "label": label,
            "order": order,
            "items": items,
        })
    groups.sort(key=lambda g: (g["order"], g["label"], g["key"]))
    count = sum(len(g["items"]) for g in groups)
    return {
        "missing": False,
        "groups": groups,
        "count": count,
        "categories": len(groups),
        "saved_at": int(saved_at or 0),
        "owner": owner or {},
    }


def text(model: dict) -> str:
    """不出图时的文字降级：全量按分类输出，不截断。"""
    if not model or model.get("missing"):
        return "道具数据还没同步（这是新加的字段）。发一次 fgo刷新 就有了（或重新 fgo登录 / fgo导入）。"
    if not model.get("groups"):
        return "当前没有数量大于 0 的道具。"
    owner = model.get("owner") or {}
    lines = []
    if owner:
        who = f"{owner.get('name') or '未知御主'}　UID {owner.get('uid') or '未知'}"
        lines.append(who)
    lines.append(f"我的道具　共 {model.get('categories', 0)} 类 · {model.get('count', 0)} 种（仅数量 > 0）")
    for group in model.get("groups") or []:
        items = group.get("items") or []
        lines.append(f"【{group.get('label')}】{len(items)} 种")
        lines.append("、".join(f"{it['name']} ×{int(it['num']):,}" for it in items))
    return "\n".join(lines)
