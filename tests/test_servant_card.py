# -*- coding: utf-8 -*-
"""从者卡：长名字缩字号、羁绊礼装模块、宝具标签配色、获取方式不压职阶。"""
import re
import sys
import types
from pathlib import Path

# 本机没装渲染器：cardkit 只在 build_traits 里导入，桩掉即可测 HTML
if "pytakumi" not in sys.modules:
    sys.modules["pytakumi"] = types.SimpleNamespace(html_to_pic=lambda *a, **k: b"")

from card import build  # noqa: E402
from core import db  # noqa: E402
from core.card import (_attach_ascension, _attach_bond, _attach_stat_ranks,
                        apply_set)  # noqa: E402

TPL = Path(__file__).resolve().parent.parent / "card" / "templates" / "servant_card_data.html"


def _html(sid: str) -> str:
    model = dict(db.load_card_model(sid) or {})
    _attach_bond(model, sid)
    return build.build_html(model)


def test_long_name_shrinks_to_fit_one_line():
    html = _html("402200")           # 阿尔托莉雅·潘德拉贡〔圣诞Alter〕
    m = re.search(r'class="name(?: theme-title)?" style="font-size:(\d+)px"', html)
    assert m and int(m.group(1)) <= 36


def test_short_name_keeps_default_size():
    m = re.search(r'class="name(?: theme-title)?" style="font-size:(\d+)px"', _html("100100"))
    assert m and int(m.group(1)) == 44


def test_bond_module_rendered_from_db():
    html = _html("100100")
    assert 'class="bond"' in html
    assert "星之王冠" in html


def test_bond_module_hidden_when_none():
    html = _html("1700100")          # 所罗门没有羁绊礼装
    assert 'class="bond"' not in html


def test_bond_effect_is_not_truncated():
    """羁绊礼装效果要完整显示，不能截断成 …（最长的一条约 99 字）。"""
    bond = db.servant_bond("205300")
    assert len(bond["effect"]) > 72
    html = _html("205300")
    seg = re.search(r'<div class="b4">(.*?)</div>', html, re.S)
    assert seg and seg.group(1) == bond["effect"]
    assert "…" not in seg.group(1)


def test_ce_effect_servant_placeholder_cleaned():
    """Atlas 的 [servantName id](职阶) 占位符要换成从者名。"""
    assert "[servantName" not in db.servant_bond("205300")["effect"]
    assert "图坦卡蒙" in db.servant_bond("205300")["effect"]


def test_multi_ascension_specs_rendered():
    """战斗形象差异：顶部已有基础属性，额外只列第3阶段 秩序·善（人）。"""
    model = dict(db.load_card_model("4000100"))
    _attach_ascension(model, "4000100")
    html = build.build_html(model)
    body = html.split("</style>", 1)[1]
    seg = re.search(r'<div class="asc-specs">(.*?)</div>', body, re.S)
    assert seg and "形态差异" in seg.group(1)
    assert "第3阶段" in seg.group(1) and "秩序·善（人）" in seg.group(1)
    assert "第1阶段" not in seg.group(1) and "地球总统" not in seg.group(1)
    assert "秩序·恶（星）" not in seg.group(1)
    assert "灵基 1·2" not in body and "灵基 4" not in body


def test_form_hint_is_structured():
    model = dict(db.load_card_model("800100"))
    variant, _, _ = apply_set(model, 2)
    html = build.build_html(variant)
    assert '<div class="setbar">' in html
    assert '<span class="sb-tag">形态 2 / 3</span>' in html
    assert '<span class="sb-ctx">奥特瑙斯</span>' in html
    assert "fgo玛修" in html and "下一形态 →" in html
    assert '<div class="np-mod">奥特瑙斯</div>' in html


def test_olga_shared_np_has_no_long_form_label():
    """所长（双技能组/共用宝具）：NP 标题不挂长阶段名，切换条用短阶段标签。"""
    model = dict(db.load_card_model("4000100"))
    variant, _, _ = apply_set(model, 1)
    html = build.build_html(variant)
    assert "战斗形象「第1阶段」" not in html
    assert "战斗形象「第2阶段」" not in html
    assert '<div class="np-mod">' not in html
    assert '<span class="sb-tag">套装 1 / 2</span>' in html
    assert '<span class="sb-ctx">第1/2阶段</span>' in html
    assert "下一套 →" in html
    assert "fgo所长 2" in html


def test_np_head_guards_nowrap():
    """NP 标题区不允许折行/挤占：主标题/英文/编号 nowrap，标签超长省略。"""
    tpl = TPL.read_text(encoding="utf-8")
    assert ".np-head .t{" in tpl and "white-space:nowrap" in tpl
    seg = tpl.split(".np-mod{", 1)[1].split("}", 1)[0]
    assert "text-overflow:ellipsis" in seg and "max-width" in seg


def test_multi_ascension_hidden_for_normal_servant():
    body = _html("100100").split("</style>", 1)[1]
    assert "asc-specs" not in body


def test_mash_skills_have_icons_and_jp_names():
    variant, _, _ = apply_set(dict(db.load_card_model("800100")), 1)
    html = build.build_html(variant)
    body = html.split("</style>", 1)[1]
    assert "skill_00400.png" in body and "skill_00403.png" in body
    assert "誉れ堅き雪花の壁" in body
    assert "sk-ico-none" not in body


def test_np_chips_use_distinct_colors():
    html = _html("100100")           # Buster / 对城宝具 / 全体攻击
    assert 'class="chip c-buster"' in html
    assert 'class="chip c-type"' in html
    assert 'class="chip c-aoe"' in html
    assert 'class="chip c-single"' not in html


def test_limited_pill_is_in_flow_not_absolute():
    tpl = TPL.read_text(encoding="utf-8")
    assert ".get{position:absolute" not in tpl
    html = _html("100100")
    head = html.split('class="hr-top"', 1)[1].split('class="name', 1)[0]
    assert 'class="get"' in head


def test_command_cards_bigger_than_before():
    tpl = TPL.read_text(encoding="utf-8")
    m = re.search(r"\.nums \.cards\{[^}]*height:(\d+)px", tpl)
    assert m and int(m.group(1)) >= 36


def test_stat_ranks_rendered():
    model = dict(db.load_card_model("100100"))
    _attach_stat_ranks(model, "100100")
    assert model["stat_ranks"] and model["stat_ranks"]["atk"]["all_total"] > 0
    html = build.build_html(model)
    assert html.count('<div class="rk">') == 2
    assert "职阶" in html and "全从者" in html


def test_unobtainable_card_shows_dash():
    model = dict(db.load_card_model("1700100"))   # 所罗门：不可获得
    _attach_stat_ranks(model, "1700100")
    assert model["stat_ranks"] is None
    html = build.build_html(model)
    assert html.count('class="rk">-</div>') == 2
