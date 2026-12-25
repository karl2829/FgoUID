# -*- coding: utf-8 -*-
"""羁绊户口卡：5 户口及以上礼装与头像不能重叠。"""
import re

from core import bond_rank_card


def _g(n_ce: int, n_svt: int = 1):
    return {
        "count": n_ce,
        "ces": [{"ce_id": f"c{i}", "ce_no": str(i), "name": f"礼装{i}", "cond": ""}
                for i in range(n_ce)],
        "svts": [{"svt_id": i, "name": f"从者{i}", "rarity": 5, "cls_cn": "剑",
                  "jp": False, "asc": ""} for i in range(n_svt)],
    }


def test_five_ce_group_avatars_start_after_last_ce():
    html, _ = bond_rank_card._group_html(_g(5), 0)
    assert "礼装4" in html
    m = re.search(r'class="avs" style="left:(\d+)px', html)
    assert m and int(m.group(1)) == 474       # 72 + 5*78 + 12；第 5 张结束于 458
    assert int(m.group(1)) > 72 + 5 * bond_rank_card.CE_W - 4


def test_six_plus_ce_groups_show_all_and_reflow():
    html, _ = bond_rank_card._group_html(_g(6, 2), 0)
    assert "礼装5" in html
    m = re.search(r'class="avs" style="left:(\d+)px', html)
    assert m and int(m.group(1)) == 552


def test_form_markers_use_legend_not_avatar_overlay():
    g = _g(1, 2)
    g["svts"][0]["form_labels"] = [
        "战斗形象「第1阶段」", "战斗形象「第2阶段」", "战斗形象「简易灵衣：地球总统」"]
    g["svts"][1]["form_labels"] = ["战斗形象「穿刺兔女郎」"]
    html, _ = bond_rank_card._group_html(g, 0)
    # 非单阶段的组合从 ④ 起，一组只给一个编号
    assert '<span class="fm">④</span>' in html
    assert '<span class="fm">⑤</span>' in html
    assert "①②" not in html and "④⑤" not in html
    assert 'class="legend"' in html
    assert "战斗形象「第1阶段」" in html and "战斗形象「简易灵衣：地球总统」" in html
    assert "战斗形象「穿刺兔女郎」" in html
    assert "战斗形象「第1阶段」（" not in html


def test_single_stage_pattern_uses_fixed_marker_without_legend():
    g = _g(1, 2)
    g["svts"][0]["form_labels"] = ["战斗形象「第3阶段」"]
    g["svts"][1]["form_labels"] = ["战斗形象「第1阶段」"]
    html, _ = bond_rank_card._group_html(g, 0)
    assert '<span class="fm">③</span>' in html
    assert '<span class="fm">①</span>' in html
    assert 'class="legend"' not in html


def test_nonstage_markers_continue_across_groups():
    def g(form_labels, n_ce=1):
        x = _g(n_ce, 1)
        x["svts"][0]["form_labels"] = form_labels
        return x
    groups = [
        g(["战斗形象「第1阶段」", "战斗形象「第2阶段」"]),
        g(["战斗形象「第1阶段」", "战斗形象「第2阶段」"]),
    ]
    model = {"groups": groups, "jp_total": 0, "cls_cn": "", "count": None,
             "total_groups": len(groups), "total_svts": 2}
    html = bond_rank_card.build_html(model)
    assert '<span class="fm">④</span>' in html
    assert '<span class="fm">⑤</span>' in html
    assert html.count('<span class="fm">④</span>') == 1
    assert html.count('<span class="fm">⑤</span>') == 1


def test_match_badges_and_exact_highlight():
    g = _g(3, 1)
    g["match"] = "exact"
    g["match_label"] = "完全一致"
    html, _ = bond_rank_card._group_html(g, 0)
    assert 'class="panel exact"' in html
    assert '<span class="mt exact">完全一致</span>' in html
    g["match"] = "full"
    g["match_label"] = "完全匹配"
    html, _ = bond_rank_card._group_html(g, 0)
    assert 'class="panel exact"' not in html
    assert '<span class="mt full">完全匹配</span>' in html


def test_servant_model_html_sections_and_faces():
    g_exact = _g(2, 1)
    g_exact["match"] = "exact"
    g_exact["match_label"] = "完全一致"
    g_half = _g(1, 1)
    g_half["match"] = "half"
    g_half["match_label"] = "半匹配"
    model = {
        "mode": "servant",
        "svt": {"svt_id": 1, "name": "测试从者"},
        "combos": [{
            "target": {"count": 2, "ces": g_exact["ces"]},
            "groups": [g_exact, g_half],
            "full_groups": 1, "half_groups": 1, "half_total": 4,
        }],
        "full_groups": 1, "half_groups": 1, "half_total": 4, "jp_total": 0,
    }
    html = bond_rank_card.build_html(model)
    assert "{{" not in html
    assert 'class="qhead"' in html
    assert "测试从者 · 2 户口" in html
    assert "完全匹配 1 组 · 半匹配 1 组" in html
    assert "半匹配仅列前 1 / 共 4 组" in html
    assert '<span class="mt half">半匹配</span>' in html
    faces = bond_rank_card.face_map(model)
    assert "ce_c0.png" in faces and "face_0.png" in faces
