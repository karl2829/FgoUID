

def test_parse_span_handles_year_only():
    """「2027年」这种只有年份的写法不能抛 int() 异常。"""
    from core import news

    assert news.parse_span("活动时间：2027年1月1日 至 2027年1月15日", "2026-12-03") == (
        "2027-01-01", "2027-01-15")
    news.parse_span("预定于2027年开幕", "2026-12-03")      # 不抛异常即可


def test_classify_maint_notice_not_pv_preview():
    from core import news

    assert news.classify("活动维护公告（2026年12月10日 14时）") == "维护"
    assert news.classify("停机维护公告") == "维护"
    assert news.classify("【公告PV公开中！】「第2部 终章」12月20日（周日）维护后开幕！") == "公告"


def test_news_card_uses_dark_common_skeleton_and_readable_layout():
    """维护公告推送卡走公共暗金骨架，正文可换行、HTML 实体正确还原。"""
    from core import news_card

    item = {
        "id": "test", "title": "活动维护公告（2026年12月29日 14时）",
        "kind": "维护", "ctime": "2026-12-28 11:01:09",
        "summary": "我们将于以下时间，对游戏服务器实施临时维护。",
        "maint_start": "2026-12-29 14:00", "maint_end": "2026-12-29 19:00",
        "maint_est": "1",
        "contents": '["开启「2027年新年福袋召唤（男女区别&times;职阶区别）」卡池", '
                    '"修正，优化多处游戏内文本"]',
        "comp": "圣晶石 5个", "comp_time": "2026年12月29日 22:00",
        "comp_to": "2026年12月29日 22:00之前已在游戏中创建角色的所有御主",
        "intro": "我们将于以下时间，对游戏服务器实施临时维护。",
    }
    html = news_card.news_html(item)
    assert "{{" not in html
    for token in ('class="top-gloss"', 'class="corner tl"', 'class="corner tr"',
                  'class="corner bl"', 'class="corner br"', 'class="sheen"',
                  'class="rule"', '<div class="orn"><i></i><b></b><i></i></div>',
                  '<footer class="foot"><div class="l1">', "justify-content:center"):
        assert token in html, token
    assert "white-space:nowrap" not in html
    assert "text-overflow:ellipsis" not in html
    assert "&times;" not in html and "男女区别×职阶区别" in html
    assert "维护时间" in html and "14:00~19:00（预计）" in html
    assert "维护内容" in html and "2 项" in html
    assert "维护补偿" in html and "圣晶石 5个" in html
    assert "数据来源　游戏官网　｜　版权所有　TYPE-MOON / FGO PROJECT" in html
