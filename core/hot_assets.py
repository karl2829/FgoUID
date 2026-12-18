# -*- coding: utf-8 -*-
"""热点图像清单：按「用得多、体积小」的顺序给素材分档。

规则见 ``docs/ASSETS-HOT.md``：

  0 头像   全部国服从者（含全部五星头像；列表卡/图鉴/羁绊/阵容/待强化都在用，便宜）
  1 立绘   五星全部立绘（art_urls 全量：再临 + 灵衣）+ 四星单张（从者卡主视觉，最大头）
  2 技能图标 4★/5★ 从者引用到的（含全部五星技能；跨从者共享，去重后很少）
  3 羁绊礼装 4★/5★ 从者（从者卡底部，体积接近立绘）
  4 礼装头像 4★/5★ 礼装（礼装列表/阵容用）

低温素材（1~3★ 立绘、非热点礼装大图等）不预热，用到时按需下载。
"""
from __future__ import annotations

import json
import sqlite3
import zlib

from .art_names import art_cache_name
from .db import DB_PATH

FACE_URL = "https://static.atlasacademy.io/JP/Faces/f_{sid}0.png"
SKILL_URL = "https://static.atlasacademy.io/JP/SkillIcons/{name}"

TIERS: list[tuple[int, str]] = [
    (0, "头像"),
    (1, "立绘"),
    (2, "技能图标"),
    (3, "羁绊礼装"),
    (4, "礼装头像"),
]
TIER_NAMES = dict(TIERS)

# 单文件体积提示（用来估算剩余时间；实际以下载耗时为准）
BYTES_HINT = {
    0: 31 * 1024,
    1: 563 * 1024,
    2: 21 * 1024,
    3: 643 * 1024,
    4: 64 * 1024,
}


def _conn():
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)


def build_plan(tiers: tuple[int, ...] | None = None) -> list[dict]:
    """返回按档位排序的素材清单：[{name,url,tier,owner}]（name 去重）。"""
    want = set(tiers) if tiers is not None else {t for t, _ in TIERS}
    plan: list[dict] = []
    seen: set[str] = set()

    def add(name: str, url: str, tier: int, owner: str) -> None:
        if not name or not url or name in seen or tier not in want:
            return
        seen.add(name)
        plan.append({"name": name, "url": url, "tier": tier, "owner": str(owner)})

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
                add(f"face_{sid}.png", FACE_URL.format(sid=sid), 0, sid)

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
                if 1 in want:
                    # 与 db.load_card_model / card.render_cards 的选图口径一致：
                    # 有日服 art_urls 用日服，否则用国服；url 原样做缓存键。
                    art_src = jp if (jp and jp.get("art_urls")) else (
                        cn if (cn and cn.get("art_urls")) else None)
                    src = art_src or cn or jp or {}
                    canonical = str(src.get("art_url") or model.get("art_url") or "")
                    canonical = canonical.replace("/CN/", "/JP/") if canonical else ""
                    if int(rarity or 0) >= 5:
                        # 五星：art_urls 全部立绘（再临 + 灵衣），命名与实际随机卡一致；
                        # 其中与 art_url 相同的那张用 art_<sid>.png，其余用 URL 哈希。
                        urls = [str(u) for u in (src.get("art_urls") or []) if u]
                        if not urls and canonical:
                            urls = [canonical]
                        for u in urls:
                            add(art_cache_name(sid, u, canonical), u, 1, sid)
                        if canonical and canonical not in urls:
                            add(art_cache_name(sid, canonical, canonical), canonical, 1, sid)
                    else:
                        # 四星：保留单张热点，兼容老婆卡/普通从者卡兜底缓存名。
                        if canonical:
                            add(art_cache_name(sid, canonical, canonical), canonical, 1, sid)
                if 2 in want:
                    for sk in model.get("skills") or []:
                        icon = sk.get("icon") or ""
                        if icon:
                            add(icon, SKILL_URL.format(name=icon), 2, sid)
                if 3 in want:
                    hit = bond_art.get(str(sid))
                    if hit:
                        add(f"bond_ce_{hit[0]}.png", hit[1], 3, sid)

        if 4 in want:
            cols = {r[1] for r in con.execute("PRAGMA table_info(craft_essences)")}
            if {"id", "rarity"} <= cols:
                for cid, in con.execute(
                        "SELECT id FROM craft_essences WHERE rarity>=4 GROUP BY id"
                        " ORDER BY CAST(id AS INTEGER)"):
                    add(f"ce_{cid}.png", FACE_URL.format(sid=cid), 4, cid)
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


def plan_bytes(plan: list[dict]) -> int:
    return sum(BYTES_HINT.get(it["tier"], 400 * 1024) for it in plan)


def tier_summary(plan: list[dict]) -> list[dict]:
    out = []
    for tier, label in TIERS:
        items = [it for it in plan if it["tier"] == tier]
        if not items:
            continue
        out.append({"tier": tier, "label": label, "files": len(items),
                    "bytes": sum(BYTES_HINT.get(tier, 0) for _ in items)})
    return out
