# -*- coding: utf-8 -*-
"""素材掉落卡：HTML 投影、类别/敌人/其他掉落/消耗、降级文字与来源页脚。"""
from __future__ import annotations

from core import material_drop_card as card


def _model(**kw):
    m = {
        "item": {"id": 6512, "name": "龙之牙", "name_jp": "竜の牙",
                 "name_region": "CN", "type": "skillLvUp",
                 "icon": "https://static.atlasacademy.io/CN/Items/6512.png",
                 "farmable": True},
        "rows": [{
            "quest_id": 93040101, "phase": 1, "category": "white_paper",
            "name": "蛇龙的恶作剧", "war": "Ordeal Call",
            "spot_cn": "大洋洲南部区域", "spot": "大洋洲南部区域",
            "recommend_lv": "90++",
            "consume": 40, "consume_type": "apAndItem",
            "cost_items": [{"id": 49, "name": "风暴罐", "amount": 1}],
            "runs": 7564, "num": 1,
            "drop_expected": 0.6014, "expected_per_run": 0.6014,
            "ap_per_item": 66.5,
            "enemies": [
                [{"name": "ラズルシャーチ", "hp": 108774},
                 {"name": "ラズルシャーチ", "hp": 108774},
                 {"name": "クリチャーチ", "hp": 127143}],
                [{"name": "殺戮猟兵", "hp": 146573}],
            ],
            "other_drops": [
                {"id": 6001, "name": "剑之辉石", "type": "skillLvUp",
                 "icon": "https://x/6001.png"},
                {"id": 6516, "name": "祸骨", "type": "skillLvUp",
                 "icon": "https://x/6516.png"}],
        }],
        "total_rows": 1, "qualified_rows": 1, "low_sample": False,
        "min_runs": 100, "top_n": 5, "drop_region": "JP",
    }
    m.update(kw)
    return m


def test_html_contains_cn_name_rows_and_footer():
    html = card.build_html(_model(icon_asset="matitem_6512_test.png"))
    assert "{{" not in html
    assert "龙之牙" in html and "蛇龙的恶作剧" in html
    assert "Ordeal Call" in html and "大洋洲南部区域" in html
    assert "章节 / 地点：" in html
    assert "白纸化" in html and "AP 40 + 风暴罐×1" in html
    assert "共 2 面" not in html and "3体" not in html and "1体" not in html
    assert "第1面" in html and "第2面" in html
    # 不合并 ×N：同名敌人逐个展示
    assert html.count("<b>ラズルシャーチ</b>") == 2
    assert "×2" not in html
    assert "HP 108,774" in html and "<b>クリチャーチ</b>" in html and "HP 127,143" in html
    assert "推荐等级" in html and "90++" in html
    assert 'class="oicon"' in html and "剑之辉石" in html and "祸骨" in html
    assert "AP / 个" in html and "66.5" in html
    assert "样本 <b>7,564</b> 次" in html
    assert "AP/个仅按 AP 计" in html and "白纸化/戴冠战另耗风暴罐" in html
    assert "数据来源　fgo-wiki・Atlas Academy API　｜　版权所有　TYPE-MOON / FGO PROJECT" in html


def test_category_badges():
    m = _model(category="crown")
    m["rows"][0]["category"] = "crown"
    m["rows"][0]["name"] = "冠位钻研战〔剑士〕 Ⅰ"
    html = card.build_html(m)
    assert "常驻戴冠战" in html
    text = card.format_text(m)
    assert "[常驻戴冠战]" in text


def test_jp_only_item_badge():
    m = _model()
    m["item"]["name_region"] = "JP"
    m["item"]["name"] = "未来素材"
    html = card.build_html(m)
    assert "日服素材" in html and "国服名称待实装" in html


def test_empty_and_low_sample_states():
    html = card.build_html(_model(rows=[], low_sample=False))
    assert "当前没有可用的常驻副本掉落样本" in html
    html = card.build_html(_model(low_sample=True))
    assert "样本不足 100 次" in html
    text = card.format_text(_model(low_sample=True))
    assert "龙之牙" in text and "样本不足 100 次" in text and "非官方概率" in text
    empty = card.format_text(_model(rows=[]))
    assert "当前没有可用的常驻副本掉落样本" in empty


def test_text_fallback_keeps_cn_name_and_details():
    text = card.format_text(_model())
    assert "龙之牙" in text
    assert "[白纸化]" in text
    assert "蛇龙的恶作剧" in text
    assert "章节 / 地点：Ordeal Call ｜ 大洋洲南部区域" in text
    assert "AP 40 + 风暴罐×1" in text and "66.5 AP/个" in text
    assert "推荐等级：90++" in text
    assert "敌人配置：" in text and "共 2 面" not in text and "3体" not in text
    assert "第1面：ラズルシャーチ HP 108,774 / ラズルシャーチ HP 108,774 / クリチャーチ HP 127,143" in text
    assert "第2面：殺戮猟兵 HP 146,573" in text
    assert "其他掉落：剑之辉石、祸骨" in text


def test_other_drops_capped_at_six_names():
    m = _model()
    m["rows"][0]["other_drops"] = [
        {"id": i, "name": f"素材{i}", "type": "skillLvUp"} for i in range(1, 9)
    ]
    html = card.build_html(m)
    assert "素材6" in html and "素材7" not in html
    assert "等 8 种" in html
    text = card.format_text(m)
    assert "其他掉落：素材1、素材2、素材3、素材4、素材5、素材6 等 8 种" in text


def test_scope_event_and_all_titles_notes_empty():
    m = _model(scope="event")
    m["rows"][0]["category"] = "event"
    m["rows"][0]["cost_items"] = []
    html = card.build_html(m)
    m["rows"][0]["event_name_jp"] = "夏予習版:雀のお宿の活動日誌～閻魔亭繁盛記～"
    m["rows"][0]["event_start_at"] = 1781226000
    m["rows"][0]["event_end_at"] = 1782446399
    html = card.build_html(m)
    assert "活动副本 TOP 5" in html
    assert "日服近一年活动参考" in html
    assert "国服未来一年参考" in html
    assert "非国服当前活动" in html
    assert "活动" in html
    assert "夏予習版:雀のお宿の活動日誌～閻魔亭繁盛記～" in html
    assert "2026-06-12 ~ 2026-06-26" in html
    text = card.format_text(m)
    assert "日服活动副本 TOP 5" in text and "非国服当前活动" in text
    assert "活动：夏予習版:雀のお宿の活動日誌～閻魔亭繁盛記～（2026-06-12 ~ 2026-06-26）" in text
    empty = card.format_text(_model(scope="event", rows=[]))
    assert "日服近一年活动本暂无该素材掉落样本" in empty
    allm = _model(scope="all")
    html2 = card.build_html(allm)
    assert "常驻 + 活动副本 TOP 5" in html2
    assert "日服常驻+近一年活动参考" in html2
    assert "日服常驻副本与近一年活动本" in html2


def test_top_three_rows_use_rank_badge_assets():
    m = _model()
    m["rows"] = [dict(m["rows"][0], name=f"副本{i}") for i in range(1, 5)]
    html = card.build_html(m)
    for i in (1, 2, 3):
        assert f'src="../assets/rank_{i}.png"' in html
    assert 'src="../assets/rank_4.png"' not in html
    assert '<span class="rn">4</span>' in html
