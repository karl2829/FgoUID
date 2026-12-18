# -*- coding: utf-8 -*-
"""热点素材分档 & 预热估算（纯计算，不联网）。"""
import inspect
from core import hot_assets, prewarm


def test_plan_is_ordered_by_tier():
    plan = hot_assets.build_plan()
    assert plan, "热点清单为空"
    tiers = [it["tier"] for it in plan]
    assert tiers == sorted(tiers), "没有按档位排序"
    assert tiers[0] == 0 and tiers[-1] <= 4


def test_plan_has_faces_for_every_cn_servant():
    import sqlite3

    from core.db import DB_PATH

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        n = con.execute("SELECT COUNT(*) FROM servant_entities WHERE cn_released=1").fetchone()[0]
    finally:
        con.close()
    faces = [it for it in hot_assets.build_plan() if it["tier"] == 0]
    assert len(faces) == n


def test_plan_names_are_unique():
    names = [it["name"] for it in hot_assets.build_plan()]
    assert len(names) == len(set(names))


def test_only_high_rarity_art_is_warmed():
    import sqlite3

    from core.db import DB_PATH

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        low = {r[0] for r in con.execute(
            "SELECT id FROM servant_entities WHERE cn_released=1 AND rarity < 4")}
    finally:
        con.close()
    art = {it["owner"] for it in hot_assets.build_plan() if it["tier"] == 1}
    assert not (art & low), "低星立绘不该进热点清单"


def test_estimate_minutes_is_sane():
    assert prewarm.estimate_minutes(0) == 1
    one_min = prewarm.estimate_minutes(130 * 1024 * 60, bps=130 * 1024)
    assert one_min == 1
    two_min = prewarm.estimate_minutes(130 * 1024 * 120, bps=130 * 1024)
    assert two_min == 2


def test_prewarm_defaults_to_four_workers():
    sig = inspect.signature(prewarm.run_all).parameters
    assert sig["workers"].default == 4
    assert sig["time_budget"].default == 90 * 60


def test_hot_plan_covers_all_five_star_assets():
    """热点 T0-T2 覆盖全部五星头像、五星技能与五星所有立绘（含再临/灵衣）。"""
    import sqlite3

    from core import db
    from core.art_names import art_cache_name
    from core.db import DB_PATH

    plan = hot_assets.build_plan()
    faces = {it["name"] for it in plan if it["tier"] == 0}
    arts = {it["name"] for it in plan if it["tier"] == 1}
    skills = {it["name"] for it in plan if it["tier"] == 2}

    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        ids = [str(r[0]) for r in con.execute(
            "SELECT id FROM servant_entities WHERE cn_released=1 AND rarity=5")]
    finally:
        con.close()

    assert len(ids) == 192
    for sid in ids:
        model = db.load_card_model(sid)
        assert f"face_{sid}.png" in faces
        for url in model.get("art_urls") or []:
            assert art_cache_name(sid, url, model.get("art_url") or "") in arts, (sid, url)
        for sk in model.get("skills") or []:
            icon = sk.get("icon")
            if icon:
                assert icon in skills, (sid, icon)
