# -*- coding: utf-8 -*-
"""从者羁绊一览：默认 10+、职阶筛选、全部模式与模板填充。"""
from __future__ import annotations

from core import bond_list
from core.bond_list_card import bond_list_html


def _meta(**bonds) -> dict:
    return {"bonds": {str(k).lstrip("s"): v for k, v in bonds.items()}}


def test_parse_args():
    assert bond_list.parse_args("") == ("", False)
    assert bond_list.parse_args("术") == ("caster", False)
    assert bond_list.parse_args("术阶 全部") == ("caster", True)
    assert bond_list.parse_args("全部") == ("", True)
    assert bond_list.parse_args("额外") == ("extra", False)
    assert bond_list.parse_args("额外 全部") == ("extra", True)
    assert bond_list.parse_args("剑士") == ("saber", False)


def test_default_only_shows_bond_10_plus():
    m = bond_list.build(_meta(s100100=14, s100200=10, s500100=9))
    assert m["missing"] is False
    assert [g["rank"] for g in m["groups"]] == [14, 10]
    assert m["shown"] == 2
    assert m["total"] == 2
    assert m["owned"] == 3


def test_all_shows_every_bonded_servant():
    m = bond_list.build(_meta(s100100=14, s100200=10, s500100=9, s800100=1),
                        show_all=True)
    assert m["shown"] == 4
    assert m["ten_plus"] == 2
    assert [g["rank"] for g in m["groups"]] == [14, 10, 9, 1]


def test_sorted_by_bond_desc_then_rarity():
    m = bond_list.build(_meta(s100100=14, s100200=14), show_all=True)
    assert m["groups"][0]["rank"] == 14
    names = [x["svt_id"] for x in m["groups"][0]["items"]]
    assert names[0] == 100100          # 都是 5★，按名字排：阿尔托莉雅 < Alter
    assert m["max_rank"] == 14


def test_class_filter():
    m = bond_list.build(_meta(s100100=14, s500100=12, s900100=11), cls_key="caster")
    assert m["cls_cn"] == "魔术师"
    assert [x["svt_id"] for g in m["groups"] for x in g["items"]] == [500100]


def test_class_filter_extra():
    m = bond_list.build(_meta(s900100=11, s100100=14), cls_key="extra")
    assert [x["svt_id"] for g in m["groups"] for x in g["items"]] == [900100]


def test_cap_200():
    from core.db import _conn

    con = _conn()
    try:
        ids = [int(r[0]) for r in con.execute(
            "SELECT id FROM servant_entities WHERE cn_released=1 LIMIT 260")]
    finally:
        con.close()
    assert len(ids) > bond_list.MAX_ROWS
    bonds = {str(sid): 15 - (i % 6) for i, sid in enumerate(ids)}
    m = bond_list.build({"bonds": bonds}, show_all=True)
    assert m["shown"] == bond_list.MAX_ROWS
    assert m["capped"] is True


def test_missing_when_no_bonds_key():
    assert bond_list.build({})["missing"] is True
    assert bond_list.build({"bonds": {}})["groups"] == []


def test_text_fallback():
    txt = bond_list.text(bond_list.build(_meta(s100100=14, s100200=10)))
    assert "羁绊 14" in txt and "羁绊 10" in txt
    assert "fgo刷新" in bond_list.text({"missing": True})


def test_bond_cap_badge_from_friendship_exceed_count():
    meta = {
        "bonds": {"604200": 11, "100100": 14, "100300": 10, "100200": 5},
        "bonds_exceed": {"604200": 2, "100100": 4, "100300": 0, "100200": 0},
    }
    m = bond_list.build(meta, show_all=True)
    flat = {it["svt_id"]: it for g in m["groups"] for it in g["items"]}
    assert (flat[604200]["rank"], flat[604200]["rank_max"]) == (11, 12)
    assert (flat[100100]["rank"], flat[100100]["rank_max"]) == (14, 14)
    assert (flat[100300]["rank"], flat[100300]["rank_max"]) == (10, 10)
    assert (flat[100200]["rank"], flat[100200]["rank_max"]) == (5, 10)
    html = bond_list_html(m)
    assert '<div class="bd"' in html
    assert '>11/12</div>' in html
    assert '>14/14</div>' in html
    assert '>10/10</div>' in html
    assert '>5/10</div>' in html


def test_bond_unfull_count_after_ten_plus_chip():
    meta = {
        "bonds": {"604200": 11, "100100": 14, "100300": 10, "500100": 10, "100200": 5},
        "bonds_exceed": {"604200": 2, "100100": 4, "100300": 0, "500100": 1,
                         "100200": 0},
    }
    m = bond_list.build(meta)
    assert m["ten_plus"] == 4
    # 杀狐 11/12、500100 10/11 未满；14/14、10/10 已满；5/10 不足 10+ 不计
    assert m["ten_plus_unfull"] == 2
    html = bond_list_html(m)
    a = html.index('羁绊 10+ <b>4</b> 位')
    b = html.index('羁绊未满 <b>2</b> 位')
    assert a < b
    assert "羁绊未满 2 位" in bond_list.text(m)


def test_bond_unfull_all_mode_counts_low_bond_servants_too():
    meta = {
        "bonds": {"604200": 11, "100100": 14, "100300": 10, "500100": 10, "100200": 5},
        "bonds_exceed": {"604200": 2, "100100": 4, "100300": 0, "500100": 1,
                         "100200": 0},
    }
    m = bond_list.build(meta, show_all=True)
    assert m["ten_plus"] == 4
    # 全部模式列出 5 位：11/12、10/11、5/10 未满；14/14、10/10 已满
    assert m["ten_plus_unfull"] == 3
    html = bond_list_html(m)
    assert '羁绊未满 <b>3</b> 位' in html
    assert "羁绊未满 3 位" in bond_list.text(m)
    # 职阶筛选后只统计该职阶展示列表
    m_saber = bond_list.build(meta, cls_key="saber", show_all=True)
    # 剑阶：阿尔托莉雅 14/14、Lily 10/10 已满；Alter 5/10 未满
    assert m_saber["ten_plus_unfull"] == 1


def test_bond_unfull_ignores_unknown_cap_when_old_meta_missing_exceed():
    m = bond_list.build({"bonds": {"604200": 11}})
    assert m["ten_plus"] == 1 and m["ten_plus_unfull"] == 0
    assert "羁绊未满 <b>0</b> 位" in bond_list_html(m)


def test_bond_cap_clamped_to_16_and_missing_falls_back_to_rank_only():
    m = bond_list.build({"bonds": {"604200": 16, "100100": 11},
                         "bonds_exceed": {"604200": 9}}, show_all=True)
    flat = {it["svt_id"]: it for g in m["groups"] for it in g["items"]}
    assert flat[604200]["rank_max"] == 16
    assert flat[100100]["rank_max"] is None
    html = bond_list_html(m)
    assert '>16/16</div>' in html
    assert '>11</div>' in html
    assert '>11/' not in html


def test_mash_bond_cap_uses_base_5():
    # 官方响应里玛修的突破计数以 5 为基数；13 级、count=8 时游戏显示 13/13
    meta = {"bonds": {"800100": 13, "100100": 14},
            "bonds_exceed": {"800100": 8, "100100": 4}}
    m = bond_list.build(meta, show_all=True)
    flat = {it["svt_id"]: it for g in m["groups"] for it in g["items"]}
    assert (flat[800100]["rank"], flat[800100]["rank_max"]) == (13, 13)
    assert (flat[100100]["rank"], flat[100100]["rank_max"]) == (14, 14)
    html = bond_list_html(m)
    assert '>13/13</div>' in html
    assert '>13/15</div>' not in html
    assert '>13/14</div>' not in html


def test_template_placeholders_all_filled():
    html = bond_list_html(bond_list.build(_meta(s100100=14, s500100=12)))
    assert "{{" not in html
    assert "羁绊 14" in html and "羁绊 12" in html
    assert "阿尔托莉雅" in html


def test_template_class_scope_shown():
    html = bond_list_html(bond_list.build(_meta(s100100=14), cls_key="saber"))
    assert "剑士" in html


def test_owner_block_shows_master_and_uid():
    m = bond_list.build(_meta(s100100=14), owner={
        "name": "卡尔", "uid": "100000000001",
        "face": "face_100100.png", "face_url": "https://example/face.png",
        "push_name": "阿尔托莉雅",
    })
    html = bond_list_html(m)
    assert "卡尔" in html
    assert "UID 100000000001" in html
    assert "中意从者" not in html
    assert "face_100100.png" in html


def test_owner_block_placeholder_without_favorite():
    html = bond_list_html(bond_list.build(_meta(s100100=14)))
    assert "未知御主" in html
    assert "UID 未知" in html
    assert "中意从者" not in html
    assert "?" in html


def test_owner_nickname_color_is_parsed():
    from core import player_identity
    o = player_identity.build({"name": "[g]卡尔"}, "100100")
    html = player_identity.block(o)
    assert "[g]" not in html
    assert "卡尔" in html


def test_adaptive_avatar_layout():
    from core.bond_list_card import _layout
    assert _layout(0) == (100, 9)
    assert _layout(49) == (100, 9)
    assert _layout(50) == (86, 10)
    assert _layout(99) == (86, 10)
    assert _layout(100) == (74, 12)
    assert _layout(199) == (74, 12)
    assert _layout(200) == (64, 13)


def test_capped_note_counts_omitted():
    from core.bond_list_card import _note
    assert _note({"capped": True, "total": 250, "shown": 200, "limit": 200}) == \
        "另有 50 骑未展示（仅展示前 200 骑）"
    assert _note({"capped": False, "total": 20, "shown": 20, "limit": 200}) == ""
