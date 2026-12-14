from datetime import datetime, timedelta

from core.card_time import labels


def test_data_time_always_has_full_date():
    now = datetime(2026, 12, 9, 18, 0)
    saved = datetime(2026, 12, 9, 16, 2).timestamp()
    today, data_at, stale = labels(saved, now)
    assert today.startswith("2026-12-09")
    assert data_at == "2026-12-09 16:02"      # 当天也不缩成 16:02
    assert stale is False


def test_stale_after_24_hours_only():
    now = datetime(2026, 12, 9, 18, 0)
    fresh = (now - timedelta(hours=24)).timestamp()
    old = (now - timedelta(hours=24, seconds=1)).timestamp()
    assert labels(fresh, now)[2] is False
    assert labels(old, now)[2] is True


def test_missing_saved_at_is_unknown_and_warn():
    today, data_at, stale = labels(0, datetime(2026, 12, 9, 18, 0))
    assert today.startswith("2026-12-09")
    assert data_at == "上次同步"
    assert stale is True


def test_journey_adds_warn_class_when_stale():
    import time

    from core.journey_card import journey_html

    html = journey_html({"_saved_at": int(time.time()) - 25 * 3600})
    assert 'class="t warn"' in html
    assert "数据截至 " in html
