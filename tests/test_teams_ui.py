# -*- coding: utf-8 -*-
"""Chaldea 阵容卡：普通/支持冠位从者双模式、礼装数量与框内信息。"""
from core import teams_ui as tu


def _seat(sid, name, grand=False, ces=0, grand_cls=0, ce_base=9407800):
    return {
        "svt": sid, "name": name, "cls_key": "lancer" if grand else "caster",
        "rarity": 5, "np": 3 if grand else 1, "lv": 120 if grand else 90,
        "skills": [10, 10, 10], "append": [1, 0, 0, 1, 1],
        "grand": grand, "grand_cls": grand_cls, "backup": False,
        "ces": [{"id": ce_base + i, "lv": 15, "mb": True, "slot": i + 1}
                for i in range(ces)],
    }


def _model(grand: bool):
    seats = [_seat(300800, "恩奇都", grand=grand, ces=3, grand_cls=10003),
             _seat(2800100, "奥伯龙", grand=False, ces=2, ce_base=9407810)]
    return {
        "name": "测试关", "war": "终章", "ap": 40, "auto": False, "preview": False,
        "total": 1, "svt_name": "",
        "teams": [{"idx": 1, "user": "tester", "up": 7, "seats": seats,
                   "mc": {"id": 110, "name": "测试礼装"}, "mc_lv": 10}],
    }


def test_mode_detection_and_ce_limit():
    normal, grand = _model(False), _model(True)
    assert tu.is_grand_mode(normal) is False
    assert tu.is_grand_mode(grand) is True
    gseat, oseat = grand["teams"][0]["seats"]
    assert len(tu.display_ces(gseat, True)) == 3
    assert len(tu.display_ces(oseat, True)) == 1
    assert len(tu.display_ces(gseat, False)) == 1


def test_normal_mode_avatar_one_ce_and_badge():
    html = tu.build_html(_model(False))
    assert "{{" not in html
    assert '<span class="mode-badge normal">普通阵容</span>' in html
    assert 'mode-badge grand' not in html
    assert 'class="gw' not in html
    assert "art_300800" not in html
    assert "face_300800.png" in html and "face_2800100.png" in html
    # 2 席各只显示 1 张礼装，即使数据里有多张
    assert html.count('<div class="ce"') == 2
    assert "ceface_9407800.png" in html and "ceface_9407801.png" not in html
    assert "ceface_9407810.png" in html and "ceface_9407811.png" not in html
    # 顺序：头像（框内下方叠等级/技能）→ 紧接长方形礼装（150×68）→ 星级/名字
    assert html.index("face_300800.png") < html.index('class="ginfo"') < html.index('class="ce"') < html.index('class="nend"')
    assert 'class="ginfo" style="bottom:0px"' in html
    assert 'class="ce" style="top:150px;width:150px;height:68px"' in html
    assert 'class="nwrap" style="width:150px;height:218px"' in html
    assert 'class="nend" style="top:222px;width:150px"' in html
    assert "10/10/10　追1/0/0/1/1" in html


def test_grand_mode_portrait_ces_and_badge():
    html = tu.build_html(_model(True))
    assert "{{" not in html
    assert '<span class="mode-badge grand">支持冠位从者</span>' in html
    assert 'mode-badge normal' not in html
    assert html.count('class="gw') == 2
    assert 'class="gw gd"' in html and 'class="gw plain"' in html
    assert "art_300800_n.png" in html and "art_2800100_n.png" in html
    assert "face_300800.png" not in html and "face_2800100.png" not in html
    # 冠位席 3 张 + 普通席 1 张（数据里普通席有 2 张也只取 1）
    assert html.count('class="gce"') == 4
    # 满破用旅程卡同款图标，不再用「·满」文字
    assert "·满" not in html and html.count("grand/ce_mb_star.png") == 4
    # 等级/技能移入框内：等级在上，技能另起一行
    assert "冠位 Lv" not in html and "Lv120" in html and "Lv90" in html
    assert 'class="gskills"' in html and "10/10/10　追1/0/0/1/1" in html
    assert "ceface_9407800.png" in html and "ceface_9407802.png" in html
    assert "ceface_9407810.png" in html and "ceface_9407811.png" not in html
    assert 'src="../assets/ce_9407800.png"' not in html
    assert "width:130px" in html  # 模式徽标固定宽度，避免末字溢出/看不清


def test_maps_for_fetcher():
    grand = _model(True)
    gm = tu.grand_map(grand)
    assert gm["art_300800_n.png"].endswith("/NarrowFigure/300800/300800@0.png")
    assert gm["ceface_9407800.png"].endswith("/EquipFaces/f_9407800" + "0.png")
    assert gm["grandcls_10003.png"].endswith("/ClassIcons/class1_10003.png")
    nm = tu.face_map(_model(False))
    assert nm["face_300800.png"].endswith("/Faces/f_3008000.png")
    assert "art_300800_n.png" not in nm


def test_ordinary_no_ce_placeholder_and_np_badge():
    m = _model(True)
    seats = m["teams"][0]["seats"]
    seats[1]["ces"] = []
    seats[0]["np"] = 5
    html = tu.build_html(m)
    assert "无礼装要求" in html
    assert 'class="np max">宝5</div>' in html
    assert 'class="np plain">宝1</div>' in html
    # 普通席严格 1 槽（w=150 时 ce_row_h=68），不占 3 槽高度；灰底仍不透明
    assert html.count('class="gce gempty-ce"') == 1
    assert 'class="gce gempty-ce" style="width:150px;height:68px"' in html
    assert "ceface_9407810.png" not in html
    # 冠位席固定 3 槽，礼装区高度 3*68+2*2=208
    assert '<div class="ces" style="height:208px">' in html
    assert '<div class="ces" style="height:68px">' in html


def test_grand_fixed_three_slots_missing_bond_slot_placeholder():
    m = _model(True)
    seat = m["teams"][0]["seats"][0]
    seat["ces"] = [
        {"id": 9407850, "lv": 15, "mb": True, "slot": 1},
        {"id": 9403520, "lv": 15, "mb": True, "slot": 3},
    ]
    html = tu.build_html(m)
    row_classes = __import__("re").findall(r'<div class="(gce[^"]*)"', html)
    # 第一席：槽1 礼装、槽2 灰占位、槽3 礼装；第二席普通席 1 槽礼装
    assert row_classes[:4] == ["gce", "gce gempty-ce", "gce", "gce"]
    assert 'class="gce gempty-ce" style="width:150px;height:68px"' in html


def test_grand_bond_ce_np_label_vs_normal_bond_icon():
    def _html(flag):
        m = _model(True)
        seat = m["teams"][0]["seats"][0]
        seat["grand_bond_skill_change"] = flag
        seat["ces"] = [
            {"id": 9407850, "lv": 15, "mb": True, "bond": False, "slot": 1},
            {"id": 9301480, "lv": 1, "mb": False, "bond": True, "slot": 2},
            {"id": 9403520, "lv": 15, "mb": True, "bond": False, "slot": 3},
        ]
        return tu.build_html(m)

    np_html = _html(True)
    assert '<span class="gbond gnp">NP</span>' in np_html
    assert "grand/bond_ce.png" not in np_html
    normal_html = _html(False)
    assert "grand/bond_ce.png" in normal_html
    assert "gbond gnp" not in normal_html


def test_normal_mode_np_gold_only_at_five():
    m = _model(False)
    seats = m["teams"][0]["seats"]
    seats[0]["np"] = 5
    seats[1]["np"] = 4
    html = tu.build_html(m)
    assert 'class="np max">宝5</div>' in html
    assert 'class="np plain">宝4</div>' in html
