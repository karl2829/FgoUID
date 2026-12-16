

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
