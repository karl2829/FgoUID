# -*- coding: utf-8 -*-
"""从者资料细分卡：条数、套号、双入口、缺失数据与模板占位符。"""
from __future__ import annotations

import re
import sys
import types

if "pytakumi" not in sys.modules:
    sys.modules["pytakumi"] = types.SimpleNamespace(html_to_pic=lambda *a, **k: b"")

from core import servant_detail as sd  # noqa: E402
from core import servant_detail_card as sc  # noqa: E402


def test_parse_precise_digit_is_cno_not_set():
    assert sd.parse_query("技能2") == ("skills", "2", 1, True)
    assert sd.parse_query("技能 2") == ("skills", "2", 1, True)
    assert sd.parse_query("技能 No.2") == ("skills", "No.2", 1, True)
    assert sd.parse_query("技能 #2") == ("skills", "#2", 1, True)


def test_parse_name_with_set():
    assert sd.parse_query("技能 蓝呆 2") == ("skills", "蓝呆", 2, True)
    assert sd.parse_query("宝具 玛修 3") == ("np", "玛修", 3, True)


def test_parse_no_space_name_is_invalid():
    assert sd.parse_query("技能蓝呆") == ("skills", "", 1, False)
    assert sd.parse_query("追加技能蓝呆") == ("append", "", 1, False)


def test_parse_append_has_no_set_but_accepts_number_arg():
    assert sd.parse_query("追加技能2") == ("append", "2", 1, True)
    assert sd.parse_query("追加技能 蓝呆") == ("append", "蓝呆", 1, True)


def test_single_servant_counts():
    for mode, n in (("skills", 3), ("np", 1), ("append", 5)):
        built = sd.build("100100", mode)
        assert built["missing"] is False
        if mode == "np":
            assert built["detail"]["np"]["name"]
        else:
            assert len(built["detail"]["items"]) == n


def test_multi_form_skills_and_np():
    b1 = sd.build("800100", "skills", 1)
    b2 = sd.build("800100", "skills", 2)
    assert b1["total"] == 3 and b2["index"] == 2
    assert b1["detail"]["items"][0]["name"] != b2["detail"]["items"][0]["name"]
    assert "fgo从者技能" in b1["hint"] and "2" in b1["hint"]

    np2 = sd.build("800100", "np", 2)
    assert np2["total"] == 3 and np2["detail"]["np"]["name"]


def test_multi_np_variants():
    b = sd.build("200100", "np", 2)
    assert b["total"] >= 2
    assert "fgo从者宝具" in b["hint"]


def test_missing_append_data_is_unknown_not_filled():
    b = sd.build("1700100", "append")
    assert b["missing"] is False
    assert b["detail"]["items"] == []
    assert "追加技能" in b["detail"]["missing"]


def test_missing_servant():
    assert sd.build("999999", "skills")["missing"] is True


def test_html_has_no_placeholders_and_no_personal_timestamp():
    for mode in ("skills", "np", "append"):
        html = sc.build_html(sd.build("100100", mode))
        assert "{{" not in html
        assert "数据截至" not in html
        assert "TYPE-MOON" in html


def test_text_fallback_has_three_skills():
    text = sd.format_text(sd.build("100100", "skills"))
    assert "1." in text and "2." in text and "3." in text
    assert "领袖气质" in text


def test_face_cache_name_is_per_servant():
    a = sd.build("100100", "skills")["brief"]
    b = sd.build("800100", "skills")["brief"]
    assert a["face_name"] != b["face_name"]
    assert a["face_name"].startswith("face_")


def test_melusine_first_np_is_damage_not_buff():
    b = sd.build("304800", "np", 1)
    np = b["detail"]["np"]
    assert np["name"] == "尚未知晓的无垢湖光"
    descs = [e.get("desc") for e in np.get("effects") or []]
    assert "对敌方单体发动超强大的攻击" in descs
    dmg = next(e for e in np["effects"] if e.get("desc") == "对敌方单体发动超强大的攻击")
    assert dmg["values"][0] == "900%"


def test_musashi_np_fixed_special_attack_is_150_percent():
    b = sd.build("101700", "np")
    eff = next(e for e in b["detail"]["np"]["effects"] if "特攻" in (e.get("desc") or ""))
    assert eff["desc"] == "对〔他人格〕〔月之癌〕特攻"
    assert eff.get("fixed") == "150%"
    html = sc.build_html(b)
    assert "固定值 150%" in html


def test_header_uses_class_icon_and_shows_camp_traits():
    b = sd.build("100100", "skills")
    assert b["brief"]["class_icon"] == "cls_saber.png"
    assert b["brief"]["camp"] == "地"
    assert "龙" in b["brief"]["traits"]
    html = sc.build_html(b)
    assert "cls_saber.png" in html
    assert '<div class="classline">' in html
    assert '<div class="traits-text">' in html
    body = html.split("<body>", 1)[1]
    assert "阵营" not in body and "特性" not in body
    assert "剑" not in body.split('<div class="info">')[1].split('<div class="sec-h">')[0]
    block = html.split('<div class="traits-text">', 1)[1].split('<div class="sec-h">', 1)[0]
    text = re.sub(r"<[^>]+>", "", block).replace("◇", "", 1).strip()
    assert text.split(" · ")[0] == "地"
    assert text.count("地") == 1
    assert 1 <= block.count('class="tline"') <= 2
    body = html.split("<body>", 1)[1]
    assert body.find('class="classline"') < body.find('class="name theme-title"') < body.find('class="traits-text"')


def test_info_module_has_no_extra_chrome():
    html = sc.build_html(sd.build("100100", "skills"))
    body = html.split("<body>", 1)[1]
    top = body.split('<div class="info">', 1)[0]
    assert "F G O U I D" in top and "从者技能" in top
    assert "No.002" in top
    assert "从者资料" not in body
    assert "圣晶石" not in body
    assert "fgo从者技能" not in body
    assert "画师" not in body and "声优" not in body
    assert "info-panel" not in body
    assert "hintline" not in body


def test_card_title_matches_mode():
    assert sd.build("100100", "skills")["card_title"] == "从者技能"
    assert sd.build("100100", "np")["card_title"] == "从者宝具"
    assert sd.build("100100", "append")["card_title"] == "从者追加技能"
    html = sc.build_html(sd.build("100100", "np"))
    body = html.split("<body>", 1)[1]
    top = body.split('<div class="info">', 1)[0]
    assert "从者宝具" in top and "从者资料" not in top


def test_set_line_and_end_mark():
    html = sc.build_html(sd.build("100100", "skills"))
    assert '<div class="sec-h">' in html
    assert ">持有技能<" in html
    assert "共 1 套技能" in html
    assert html.find("持有技能") < html.find("共 1 套技能")
    assert '<div class="rule"></div>' in html
    assert '<div class="orn"><i></i><b></b><i></i></div>' in html
    assert html.rstrip().endswith("</html>")


def test_traits_wrap_max_two_lines_with_ellipsis():
    values = [f"特性{i}" for i in range(30)]
    lines = sc._wrap_traits(values)
    assert len(lines) == 2
    assert lines[1].endswith("…")


def test_append_detail_keeps_game_text_without_level_label():
    html = sc.build_html(sd.build("100100", "append"))
    assert "宝具值已达10%" in html
    assert "〔数值〕" not in html
    assert "Lv.1 → Lv.10" not in html
    assert "宝具值增加" not in html


def test_append_has_no_set_count():
    html = sc.build_html(sd.build("100100", "append"))
    assert "共 1 套技能" not in html


def test_traits_uses_left_rule_not_marker():
    html = sc.build_html(sd.build("100100", "skills"))
    assert "traits-mark" not in html
    assert 'class="tlines"' in html
    css = sc.TEMPLATE.read_text(encoding="utf-8")
    assert "border-left:2px solid var(--g48)" in css


def test_avatar_is_centered_square():
    html = sc.build_html(sd.build("100100", "skills"))
    face = html.split('<div class="face">', 1)[1].split("</div>", 1)[0]
    assert "<img" in face and "style=" not in face
    css = sc.TEMPLATE.read_text(encoding="utf-8")
    assert "width:96px;height:96px" in css
    assert ".who{display:flex;align-items:center" in css


def test_long_name_shrinks_then_ellipsis():
    name, size = sc._fit_name("阿" * 40)
    assert size == 22
    assert name.endswith("…")
    assert sc._cw(name) * size <= 840


def test_png_height_reader():
    png = (b"\x89PNG\r\n\x1a\n" + (13).to_bytes(4, "big") + b"IHDR"
           + (100).to_bytes(4, "big") + (3904).to_bytes(4, "big"))
    assert sc._png_height(png) == 3904


def test_rule_orn_and_footer_order():
    html = sc.build_html(sd.build("100100", "skills"))
    assert '<div class="rule"></div>' in html
    assert '<div class="orn"><i></i><b></b><i></i></div>' in html
    assert html.rindex('class="orn"') < html.index("<footer")
    assert "hintline" not in html.split("<body>", 1)[1]


def test_class_skills_mode_variable_count():
    b = sd.build("100100", "class")
    assert b["mode"] == "class"
    assert b["title"] == "职阶技能"
    assert b["set_line"] == "共 2 个"
    assert [x["name"] for x in b["detail"]["items"]] == ["对魔力 A", "骑乘 B"]
    html = sc.build_html(b)
    body = html[html.index('<div class="list">'):]
    assert "对魔力 A" in body and "自身的弱化耐性提升" in body
    assert "20%" in body and "8%" in body
    assert "Lv." not in body and "CD " not in body and "∅" not in body
    assert "第 1 套" not in body


def test_class_skills_empty_message():
    b = sd.build("601400", "class")
    assert b["detail"]["items"] == []
    assert "没有职阶技能数据" in b["detail"]["missing"]
    assert "共" not in b["set_line"]


def test_class_parse_forms_and_no_sets():
    mode, arg, set_no, ok = sd.parse_query("职阶技能 蓝呆")
    assert (mode, arg, set_no, ok) == ("class", "蓝呆", 1, True)
    mode, arg, set_no, ok = sd.parse_query("职阶技能2")
    assert (mode, arg, set_no, ok) == ("class", "2", 1, True)
    mode, arg, set_no, ok = sd.parse_query("职阶技能 蓝呆 2")
    assert (mode, arg, set_no, ok) == ("class", "", 1, False)


def test_class_text_fallback_has_no_level():
    txt = sd.format_text(sd.build("100100", "class"))
    assert "对魔力 A" in txt and "骑乘 B" in txt
    assert "Lv." not in txt and "CD" not in txt


def test_class_fixed_values_cover_common_variants():
    b = sd.build("2501200", "class")
    html = sc.build_html(b)
    body = html[html.index('<div class="list">'):]
    assert "弱化耐性提升(20%)" in body
    assert "暴击星掉落率提升(20%)" in body
    assert "暴击率提升" not in body
    assert "每回合获得4个暴击星" in body
    assert "每回合获得宝具值(4%)" in body
    assert "Lv." not in body and "∅" not in body


def test_class_composite_skill_resolves_nested_values():
    b = sd.build("4000100", "class")
    html = sc.build_html(b)
    block = html[html.index("逆光 EX"):]
    assert "力指令卡性能提升(3回合)(20%)" in block
    assert "宝具值小幅增加(10%)" in block
    assert "最大生命值减少(3回合)(1000)" in block
    assert "97073" not in html and "97073.3%" not in html
    assert "道具作成 B" in html and "8%" in html


def test_append_skills_have_japanese_names():
    html = sc.build_html(sd.build("100100", "append"))
    assert "追撃技巧向上" in html
    assert "対ライダー攻撃適性" in html


def test_class_skills_have_japanese_names():
    html = sc.build_html(sd.build("100100", "class"))
    assert "対魔力 A" in html and "騎乗 B" in html


def test_skill_card_has_atk_hp_stats_and_ranks():
    b = sd.build("100100", "skills")
    assert b["brief"]["atk"] == 11221 and b["brief"]["hp"] == 15150
    html = sc.build_html(b)
    assert 'class="info-stats"' in html
    assert "11,221" in html and "15,150" in html
    from core.servant_rank import ranks_for
    ranks = ranks_for("100100") or {}
    r = (ranks.get("atk") or {})
    assert "职阶" in html and "全从者" in html
    assert f"全从者 <b>{int(r['all_rank'])}</b>/{int(r['all_total'])}" in html


def test_stats_on_all_detail_modes():
    for mode in ("skills", "np", "append", "class"):
        html = sc.build_html(sd.build("100100", mode))
        assert 'class="info-stats"' in html
        assert "11,221" in html and "15,150" in html
        assert "职阶" in html and "全从者" in html


def test_unobtainable_skill_card_rank_shows_dash():
    b = sd.build("1700100", "skills")     # 所罗门：不可获得
    html = sc.build_html(b)
    assert 'class="info-stats"' in html
    assert '<div class="rk">-</div>' in html
