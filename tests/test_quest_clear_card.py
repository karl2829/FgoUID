# -*- coding: utf-8 -*-
"""我的通关卡：排行/类型/章节/次数、排名徽章、身份条、旧档与页脚。"""
from __future__ import annotations

from core import quest_clear_card

OWNER = {"name": "测试御主", "name_html": "测试御主", "uid": "100000000001",
         "region_cn": "安卓", "face": "", "face_url": "", "push_name": ""}


def _model():
    return {
        "missing": False,
        "total": 30,
        "shown": 4,
        "max_n": 1234,
        "saved_at": 1797969600,
        "owner": OWNER,
        "rows": [
            {"rank": 1, "quest_id": 1, "n": 1234, "name": "冬木大桥",
             "type": "free", "type_label": "自由本",
             "war": "特异点F · 燃烧污染都市 冬木"},
            {"rank": 2, "quest_id": 2, "n": 88, "name": "主线推进",
             "type": "main", "type_label": "主线", "war": "第一特异点"},
            {"rank": 3, "quest_id": 3, "n": 12, "name": "活动周回",
             "type": "event", "type_label": "活动", "war": "某活动"},
            {"rank": 4, "quest_id": 4, "n": 1, "name": "未知副本 #4",
             "type": "", "type_label": "副本", "war": ""},
        ],
    }


def test_card_html_has_identity_rows_rank_badges_and_footer():
    html = quest_clear_card.card_html(_model())
    assert "我 的 通 关" in html and "我的通关" in html
    assert "测试御主" in html and "UID 100000000001" in html
    assert "通关副本 <b>30</b> 个" in html
    assert "本次展示 <b>4</b> 个" in html
    assert "最高 <b>1,234</b> 次" in html
    assert "按通关次数从高到低 · 最多展示前 20 个通关副本" in html
    assert 'src="../assets/rank_1.png"' in html
    assert 'src="../assets/rank_2.png"' in html
    assert 'src="../assets/rank_3.png"' in html
    assert 'src="../assets/rank_4.png"' not in html
    assert '<div class="rk">4</div>' in html
    assert "自由本" in html and "主线" in html and "活动" in html
    assert "冬木大桥" in html and "1,234" in html and "1,234<s> 次</s>" in html
    assert "数据截至" in html
    assert "游戏登录快照・fgo-wiki" in html
    assert "TYPE-MOON / FGO PROJECT" in html
    assert "{{" not in html
    assert 'src=""' not in html


def test_card_html_missing_and_empty_states():
    missing = quest_clear_card.card_html({
        "missing": True, "saved_at": 0, "owner": OWNER, "rows": []})
    assert "通关数据还没同步" in missing
    assert "通关副本 <b>" not in missing
    empty = quest_clear_card.card_html({
        "missing": False, "saved_at": 0, "owner": OWNER, "rows": [],
        "total": 0, "shown": 0, "max_n": 0})
    assert "还没有通关记录" in empty
    assert "{{" not in missing and "{{" not in empty


def test_card_stale_time_mark():
    m = _model()
    m["saved_at"] = 0
    html = quest_clear_card.card_html(m)
    assert 'class="at warn"' in html
    assert "上次同步" in html


def test_card_renders_special_rows_like_other_types():
    m = _model()
    m["rows"] = [
        {"rank": 1, "quest_id": 0, "n": 20, "name": "冠位戴冠战",
         "type": "crown", "type_label": "戴冠战", "war": "",
         "detail": "剑 10 · 术 0", "special": True},
        {"rank": 2, "quest_id": 0, "n": 5, "name": "终章团体战",
         "type": "raid", "type_label": "团体战", "war": "",
         "detail": "弓 5", "special": True},
    ]
    html = quest_clear_card.card_html(m)
    assert '<span class="ty">戴冠战</span>' in html
    assert '<span class="ty">团体战</span>' in html
    assert "冠位戴冠战" in html and "终章团体战" in html
    assert "剑 10 · 术 0" in html and "弓 5" in html
    assert 'class="events"' not in html
    assert "{{" not in html
