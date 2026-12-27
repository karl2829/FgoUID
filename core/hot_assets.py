# -*- coding: utf-8 -*-
"""热点图像清单：按「用得多、体积小」和局部性给素材分档。

规则见 ``docs/ASSETS-HOT.md``：

  T0 基础小图  全部国服从者头像（含 1~3★）+ 插件实际用到的道具图标
  T1 默认热点  4/5★ 技能图标 + 五星单张主立绘
  T2 其余立绘  五星其它再临/灵衣 + 四星单张（查询时按需/后台预取）
  T3 羁绊礼装  4/5★ 从者
  T4 礼装头像  4/5★ 礼装

``fgo下载资源`` 默认只下 T0+T1（约 127MB）；T2-T4 走按需或 ``全部``。
低星立绘、非热点礼装大图不预热，用到时按需下载。
"""
from __future__ import annotations

import json
import sqlite3
import zlib

from . import item_icons
from .art_names import art_cache_name
from .db import DB_PATH

FACE_URL = "https://static.atlasacademy.io/JP/Faces/f_{sid}0.png"
SKILL_URL = "https://static.atlasacademy.io/JP/SkillIcons/{name}"

TIERS: list[tuple[int, str]] = [
    (0, "基础小图"),
    (1, "默认热点"),
    (2, "其余立绘"),
    (3, "羁绊礼装"),
    (4, "礼装头像"),
]
TIER_NAMES = dict(TIERS)

# 单文件体积提示（用来估算剩余时间；实际以下载耗时为准）
BYTES_HINT = {
    0: 31 * 1024,
    1: 563 * 1024,
    2: 563 * 1024,
    3: 643 * 1024,
    4: 64 * 1024,
}
KIND_BYTES = {
    "avatar": 31 * 1024,
    "item_icon": 20 * 1024,
    "skill_icon": 21 * 1024,
    "art": 563 * 1024,
    "bond_ce": 643 * 1024,
    "ce_face": 64 * 1024,
}

# 档案/周常卡片固定使用的道具 id（与 core/account_card.py、daily_card.py 对齐）
PROFILE_ITEM_IDS = (3, 5, 6, 16, 17, 18, 46, 100, 101, 102, 104,
                    1000, 4001, 6999, 7999)


def _conn():
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)


def _item_icon_plan() -> list[dict]:
    """插件实际会用到的道具图标（去重 URL，统一 item_icon cache name）。"""
    from .item_list import (HIDDEN_TYPES, ICON_ID_ALIAS, TYPE_GROUP,
                            VIRTUAL_BASE, VISIBLE_GROUPS)

    con = _conn()
    try:
        table: dict[int, dict] = {}
        for iid, typ, icon, farmable in con.execute(
                "SELECT id, type, icon, farmable FROM item_names"):
            table[int(iid)] = {
                "type": str(typ or ""),
                "icon": str(icon or ""),
                "farmable": int(farmable or 0),
            }

        urls: list[str] = []
        seen: set[str] = set()

        def add(url: str) -> None:
            u = str(url or "").strip()
            if u and u not in seen:
                seen.add(u)
                urls.append(u)

        # 1) 我的道具：与 item_list.build() 同样的可见类型/别名口径
        for iid, info in table.items():
            typ = info["type"]
            if typ and typ in HIDDEN_TYPES:
                continue
            if TYPE_GROUP.get(typ) not in VISIBLE_GROUPS:
                continue
            target = int(ICON_ID_ALIAS.get(str(iid), iid))
            info = table.get(target) or info
            add(info["icon"])
        for iid in VIRTUAL_BASE:
            try:
                add((table.get(int(iid)) or {}).get("icon", ""))
            except (TypeError, ValueError):
                continue

        # 2) 从者素材需求
        sm_ids: set[int] = set()
        try:
            for (data,) in con.execute("SELECT data FROM servant_materials"):
                try:
                    doc = json.loads(data)
                except Exception:
                    continue

                def walk(x) -> None:
                    if isinstance(x, dict):
                        sid = x.get("id")
                        if isinstance(sid, (int, str)) and str(sid).isdigit():
                            sm_ids.add(int(sid))
                        for v in x.values():
                            walk(v)
                    elif isinstance(x, list):
                        for v in x:
                            walk(v)

                walk(doc)
        except sqlite3.Error:
            pass
        for iid in sm_ids:
            add((table.get(iid) or {}).get("icon", ""))

        # 3) 素材掉落 / 可刷取
        drop_ids: set[int] = set()
        try:
            drop_ids = {int(r[0]) for r in con.execute(
                "SELECT DISTINCT item_id FROM material_drop_quests")}
        except sqlite3.Error:
            pass
        for iid in drop_ids:
            add((table.get(iid) or {}).get("icon", ""))
        for iid, info in table.items():
            if info["farmable"]:
                add(info["icon"])

        # 4) 档案/周常固定资源图标
        for iid in PROFILE_ITEM_IDS:
            add(item_icons.url_for_id(iid))
    finally:
        con.close()

    out = []
    for url in urls:
        name = item_icons.cache_name(url)
        if name:
            out.append({"name": name, "url": url, "tier": 0,
                        "owner": "item_icons", "kind": "item_icon",
                        "bytes": 20 * 1024})
    return out


def build_plan(tiers: tuple[int, ...] | None = None) -> list[dict]:
    """返回按档位排序的素材清单：[{name,url,tier,owner,kind}]（name 去重）。"""
    want = set(tiers) if tiers is not None else {t for t, _ in TIERS}
    plan: list[dict] = []
    seen: set[str] = set()

    def add(name: str, url: str, tier: int, owner: str,
            kind: str = "", bytes_hint: int = 0) -> None:
        if not name or not url or name in seen or tier not in want:
            return
        seen.add(name)
        entry = {"name": name, "url": url, "tier": tier,
                 "owner": str(owner), "kind": kind}
        if bytes_hint:
            entry["bytes"] = int(bytes_hint)
        plan.append(entry)

    con = _conn()
    try:
        bond_art: dict[str, tuple[str, str]] = {}
        if 3 in want:
            try:
                for svt, cid, art in con.execute(
                        "SELECT b.svt_id, b.ce_id, d.art_url FROM bond_ce b"
                        " LEFT JOIN ce_details d ON d.id = b.ce_id"):
                    if art:
                        bond_art[str(svt)] = (str(cid), art)
            except sqlite3.Error:
                bond_art = {}

        if 0 in want:
            for sid, in con.execute(
                    "SELECT id FROM servant_entities WHERE cn_released=1 ORDER BY CAST(id AS INTEGER)"):
                add(f"face_{sid}.png", FACE_URL.format(sid=sid), 0, sid, "avatar")
            for it in _item_icon_plan():
                add(it["name"], it["url"], 0, it["owner"], it["kind"],
                    int(it.get("bytes") or 0))

        if {1, 2, 3} & want:
            for sid, cn_blob, jp_blob, rarity in con.execute(
                    "SELECT c.id, c.current_data, c.latest_data, s.rarity FROM servant_card_entities c"
                    " JOIN servant_entities s ON s.id = c.id"
                    " WHERE s.cn_released=1 AND c.current_data IS NOT NULL"):
                try:
                    cn = json.loads(zlib.decompress(cn_blob)) if cn_blob else None
                    jp = json.loads(zlib.decompress(jp_blob)) if jp_blob else None
                except Exception:
                    continue
                model = cn or jp or {}
                if int(rarity or 0) < 4:          # 只预热 4★/5★
                    continue
                # 与 db.load_card_model / card.render_cards 的选图口径一致：
                # 有日服 art_urls 用日服，否则用国服；url 原样做缓存键。
                art_src = jp if (jp and jp.get("art_urls")) else (
                    cn if (cn and cn.get("art_urls")) else None)
                src = art_src or cn or jp or {}
                raw_urls = [str(u) for u in (src.get("art_urls") or []) if u]
                canonical = str(src.get("art_url") or model.get("art_url") or "")
                canonical = canonical.replace("/CN/", "/JP/") if canonical else ""

                if int(rarity or 0) >= 5:
                    # 五星：T1 只放主立绘（单张），其余再临/灵衣放 T2。
                    canonical_url = canonical or (raw_urls[0] if raw_urls else "")
                    if 1 in want and canonical_url:
                        add(art_cache_name(sid, canonical_url, canonical_url),
                            canonical_url, 1, sid, "art")
                    if 2 in want:
                        for u in raw_urls:
                            if u == canonical_url:
                                continue
                            add(art_cache_name(sid, u, canonical),
                                u, 2, sid, "art")
                else:
                    # 四星：不进 T1，单张留到 T2；其它立绘查询时按需/预取。
                    canonical_url = canonical or (raw_urls[0] if raw_urls else "")
                    if 2 in want and canonical_url:
                        add(art_cache_name(sid, canonical_url, canonical),
                            canonical_url, 2, sid, "art")
                if 1 in want:
                    for sk in model.get("skills") or []:
                        icon = sk.get("icon") or ""
                        if icon:
                            add(icon, SKILL_URL.format(name=icon), 1, sid,
                                "skill_icon")
                if 3 in want:
                    hit = bond_art.get(str(sid))
                    if hit:
                        add(f"bond_ce_{hit[0]}.png", hit[1], 3, sid, "bond_ce")

        if 4 in want:
            cols = {r[1] for r in con.execute("PRAGMA table_info(craft_essences)")}
            if {"id", "rarity"} <= cols:
                for cid, in con.execute(
                        "SELECT id FROM craft_essences WHERE rarity>=4 GROUP BY id"
                        " ORDER BY CAST(id AS INTEGER)"):
                    add(f"ce_{cid}.png", FACE_URL.format(sid=cid), 4, cid,
                        "ce_face")
    finally:
        con.close()
    plan.sort(key=lambda it: (it["tier"], it["name"]))
    return plan


def groups(plan: list[dict]) -> dict[str, set[str]]:
    """从者 id → 它需要的素材名（用来判断某张卡是否全热）。"""
    out: dict[str, set[str]] = {}
    for it in plan:
        out.setdefault(it["owner"], set()).add(it["name"])
    return out


def _entry_bytes(it: dict) -> int:
    return int(it.get("bytes") or KIND_BYTES.get(it.get("kind") or "", 0)
               or BYTES_HINT.get(it["tier"], 400 * 1024))


def plan_bytes(plan: list[dict]) -> int:
    return sum(_entry_bytes(it) for it in plan)


def tier_summary(plan: list[dict]) -> list[dict]:
    out = []
    for tier, label in TIERS:
        items = [it for it in plan if it["tier"] == tier]
        if not items:
            continue
        out.append({"tier": tier, "label": label, "files": len(items),
                    "bytes": sum(_entry_bytes(it) for it in items)})
    return out
