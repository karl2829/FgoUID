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
    g["svts"][0]["form_label"] = "战斗形象「第1阶段」、战斗形象「第2阶段」、战斗形象「简易灵衣：地球总统」"
    g["svts"][1]["form_label"] = "战斗形象「穿刺兔女郎」"
    html, _ = bond_rank_card._group_html(g, 0)
    # 第1/2阶段固定 ①②，灵衣从 ④ 起；头像只显示编号
    assert '<span class="fm">①②④</span>' in html
    assert '<span class="fm">⑤</span>' in html
    assert 'class="legend"' in html
    assert "④" in html and "战斗形象「简易灵衣：地球总统」" in html
    assert "⑤" in html and "战斗形象「穿刺兔女郎」" in html
    # 阶段标签进图例是冗余的；①/②/③ 本身已表示第1/2/3阶段
    assert "战斗形象「第1阶段」" not in html
    assert "战斗形象「第2阶段」" not in html
