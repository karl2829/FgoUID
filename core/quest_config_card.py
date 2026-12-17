# -*- coding: utf-8 -*-
"""Chaldea 关卡配置卡（日服 Atlas 数据）。

独立于阵容图 / 操作图：展示关卡基础信息、编队限制、敌方配置、掉落统计与通关奖励。
共享阵容命令 `fgo阵容配置` / `fgo阵容敌方配置` 触发；默认沿用上一次 `fgo阵容`
查询的关卡，也可显式指定关卡名/活动名/关卡 ID。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from . import chaldea, render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "quest_config_card.html"
CARD_ASSETS = PKG / "card" / "assets"
ITEM_ICON = "https://static.atlasacademy.io/JP/Items/{}.png"

# 中文译名来源：fgo-wiki 的翻译契约（data/trait_translations.json / generate.py TRAIT_NAME_CN）
# 已随 traits/trait_entities 同步进 fgo.db；以下为运行时结构化字段/场地/附加配置补充映射。
ATTR_CN = {"earth": "地", "human": "人", "sky": "天", "star": "星", "beast": "兽"}
STRUCT_TRAIT_CN = {
    "attributeEarth": "地属性", "attributeHuman": "人属性", "attributeSky": "天属性",
    "attributeStar": "星属性", "attributeBeast": "兽属性",
    "classSaber": "剑士职阶", "classArcher": "弓兵职阶", "classLancer": "枪兵职阶",
    "classRider": "骑兵职阶", "classCaster": "魔术师职阶", "classAssassin": "暗杀者职阶",
    "classBerserker": "狂战士职阶", "classRuler": "裁定者职阶", "classAvenger": "复仇者职阶",
    "classAlterEgo": "Alterego职阶", "classMoonCancer": "MoonCancer职阶",
    "classForeigner": "降临者职阶", "classPretender": "伪阶职阶", "classShielder": "盾兵职阶",
    "canBeInBattle": "可参战", "notBasedOnServant": "非从者", "servant": "从者",
    "standardClassServant": "标准职阶从者", "unknown": "未知",
    "genderFemale": "女性", "genderMale": "男性", "genderUnknown": "性别不明",
    "alignmentLawful": "秩序", "alignmentChaotic": "混沌", "alignmentNeutral": "中立",
    "alignmentGood": "善", "alignmentEvil": "恶", "alignmentBalanced": "中庸",
    "undead": "死灵", "ghost": "幽灵", "demonUnused": "恶魔",
    "oneStarServant": "一星从者", "twoStarServant": "二星从者",
    "threeStarServant": "三星从者", "fourStarServant": "四星从者",
    "fiveStarServant": "五星从者",
}
FIELD_TRAIT_CN = {
    "fieldAir": "空中", "fieldSunlight": "阳光照射", "fieldShore": "水边",
    "fieldForest": "森林", "fieldBurning": "燃烧", "fieldCity": "都市",
    "fieldImaginarySpace": "虚数空间", "fieldShoreOrImaginarySpace": "水边或虚数空间",
    "fieldDarkness": "黑暗", "fieldHeaven": "天堂", "fieldHell": "地狱",
    "fieldWater": "水边",
}
# 这些是结构/内部特性，已在职阶/属性列显示或不具展示意义，不重复进「特性」行
TRAIT_HIDE = {
    "canBeInBattle", "notBasedOnServant", "servant", "standardClassServant", "unknown",
    "genderFemale", "genderMale", "genderUnknown",
    "alignmentLawful", "alignmentChaotic", "alignmentNeutral",
    "alignmentGood", "alignmentEvil", "alignmentBalanced",
}
QUEST_TYPE_CN = {"event": "活动关卡", "free": "自由关卡", "main": "主线关卡",
                 "rankup": "强化关卡", "interlude": "幕间物语", "challenge": "挑战关卡",
                 "daily": "日常关卡", "eventReward": "活动奖励关卡"}
AFTER_CLEAR_CN = {"repeatLast": "可重复挑战", "close": "通关后关闭", "open": "保持开放",
                  "none": "无"}
FREQUENCY_CN = {"once": "仅一次", "every": "每次", "daily": "每日", "weekly": "每周",
                "repeat": "可重复"}
RESTRICTION_TYPE_CN = {"activeGrandBoard": "冠位编成限制"}
GIFT_TYPE_CN = {"item": "道具", "servant": "从者", "equip": "礼装",
                "commandCode": "指令纹章", "questRewardIcon": "奖励图标"}
CARD_CN = {"1": "技（蓝）", "2": "力（红）", "3": "迅（绿）", "4": "Extra"}
RANK_CN = {"なし": "无", "-": "无", "": "无"}
_TRAIT_NAMES: dict[str, str] | None = None

CLASS_LABEL = {
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗杀者", "berserker": "狂战士",
    "shielder": "盾兵", "ruler": "裁定者", "avenger": "复仇者",
    "mooncancer": "月之癌", "alterego": "他人格", "foreigner": "降临者",
    "pretender": "伪阶", "beast": "兽", "beasti": "兽Ⅰ", "beastii": "兽Ⅱ",
    "beastiii_r": "兽ⅢR", "beastiii_l": "兽ⅢL", "beastiv": "兽Ⅳ",
    "beastunknown": "兽?", "unknown": "未知", "grandcaster": "冠位魔术师",
}

_ITEM_NAMES: dict[int, str] | None = None


def parse_command_arg(arg: str) -> tuple[str, str]:
    """解析 `阵容` 指令后的子命令：`配置` / `敌方配置`。"""
    s = (arg or "").strip()
    for prefix in ("敌方配置", "配置"):
        if s.startswith(prefix):
            return prefix, s[len(prefix):].strip()
    return "", ""


def _esc(s) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _clean(s) -> str:
    return " ".join(str(s or "").split())


def _item_names() -> dict[int, str]:
    global _ITEM_NAMES
    if _ITEM_NAMES is None:
        out: dict[int, str] = {}
        try:
            con = sqlite3.connect(f"file:{chaldea.DB_PATH}?mode=ro", uri=True)
            try:
                for iid, name in con.execute("SELECT id, name FROM item_names"):
                    out[int(iid)] = str(name or "")
            finally:
                con.close()
        except Exception:
            out = {}
        _ITEM_NAMES = out
    return _ITEM_NAMES


def _item_name(iid: int) -> str:
    return _item_names().get(int(iid)) or f"item #{int(iid)}"


def _item_asset(model: dict, iid: int, item_meta: dict | None = None) -> str:
    if not iid:
        return ""
    meta = (item_meta or {}).get(int(iid)) or {}
    url = str(meta.get("icon") or "") or ITEM_ICON.format(int(iid))
    default = ITEM_ICON.format(int(iid))
    if url == default:
        name = f"item_{int(iid)}.png"
    else:
        # 特殊道具（QP/圣晶石/魔力棱镜等）Atlas 的 icon 不是 Items/{id}.png；
        # 文件名带上 URL 摘要，避免命中旧的同名缓存图。
        name = f"item_{int(iid)}_{hashlib.sha1(url.encode()).hexdigest()[:6]}.png"
    if name not in model["assets"]:
        model["assets"][name] = url
    return name


_SVT_NAMES: dict[int, str] = {}


def _svt_name(oid: int) -> str:
    """非 item 掉落（Atlas 标成 servant）按本地图鉴补名字，如 9770500=睿智的业火。"""
    oid = int(oid or 0)
    if not oid:
        return ""
    if oid not in _SVT_NAMES:
        try:
            info = chaldea.svt_info(oid)
            _SVT_NAMES[oid] = str((info or {}).get("name") or "")
        except Exception:
            _SVT_NAMES[oid] = ""
    return _SVT_NAMES[oid]


def _svt_icon_asset(model: dict, oid: int) -> str:
    if not oid:
        return ""
    name = f"drop_{int(oid)}.png"
    if name not in model["assets"]:
        model["assets"][name] = f"https://static.atlasacademy.io/JP/Faces/f_{int(oid)}0.png"
    return name


_ITEM_TYPES: dict[int, str] = {}
_ITEM_META_CACHE: dict[int, dict] = {}


def _item_type(iid: int) -> str:
    iid = int(iid or 0)
    if not iid:
        return ""
    if iid not in _ITEM_TYPES:
        typ = ""
        try:
            con = sqlite3.connect(f"file:{chaldea.DB_PATH}?mode=ro", uri=True)
            try:
                row = con.execute("SELECT type FROM item_names WHERE id=?", (iid,)).fetchone()
                typ = str(row[0] or "") if row else ""
            finally:
                con.close()
        except Exception:
            typ = ""
        _ITEM_TYPES[iid] = typ
    return _ITEM_TYPES[iid]


def _fetch_item_meta(quest: dict) -> dict[int, dict]:
    """按需取 Atlas item 元数据（type/background/dropPriority），用于按游戏顺序排序。"""
    ids = set()

    def _add_id(g):
        if isinstance(g, dict) and g.get("type") == "item":
            oid = int(g.get("objectId") or 0)
            if oid:
                ids.add(oid)

    for d in quest.get("drops") or []:
        _add_id(d)
    for g in quest.get("gifts") or []:
        _add_id(g)
    for p in quest.get("presents") or []:
        if isinstance(p, dict):
            for g in p.get("gifts") or []:
                _add_id(g)
    for g in quest.get("phaseGifts") or []:
        _add_id(g)
    out: dict[int, dict] = {}
    for oid in sorted(ids):
        if oid in _ITEM_META_CACHE:
            out[oid] = _ITEM_META_CACHE[oid]
            continue
        try:
            d = chaldea._get(f"{chaldea.ATLAS}/nice/JP/item/{oid}", chaldea.TTL["quest"])
            if isinstance(d, dict):
                _ITEM_META_CACHE[oid] = d
                out[oid] = d
        except Exception:
            pass
    return out


_SVT_RARITY: dict[int, int] = {}


def _svt_rarity(oid: int) -> int:
    oid = int(oid or 0)
    if not oid:
        return 0
    if oid not in _SVT_RARITY:
        try:
            info = chaldea.svt_info(oid)
            _SVT_RARITY[oid] = int((info or {}).get("rarity") or 0)
        except Exception:
            _SVT_RARITY[oid] = 0
    return _SVT_RARITY[oid]


# 掉落展示顺序：特殊道具 → 金/银/铜材料 → 秘石/魔石/辉石 → 金/银棋子 → 狗粮 → 量子
DROP_CATEGORY_ORDER = {
    "apple": 0, "beast_foot": 1,
    "gold_mat": 2, "silver_mat": 3, "bronze_mat": 4,
    "secret_gem": 5, "magic_gem": 6, "skill_gem": 7,
    "gold_monument": 8, "silver_monument": 9,
    "exp5": 10, "exp4": 11, "exp3": 12,
    "other": 13, "qp": 14,
}


def _drop_category(g: dict, meta: dict | None = None) -> str:
    oid = int(g.get("object_id") or 0)
    name = str(g.get("name") or "")
    it = meta or {}
    itype = str(it.get("type") or _item_type(oid))
    bg = str(it.get("background") or "").lower()
    if oid == 1 or itype == "qp":
        return "qp"
    if itype in ("apAdd", "apRecover"):
        return "apple"
    if itype == "commandCardPrmUp" or name.startswith("兽之足迹"):
        return "beast_foot"
    if name.endswith("秘石"):
        return "secret_gem"
    if name.endswith("魔石"):
        return "magic_gem"
    if name.endswith("辉石"):
        return "skill_gem"
    if itype == "tdLvUp" or "金像" in name or "银棋" in name:
        if "金像" in name or "金棋" in name:
            return "gold_monument"
        if "银棋" in name or "银像" in name:
            return "silver_monument"
    if itype == "combineMaterial" or name.startswith("睿智的"):
        r = _svt_rarity(oid)
        if r == 5 or "业火" in name:
            return "exp5"
        if r == 4 or "猛火" in name:
            return "exp4"
        if r == 3 or "大火" in name:
            return "exp3"
        return "other"
    if bg == "gold":
        return "gold_mat"
    if bg == "silver":
        return "silver_mat"
    if bg == "bronze":
        return "bronze_mat"
    return "other"


def _sort_drops(drops: list[dict], item_meta: dict[int, dict] | None = None) -> list[dict]:
    meta = item_meta or {}

    def key(pair):
        idx, g = pair
        it = meta.get(int(g.get("object_id") or 0)) or {}
        cat = DROP_CATEGORY_ORDER.get(_drop_category(g, it), DROP_CATEGORY_ORDER["other"])
        try:
            dp = int(it.get("dropPriority") or 0)
        except Exception:
            dp = 0
        try:
            pr = int(it.get("priority") or 0)
        except Exception:
            pr = 0
        return (cat, -dp, -pr, idx)

    return [g for _, g in sorted(enumerate(drops), key=key)]


def _trait_names() -> dict[str, str]:
    global _TRAIT_NAMES
    if _TRAIT_NAMES is None:
        out: dict[str, str] = {}
        try:
            con = sqlite3.connect(f"file:{chaldea.DB_PATH}?mode=ro", uri=True)
            try:
                for key, name in con.execute("SELECT key, name FROM trait_entities"):
                    out[str(key)] = str(name or "")
            finally:
                con.close()
        except Exception:
            out = {}
        _TRAIT_NAMES = out
    return _TRAIT_NAMES


def _trait_label(key: str, fallback: str = "") -> str:
    key = str(key or "")
    if not key:
        return str(fallback or "")
    if key in _trait_names():
        return _trait_names()[key]
    if key in FIELD_TRAIT_CN:
        return FIELD_TRAIT_CN[key]
    if key in STRUCT_TRAIT_CN:
        return STRUCT_TRAIT_CN[key]
    return str(fallback or key)


def _enemy_traits(traits: list) -> list[str]:
    out = []
    for t in traits or []:
        if not isinstance(t, dict):
            continue
        key = str(t.get("name") or "")
        if not key or key in TRAIT_HIDE or key.startswith("attribute") or key.startswith("class"):
            continue
        label = _trait_label(key)
        if label and label not in out:
            out.append(label)
    return out


def _fmt_num(v: float) -> str:
    v = float(v or 0)
    if v >= 1_000_000:
        return f"{v / 1_000_000:.2f}M".replace(".00M", "M")
    if v >= 10_000:
        return f"{v / 1_000:.1f}K".replace(".0K", "K")
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _class_label(cn: str) -> str:
    key = str(cn or "").lower()
    return CLASS_LABEL.get(key, str(cn or "未知"))


def _norm_cls(cn: str) -> str:
    c = str(cn or "").lower()
    if c in chaldea.CLASS_KEYS:
        return c
    if c.startswith("beast"):
        return "beast"
    if c.startswith("alterego"):
        return "alterego"
    if c.startswith("mooncancer"):
        return "mooncancer"
    if c.startswith("grandcaster"):
        return "grandcaster"
    return c or "unknown"


def aggregate_drops(drops) -> list[dict]:
    """把 Atlas drops 按 (type, objectId) 聚合；期望按 dropExpected × num 累加。"""
    groups: dict[tuple[str, int], dict] = {}
    order: list[tuple[str, int]] = []
    for d in drops or []:
        if not isinstance(d, dict):
            continue
        typ = str(d.get("type") or "")
        oid = int(d.get("objectId") or 0)
        key = (typ, oid)
        if key not in groups:
            groups[key] = {"type": typ, "object_id": oid, "entries": [],
                           "expected": 0.0, "runs": 0}
            order.append(key)
        g = groups[key]
        num = int(d.get("num") or 0)
        runs = int(d.get("runs") or 0)
        exp = float(d.get("dropExpected") or 0)
        if not exp and runs:
            exp = float(d.get("dropCount") or 0) / runs
        g["entries"].append({
            "num": num,
            "drop_count": int(d.get("dropCount") or 0),
            "runs": runs, "expected_events": exp,
            "variance": float(d.get("dropVariance") or 0),
        })
        g["expected"] += exp * num
        if runs > g["runs"]:
            g["runs"] = runs
    out = []
    for key in order:
        g = groups[key]
        buckets = sorted({e["num"] for e in g["entries"] if e["num"]})
        out.append({
            "type": g["type"], "object_id": g["object_id"],
            "entries": g["entries"], "expected": g["expected"],
            "runs": g["runs"], "buckets": buckets,
        })
    return out


def _restrictions(quest: dict) -> list[dict]:
    out = []
    for r in quest.get("restrictions") or []:
        if not isinstance(r, dict):
            continue
        restr = r.get("restriction") if isinstance(r.get("restriction"), dict) else {}
        name = _clean(restr.get("name"))
        dialog = _clean(r.get("dialogMessage"))
        notice = _clean(r.get("noticeMessage"))
        if not name and not dialog and not notice:
            continue
        rtype = str(restr.get("type") or "")
        freq = str(r.get("frequencyType") or "")
        out.append({
            "name": name, "dialog": dialog, "notice": notice,
            "type": rtype, "type_cn": RESTRICTION_TYPE_CN.get(rtype, rtype),
            "priority": r.get("priority"),
            "frequency": freq, "frequency_cn": FREQUENCY_CN.get(freq, freq),
        })
    return out


def _gift_rows(quest: dict, model: dict,
               item_meta: dict[int, dict] | None = None) -> list[dict]:
    out: list[dict] = []

    def add(g, where: str = ""):
        if not isinstance(g, dict):
            return
        typ = str(g.get("type") or "")
        oid = int(g.get("objectId") or 0)
        num = int(g.get("num") or 0)
        if typ == "item":
            name = _item_name(oid)
            icon = _item_asset(model, oid, item_meta)
        else:
            svt_name = _svt_name(oid)
            name = svt_name or f"{GIFT_TYPE_CN.get(typ, typ)} #{oid}"
            icon = _svt_icon_asset(model, oid) if svt_name else ""
        out.append({"type": typ, "object_id": oid, "num": num,
                    "name": name, "icon": icon, "where": where})

    for g in quest.get("gifts") or []:
        add(g)
    for p in quest.get("presents") or []:
        if not isinstance(p, dict):
            continue
        where = f"phase {p.get('phase')}" if p.get("phase") else ""
        for g in p.get("gifts") or []:
            add(g, where)
    for g in quest.get("phaseGifts") or []:
        if isinstance(g, dict):
            add(g, "phase gift")
    return out




def _enemy_model(e: dict, wi: int, ei: int, model: dict) -> dict:
    svt = e.get("svt") if isinstance(e.get("svt"), dict) else {}
    cls_raw = str(svt.get("className") or "")
    cls_key = _norm_cls(cls_raw)
    cls_icon = f"{cls_key}_silver.png"
    if (CARD_ASSETS / cls_icon).is_file():
        model["local_assets"].add(cls_icon)
    face_url = str(svt.get("face") or "")
    face = ""
    if face_url:
        # 头像按 URL 摘要命名，避免不同关卡/位置的同名缓存图互相覆盖
        face = f"enemy_{wi}_{ei}_{hashlib.sha1(face_url.encode()).hexdigest()[:6]}.png"
        model["assets"][face] = face_url
    skills = []
    raw_skills = e.get("skills") if isinstance(e.get("skills"), dict) else {}
    for key in sorted(raw_skills):
        if not str(key).startswith("skill"):
            continue
        sk = raw_skills.get(key)
        if not isinstance(sk, dict) or not sk.get("name"):
            continue
        icon_url = str(sk.get("icon") or "")
        icon = ""
        if icon_url:
            icon = icon_url.rsplit("/", 1)[-1]
            if not icon.endswith(".png"):
                icon += ".png"
            model["assets"][icon] = icon_url
        cd = sk.get("coolDown") or []
        cd_val = cd[0] if isinstance(cd, list) and cd else None
        skills.append({"name": str(sk.get("name") or ""), "icon": icon,
                       "cooldown": cd_val if cd_val else None})
    passives = []
    cp = e.get("classPassive")
    if isinstance(cp, dict):
        for key in ("classPassive", "addPassive"):
            for p in cp.get(key) or []:
                if isinstance(p, dict) and p.get("name"):
                    passives.append(str(p.get("name")))
    elif isinstance(cp, list):
        for p in cp:
            if isinstance(p, dict) and p.get("name"):
                passives.append(str(p.get("name")))
    np_raw = e.get("noblePhantasm") if isinstance(e.get("noblePhantasm"), dict) else {}
    np = np_raw.get("noblePhantasm") if isinstance(np_raw.get("noblePhantasm"), dict) else {}
    traits = _enemy_traits(e.get("traits") or [])
    attr_raw = str(svt.get("attribute") or "")
    np_rank = str(np.get("rank") or "")
    np_card = str(np.get("card") or "")
    return {
        "name": str(e.get("name") or svt.get("name") or "未知敌人"),
        "class_name": cls_raw,
        "class_label": _class_label(cls_raw),
        "class_icon": cls_icon if (CARD_ASSETS / cls_icon).is_file() else "",
        "attribute": ATTR_CN.get(attr_raw, attr_raw),
        "lv": int(e.get("lv") or 0),
        "hp": int(e.get("hp") or 0),
        "atk": int(e.get("atk") or 0),
        "charge_turn": e.get("chargeTurn"),
        "npc_id": int(e.get("npcId") or 0),
        "svt_id": int(svt.get("id") or 0),
        "face": face,
        "traits": traits,
        "skills": skills,
        "passives": passives,
        "np_name": str(np.get("name") or ""),
        "np_rank": RANK_CN.get(np_rank, np_rank) or "—",
        "np_card": CARD_CN.get(np_card, np_card) or "—",
    }


def build_model(qid: int, phase: int, quest: dict,
                item_meta: dict[int, dict] | None = None) -> dict:
    """把 Atlas JP quest/phase 载荷整理成可渲染模型（纯函数，不联网）。"""
    model = {
        "qid": int(qid), "phase": int(phase or 0),
        "name": str(quest.get("name") or f"关卡 {qid}"),
        "original_name": str(quest.get("originalName") or ""),
        "war": chaldea.flat(str(quest.get("warLongName") or "")),
        "spot": str(quest.get("spotName") or ""),
        "chapter": str(quest.get("chapterSubStr") or ""),
        "assets": {}, "local_assets": set(),
        "drops": [], "gifts": [],
        "waves": [], "restrictions": [], "info_rows": [],
    }
    def _fmt_ts(ts) -> str:
        if not ts:
            return "—"
        try:
            return datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M")
        except Exception:
            return str(ts)

    field_bits: list[str] = []
    for x in list(quest.get("individuality") or []) + list(quest.get("phaseIndividuality") or []):
        if not isinstance(x, dict):
            continue
        key = str(x.get("name") or "")
        if key in FIELD_TRAIT_CN:
            label = FIELD_TRAIT_CN[key]
        elif key in _trait_names():
            label = _trait_names()[key]
        else:
            continue
        if label and label not in field_bits:
            field_bits.append(label)

    def _v(val) -> str:
        return "—" if val is None or val == "" else str(val)

    qtype = QUEST_TYPE_CN.get(str(quest.get("type") or ""), quest.get("type"))
    after = AFTER_CLEAR_CN.get(str(quest.get("afterClear") or ""), quest.get("afterClear"))
    stages = quest.get("stages") or []
    phases = "/".join(str(x) for x in quest.get("phases") or []) or "—"
    info_rows = [
        [("开始时间", _fmt_ts(quest.get("openedAt"))), ("关闭时间", _fmt_ts(quest.get("closedAt")))],
        [("推荐Lv", _v(quest.get("recommendLv"))), ("消费AP", _v(quest.get("consume"))),
         ("羁绊", _v(quest.get("bond"))), ("经验", _v(quest.get("exp")))],
        [("类型", _v(qtype)), ("章节", _v(quest.get("warLongName"))),
         ("地点", _v(quest.get("spotName"))), ("场地特性", "、".join(field_bits) or "—")],
        [("通关后", _v(after)), ("Battle数", str(len(stages))), ("阶段列表", phases)],
    ]
    model["info_rows"] = [
        {"cells": [{"k": k, "v": v} for k, v in row]} for row in info_rows
    ]

    model["restrictions"] = _restrictions(quest)

    for wi, st in enumerate(quest.get("stages") or [], 1):
        if not isinstance(st, dict):
            continue
        enemies = []
        for ei, e in enumerate(st.get("enemies") or []):
            if isinstance(e, dict):
                enemies.append(_enemy_model(e, wi, ei, model))
        model["waves"].append({
            "idx": int(st.get("wave") or wi),
            "enemies": enemies,
            "field_ais": st.get("fieldAis") or [],
            "start_effect": st.get("startEffectId"),
            "call": st.get("call") or [],
        })

    drops = aggregate_drops(quest.get("drops") or [])
    for g in drops:
        oid = g["object_id"]
        if g["type"] == "item":
            g["name"] = _item_name(oid)
            g["icon"] = _item_asset(model, oid, item_meta)
            g["is_qp"] = oid == 1
        else:
            svt_name = _svt_name(oid)
            g["name"] = svt_name or f"其他掉落 #{oid}"
            g["icon"] = _svt_icon_asset(model, oid) if svt_name else ""
            g["is_qp"] = False
        g["expected_text"] = _fmt_num(g["expected"])
        g["buckets_text"] = " / ".join(_fmt_num(x) for x in g["buckets"]) or "—"
        model["drops"].append(g)
    model["drops"] = _sort_drops(model["drops"], item_meta)
    model["runs"] = max([g["runs"] for g in drops] + [0])

    model["gifts"] = _gift_rows(quest, model, item_meta)
    model["enemy_cols"] = 3 if max(
        [len(w.get("enemies") or []) for w in model["waves"]] + [0]) >= 3 else 2
    return model


def load_model(qid: int, phase: int | None = None) -> dict:
    """取 JP 关卡数据并建立模型；JP 缺失才回落 CN。"""
    qid = int(qid)
    base = None
    err = None
    for region in ("JP", "CN"):
        try:
            base = chaldea.fetch_quest(qid, None, region)
            break
        except Exception as e:  # noqa: BLE001
            err = e
    if base is None:
        raise RuntimeError(f"关卡 {qid} 查不到：{err}")
    phases = [int(x) for x in (base.get("phases") or []) if x]
    phase_no = int(phase) if phase else (phases[-1] if phases else 1)
    quest = base
    for region in ("JP", "CN"):
        try:
            quest = chaldea.fetch_quest(qid, phase_no, region)
            break
        except Exception:
            continue
    return build_model(qid, phase_no, quest, item_meta=_fetch_item_meta(quest))


def _img(asset: str, cls: str = "") -> str:
    if not asset:
        return ""
    return f'<img class="{cls}" src="../assets/{_esc(asset)}">'


def _info_html(model: dict) -> str:
    rows = model.get("info_rows") or []
    if not rows:
        return '<div class="muted">无</div>'
    out = []
    for row in rows:
        cells = "".join(
            f'<div class="ikv"><span>{_esc(x["k"])}</span><b>{_esc(x["v"])}</b></div>'
            for x in row.get("cells") or [])
        out.append(f'<div class="irow">{cells}</div>')
    return '<div class="info-rows">' + "".join(out) + '</div>'


def _restrictions_html(model: dict) -> str:
    if not model["restrictions"]:
        return '<div class="muted">无编队限制</div>'
    parts = []
    for r in model["restrictions"]:
        bits = []
        if r.get("name"):
            bits.append(f'<div class="rname">{_esc(r["name"])}</div>')
        if r.get("dialog") and r["dialog"] != r.get("name"):
            bits.append(f'<div class="rdlg">{_esc(r["dialog"])}</div>')
        if r.get("notice") and r["notice"] not in (r.get("name"), r.get("dialog")):
            bits.append(f'<div class="rnotice">{_esc(r["notice"])}</div>')
        meta = []
        if r.get("type_cn"):
            meta.append(str(r["type_cn"]))
        if r.get("frequency_cn"):
            meta.append(str(r["frequency_cn"]))
        if meta:
            bits.append(f'<div class="rmeta">{_esc(" / ".join(meta))}</div>')
        parts.append('<div class="restriction">' + "".join(bits) + "</div>")
    return "".join(parts)


def _enemy_html(e: dict) -> str:
    face = _img(e["face"], "eface") if e.get("face") else \
        f'<div class="eface ph">{_esc(e["class_label"][:1])}</div>'
    cls_icon = _img(e.get("class_icon") or "", "ecls") if e.get("class_icon") else ""
    stats = [f'Lv.{e["lv"]}', f'HP {e["hp"]:,}', f'ATK {e["atk"]:,}']
    if e.get("attribute"):
        stats.append(f'属性 {e["attribute"]}')
    if e.get("charge_turn") not in (None, ""):
        stats.append(f'充能 {e["charge_turn"]}')
    if e.get("npc_id"):
        stats.append(f'npc {e["npc_id"]}')
    skills = []
    for sk in e.get("skills") or []:
        icon = _img(sk.get("icon") or "", "eskill-ic") if sk.get("icon") else ""
        cd = f' <span class="cd">CD {sk["cooldown"]}</span>' if sk.get("cooldown") is not None else ""
        skills.append(f'<span class="eskill">{icon}{_esc(sk.get("name"))}{cd}</span>')
    passives = "".join(f'<span class="passive">{_esc(x)}</span>' for x in e.get("passives") or [])
    np_name = e.get("np_name") or ""
    traits = " · ".join(e.get("traits") or [])
    return (
        f'<div class="enemy"><div class="ehead">{face}<div class="einfo">'
        f'<div class="ename">{_esc(e["name"])} <span class="ecls-label">{cls_icon}{_esc(e["class_label"])}</span></div>'
        f'<div class="estats">{"　".join(_esc(x) for x in stats)}</div></div></div>'
        + (f'<div class="eline"><span class="elabel">技能</span><span class="eval">{"".join(skills)}</span></div>' if skills else "")
        + (f'<div class="eline"><span class="elabel">职阶被动</span><span class="eval">{passives}</span></div>' if passives else "")
        + (f'<div class="eline"><span class="elabel">宝具</span><span class="eval">{_esc(np_name)}'
           f'<span class="muted-inline">（{_esc(e.get("np_rank") or "—")} / {_esc(e.get("np_card") or "—")}）</span></span></div>'
           if np_name else "")
        + (f'<div class="eline traits"><span class="elabel">特性</span><span class="eval">{_esc(traits)}</span></div>' if traits else "")
        + '</div>'
    )


def _waves_html(model: dict) -> str:
    if not model["waves"]:
        return '<div class="muted">接口没有敌方 stages 数据</div>'
    parts = []
    for w in model["waves"]:
        enemies = "".join(_enemy_html(e) for e in w.get("enemies") or [])
        extra = []
        if w.get("field_ais"):
            extra.append("场地效果：获取失败")
        if w.get("start_effect"):
            extra.append("开场效果：获取失败")
        if w.get("call"):
            extra.append("召唤 NPC " + json.dumps(w["call"], ensure_ascii=False)[:120])
        parts.append(
            f'<div class="wave"><div class="whead"><span class="wtag">WAVE {int(w["idx"])}</span>'
            f'<span class="wcount">{len(w.get("enemies") or [])} 名敌方</span></div>'
            f'<div class="enemies{" cols3" if model.get("enemy_cols") == 3 else ""}">{enemies}</div>'
            + (f'<div class="wmeta">{_esc("　".join(extra))}</div>' if extra else "")
            + '</div>')
    return "".join(parts)


def _drops_html(model: dict) -> str:
    if not model["drops"]:
        return '<div class="muted">接口没有 drops 掉落数据</div>'
    parts = []
    for g in model["drops"]:
        icon = _img(g["icon"], "dicon") if g.get("icon") else '<div class="dicon ph">?</div>'
        buckets = ""
        if len(g["buckets"]) > 1 or (g["buckets"] and g["buckets"][0] != 1):
            buckets = f'<span class="dsub">数量档位 {_esc(g["buckets_text"])}</span>'
        parts.append(
            f'<div class="drop">{icon}<div class="dinfo"><div class="dname">{_esc(g["name"])}</div>'
            f'<div class="dexp">期望 <b>{_esc(g["expected_text"])}</b>/局</div>'
            f'{buckets}</div></div>')
    html = f'<div class="drops">{"".join(parts)}</div>'
    if model["runs"]:
        html += f'<div class="note">样本局数 {model["runs"]:,}；期望 = dropExpected × 数量档位（Atlas 掉落统计，非必掉）</div>'
    return html


def _gifts_html(model: dict) -> str:
    if not model["gifts"]:
        return '<div class="muted">无</div>'
    parts = []
    for g in model["gifts"]:
        icon = _img(g["icon"], "gicon") if g.get("icon") else ''
        where = f'<span class="gwhere">{_esc(g["where"])}</span>' if g.get("where") else ""
        parts.append(
            f'<div class="gift">{icon}<span>{_esc(g["name"])} ×{int(g.get("num") or 0)}</span>{where}</div>')
    return f'<div class="gifts">{"".join(parts)}</div>'




def build_html(model: dict) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    sub_bits = [x for x in (model.get("war"), model.get("spot"), model.get("chapter")) if x]
    chips = [
        f'消费AP <b>{_esc(_chip_find(model, "消费AP"))}</b>',
        f'推荐Lv <b>{_esc(_chip_find(model, "推荐Lv"))}</b>',
        f'羁绊 <b>{_esc(_chip_find(model, "羁绊"))}</b>',
        f'经验 <b>{_esc(_chip_find(model, "经验"))}</b>',
        f'阶段 <b>{_esc(model.get("phase") or "")}</b>',
    ]
    repl = {
        "NOW": _esc(now),
        "TITLE": _esc(model.get("name") or ""),
        "SUB": _esc(" · ".join(sub_bits)),
        "CHIPS": "　".join(chips),
        "INFO": _info_html(model),
        "RESTRICTIONS": _restrictions_html(model),
        "WAVES": _waves_html(model),
        "DROPS": _drops_html(model),
        "GIFTS": _gifts_html(model),
    }
    for k, v in repl.items():
        tpl = tpl.replace("{{%s}}" % k, v)
    return tpl


def _chip_find(model: dict, label: str) -> str:
    for row in model.get("info_rows") or []:
        for x in row.get("cells") or []:
            if x.get("k") == label:
                return x.get("v") or "—"
    return "—"


def format_text(model: dict) -> str:
    lines = [f"{model.get('name')}　阶段 {model.get('phase')}　{qid_text(model)}"]
    for row in model.get("info_rows") or []:
        for x in row.get("cells") or []:
            lines.append(f"{x['k']}：{x['v']}")
    if model.get("restrictions"):
        lines.append("编队条件：")
        for r in model["restrictions"]:
            lines.append("  " + " / ".join(v for v in (r.get("name"), r.get("dialog"), r.get("notice")) if v))
    for w in model.get("waves") or []:
        lines.append(f"WAVE {w['idx']}：")
        for e in w.get("enemies") or []:
            lines.append(f"  {e['name']} {e['class_label']} Lv{e['lv']} HP{e['hp']}")
            if e.get("skills"):
                lines.append("    技能：" + " / ".join(s["name"] for s in e["skills"]))
            if e.get("np_name"):
                lines.append(f"    宝具：{e['np_name']}")
    if model.get("drops"):
        lines.append("掉落：")
        for d in model["drops"]:
            lines.append(f"  {d['name']} 期望 {d['expected_text']}/局")
    if model.get("gifts"):
        lines.append("通关奖励：" + "、".join(f"{g['name']}×{g['num']}" for g in model["gifts"]))
    return "\n".join(lines)


def qid_text(model: dict) -> str:
    return f"关卡 {model.get('qid')}"


async def get_png(qid: int, phase: int | None = None,
                  quality: str = "std") -> bytes | None:
    if not render.available():
        return None
    model = await asyncio.to_thread(load_model, int(qid), phase)
    html = build_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    d = store.file("cards")
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"questcfg_{key}.img"
    if path.is_file():
        return path.read_bytes()
    try:
        from ..card import fetch as card_fetch
    except ImportError:
        from card import fetch as card_fetch
    assets = model.get("assets") or {}
    images = await asyncio.to_thread(card_fetch.remote_images, assets, 8) if assets else {}
    # 敌方头像：Atlas 某些 Enemys/{id}00.png 缺失，尝试同组 01.png（更高阶头像）；
    # 仍取不到就清空 face，模板退回首字占位，避免显示空黑框。
    changed = False
    for w in model.get("waves") or []:
        for e in w.get("enemies") or []:
            name = e.get("face") or ""
            if not name or f"../assets/{name}" in images:
                continue
            url = assets.get(name, "")
            if url.endswith("00.png"):
                alt = url[:-6] + "01.png"
                blob = await asyncio.to_thread(card_fetch.ensure_remote, name, alt)
                if blob:
                    images[f"../assets/{name}"] = blob
            if f"../assets/{name}" not in images:
                e["face"] = ""
                changed = True
    if changed:
        html = build_html(model)
    for name in model.get("local_assets") or []:
        p = CARD_ASSETS / name
        if p.is_file():
            try:
                images[f"../assets/{name}"] = p.read_bytes()
            except OSError:
                pass
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, bleed=26, margin=8)
    try:
        path.write_bytes(png)
        for stale in d.glob("questcfg_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
