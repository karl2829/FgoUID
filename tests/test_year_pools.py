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


def test_stored_year_gift_regular_is_reattributed_to_drawn_banner():
    """旧年卡里把常驻歪卡误记成赠送时，读档迁移应归回当天抽得最多的石抽池。"""
    from core.account_card import refresh_year_pool_attribution

    ts = 1798540620
    model = {
        "year": 2027,
        "year_pools": [
            {"gid": 5004541, "kind": "限定", "name": "新年2027 领主洛格雷斯推荐召唤",
             "draws": 606, "ts": ts, "cards": [
                 {"svt_id": 106500, "src": "up", "count": 5, "pool_id": 5004541, "ts": ts}]},
            {"gid": 0, "kind": "赠送", "name": "赠送", "draws": 0, "ts": ts + 60,
             "cards": [{"svt_id": 501900, "src": "gift", "count": 1, "pool_id": 0,
                        "ts": ts + 60}]},
        ],
        "year_stat": {"total": 6, "up": 5, "off": 0, "bag": 0, "self": 1,
                      "bag_times": 1, "unknown": 0, "draws": 5, "rate": 100.0},
    }
    meta = {"sync": {"nums": {"5004541": 606, "5004504": 11}}}
    rows = [
        {"id": 5004541, "name": "新年2027 领主洛格雷斯推荐召唤", "gacha_type": "stone",
         "started_at": ts - 3600, "ended_at": ts + 86400,
         "featured": [106500], "available": []},
        {"id": 5004504, "name": "福袋召唤2027", "gacha_type": "chargeStone",
         "started_at": ts - 3600, "ended_at": ts + 86400,
         "featured": [], "available": [204800]},
    ]
    refresh_year_pool_attribution(model, meta, pool_rows=rows,
                                  categories={501900: "圣晶石常驻"})
    assert [e["kind"] for e in model["year_pools"]] == ["限定"]
    cards = model["year_pools"][0]["cards"]
    moved = next(c for c in cards if int(c["svt_id"]) == 501900)
    assert moved["src"] == "off" and int(moved["pool_id"]) == 5004541
    st = model["year_stat"]
    assert st["total"] == 6 and st["up"] == 5 and st["off"] == 1
    assert st["self"] == 0 and st["draws"] == 6
    assert abs(st["rate"] - 5 / 6 * 100) < 1e-9
    assert model["year_pools"][0]["draws"] == 606


def test_historical_normal_unknown_is_attributed_from_drawn_pool():
    """往年读档也应按当时抽过的石抽池归属常驻五星，与当年口径一致。"""
    from core.account_card import refresh_year_pool_attribution

    ts = 1770000000
    model = {
        "year": 2026,
        "year_pools": [{
            "gid": 0, "kind": "未知", "name": "来源未确定", "draws": 0, "ts": ts,
            "cards": [{"svt_id": 501900, "src": "unknown", "count": 1,
                       "pool_id": 0, "ts": ts}],
        }],
        "year_stat": {"total": 1, "up": 0, "off": 0, "bag": 0, "self": 0,
                      "unknown": 1, "draws": 0, "rate": 0.0},
    }
    rows = [{"id": 5004000, "name": "2026 推荐召唤", "gacha_type": "stone",
             "started_at": ts - 3600, "ended_at": ts + 86400,
             "featured": [999999], "available": []}]
    meta = {"sync": {"nums": {"5004000": 120}}}
    refresh_year_pool_attribution(
        model, meta, pool_rows=rows, categories={501900: "圣晶石常驻"})
    card = model["year_pools"][0]["cards"][0]
    assert card["src"] == "off" and int(card["pool_id"]) == 5004000
    assert model["year_stat"]["unknown"] == 0
    assert model["year_stat"]["off"] == 1
