# -*- coding: utf-8 -*-
"""2026 记录：来源分类（UP/歪/福袋/自选）、按获得时间倒序、同池合并计数。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _src() -> str:
    return (ROOT / "core" / "account_card.py").read_text(encoding="utf-8")


def test_four_source_kinds():
    src = _src()
    for kind in ('"up"', '"off"', '"bag"', '"gift"', '"pick"'):
        assert kind in src


def test_fubao_pool_marked_bag():
    src = _src()
    assert "classify_pool" in src and '"chargeStone"' in src


def test_off_banner_marked_off():
    src = _src()
    assert "src = _pool_source(gid, sid)" in src and "source_for" in src


def test_pool_attribution_before_non_gacha():
    """先找卡池归属，找不到再看是不是自选：逐抽记录不全时不能直接判成自选。"""
    src = _src()
    i_pool = src.index('gid = match_pool(sid, ts) or attribute_pool(sid, ts)')
    i_self = src.index('elif is_non_gacha(ts):')
    assert i_pool < i_self


def test_groups_sorted_by_acquire_time_desc():
    src = _src()
    assert 'year_pools.sort(key=lambda e: -e["ts"])' in src


def test_duplicates_counted_per_pool():
    src = _src()
    assert 'slot["count"] += 1' in src


def test_year_stat_fields():
    src = _src()
    for key in ('"up": ycount["up"]', '"off": ycount["off"]',
                '"bag": ycount["bag"]',
                '"self": ycount["self"] + ycount["gift"] + ycount["pick"]'):
        assert key in src


def test_collection_summary_uses_full_server_denominator():
    src = _src()
    assert 'year_mine = len(new_ids & have)' in src
    assert '图鉴 {model.get("year_mine", 0)} / {model.get("year_all", 0)}' in src


def test_hist_source_checks_featured_list():
    """逐抽记录命中的五星按池类型/UP/可获得名单判定，不能一律算 up。"""
    src = _src()
    i = src.index('逐抽记录里今年出的五星')
    body = src[i:i + 1200]
    assert "src = _pool_source(gid, sid)" in body


def test_year_includes_copy_obtained_this_year():
    """图鉴首次获得很早、但今年又拿到一只（自选券）也要进年度记录。"""
    src = _src()
    assert "④ 图鉴首次获得是很久以前" in src
    assert '"_src = "gift"' in src or 'src = "gift"' in src


def test_gift_and_pick_are_separate_tiles():
    """赠送（所罗门）和自选（特斯拉）不是同一个池子，不能并进同一个框。"""
    src = _src()
    assert 'kind = "自选" if g["src"] == "pick" else "赠送"' in src
    assert 'gkey = f"s:{kind}:{g.get(\'got\')}"' in src


def test_normal_servant_category_maps_db_label():
    """CN 库常驻分类是「圣晶石常驻」，来源判定必须归一成「常驻」。"""
    from core.account_card import _normal_servant_category

    assert _normal_servant_category("圣晶石常驻") == "常驻"
    assert _normal_servant_category("剧情限定") == "剧情限定"
    assert _normal_servant_category(None) == ""
    src = _src()
    assert 'return _normal_servant_category((svt.get(sid) or {}).get("gacha"))' in src
