# -*- coding: utf-8 -*-
"""热点素材分档、预取与预热估算（纯计算，不联网）。"""
from __future__ import annotations

import inspect
import sqlite3

from core import db, hot_assets, item_icons, prewarm
from core.art_names import art_cache_name
from core.db import DB_PATH


def _con():
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)


def test_plan_is_ordered_by_tier():
    plan = hot_assets.build_plan()
    assert plan, "热点清单为空"
    tiers = [it["tier"] for it in plan]
    assert tiers == sorted(tiers), "没有按档位排序"
    assert tiers[0] == 0 and tiers[-1] <= 4
    assert all(it["kind"] for it in plan)


def test_plan_has_faces_for_every_cn_servant():
    con = _con()
    try:
        n = con.execute("SELECT COUNT(*) FROM servant_entities WHERE cn_released=1").fetchone()[0]
    finally:
        con.close()
    faces = [it for it in hot_assets.build_plan()
             if it["tier"] == 0 and it["kind"] == "avatar"]
    assert len(faces) == n


def test_plan_names_are_unique():
    names = [it["name"] for it in hot_assets.build_plan()]
    assert len(names) == len(set(names))


def test_plan_item_icons_are_deduped_by_url_and_canonical():
    plan = hot_assets.build_plan()
    icons = [it for it in plan if it["kind"] == "item_icon"]
    assert icons
    urls = {it["url"] for it in icons}
    names = {it["name"] for it in icons}
    assert len(icons) == len(urls) == len(names)
    for it in icons:
        assert it["name"] == item_icons.cache_name(it["url"])
        assert it["tier"] == 0
    assert sum(it["bytes"] for it in icons) < 10 * 1024 * 1024
    assert item_icons.asset_for_id(46) in names


def test_only_high_rarity_art_is_warmed():
    con = _con()
    try:
        low = {r[0] for r in con.execute(
            "SELECT id FROM servant_entities WHERE cn_released=1 AND rarity < 4")}
    finally:
        con.close()
    art = {it["owner"] for it in hot_assets.build_plan()
           if it["kind"] == "art" and it["tier"] in (1, 2)}
    assert not (art & low), "低星立绘不该进预热清单"


def test_estimate_minutes_is_sane():
    assert prewarm.estimate_minutes(0) == 1
    one_min = prewarm.estimate_minutes(130 * 1024 * 60, bps=130 * 1024)
    assert one_min == 1
    two_min = prewarm.estimate_minutes(130 * 1024 * 120, bps=130 * 1024)
    assert two_min == 2


def test_prewarm_defaults():
    sig = inspect.signature(prewarm.run_all).parameters
    assert sig["workers"].default == 4
    assert sig["time_budget"].default == 45 * 60
    assert sig["tiers"].default == (0, 1)


def test_hot_plan_tiers_follow_locality_split():
    """T0 头像+道具图标；T1 技能+五星单张；T2 其余立绘；4★单张不进 T1。"""
    plan = hot_assets.build_plan()
    t0 = {it["name"] for it in plan if it["tier"] == 0}
    t1 = {it["name"] for it in plan if it["tier"] == 1}
    t2 = {it["name"] for it in plan if it["tier"] == 2}
    t1_skills = {it["name"] for it in plan if it["tier"] == 1
                 and it["kind"] == "skill_icon"}
    t1_art = {it["name"] for it in plan if it["tier"] == 1
              and it["kind"] == "art"}
    t2_art = {it["name"] for it in plan if it["tier"] == 2
              and it["kind"] == "art"}

    con = _con()
    try:
        ids = [str(r[0]) for r in con.execute(
            "SELECT id FROM servant_entities WHERE cn_released=1 AND rarity>=4")]
        expected_five = int(con.execute(
            "SELECT COUNT(*) FROM servant_entities"
            " WHERE cn_released=1 AND rarity=5").fetchone()[0])
    finally:
        con.close()

    for sid in ids:
        model = db.load_card_model(sid)
        assert model
        rarity = int(model.get("rarity") or 0)
        for sk in model.get("skills") or []:
            icon = sk.get("icon")
            if icon:
                assert icon in t1_skills, (sid, icon)
        urls = [str(u) for u in (model.get("art_urls") or []) if u]
        canonical = str(model.get("art_url") or "")
        canonical_url = canonical or (urls[0] if urls else "")
        if rarity >= 5:
            assert canonical_url
            assert art_cache_name(sid, canonical_url, canonical_url) in t1_art
            for url in urls:
                if url != canonical_url:
                    assert art_cache_name(sid, url, canonical) in t2_art, (sid, url)
        else:
            assert not (t1_art & {art_cache_name(sid, u, canonical) for u in urls})
            if canonical_url:
                assert art_cache_name(sid, canonical_url, canonical) in t2_art
    # 五星所有立绘都在 T1/T2 的并集里
    five = [sid for sid in ids if (db.load_card_model(sid) or {}).get("rarity") == 5]
    assert len(five) == expected_five
    assert not (t1 - t1_skills - t1_art)
    assert t0 and t2
