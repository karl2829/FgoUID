

def test_parse_span_handles_year_only():
    """「2027年」这种只有年份的写法不能抛 int() 异常。"""
    from core import news

    assert news.parse_span("活动时间：2027年1月1日 至 2027年1月15日", "2026-12-03") == (
        "2027-01-01", "2027-01-15")
    news.parse_span("预定于2027年开幕", "2026-12-03")      # 不抛异常即可
