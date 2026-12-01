# -*- coding: utf-8 -*-
"""自检：各段都能出数，缺数据不抛异常。"""
from core import diag


def test_db_stats_reads_all_tables():
    rows = diag.db_stats()
    assert len(rows) == len(diag.TABLES)
    assert all(n >= 0 for _k, n in rows), rows


def test_db_mtime_is_date_string():
    v = diag.db_mtime()
    assert v == "—" or len(v) == 10


def test_asset_stats_shape(tmp_data):
    a = diag.asset_stats()
    for key in ("art", "face", "cards", "size_mb"):
        assert key in a


def test_report_without_profile():
    text = diag.report()
    assert "FGOUID 自检" in text and "还没有" in text


def test_report_with_profile_and_session():
    text = diag.report("100100", 600)
    assert "还剩 10 分钟" in text
    assert "已失效" not in text


def test_report_session_expired():
    assert "已失效" in diag.report("100100", 0)


def test_hist_line_without_data():
    from core.diag import hist_line

    text = hist_line("__nonexistent__")
    assert "抽卡记录" in text
