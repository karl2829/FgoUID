# -*- coding: utf-8 -*-
"""详细抽卡记录的累积/断档/整理规则。"""
from __future__ import annotations

import time

from core.hist_store import GAP_DAYS, describe, merge_hist, tidy


def _rows(*ts):
    return [[1, 100, t] for t in ts]


def test_merge_keeps_history_when_continuous():
    now = int(time.time())
    old = {"1": _rows(now - 30 * 86400), "2": _rows(now - 20 * 86400)}
    fresh = {"2": _rows(now - 20 * 86400, now - 86400)}
    merged, info = merge_hist(old, fresh)
    assert info["action"] == "append"
    assert set(merged) == {"1", "2"}
    assert len(merged["2"]) == 2
    assert info["start"] == now - 30 * 86400


def test_merge_resets_when_gap_too_large():
    now = int(time.time())
    old = {"1": _rows(now - 200 * 86400)}
    fresh = {"2": _rows(now - 86400)}
    merged, info = merge_hist(old, fresh)
    assert info["action"] == "reset"
    assert set(merged) == {"2"}
    assert info["gap_days"] >= GAP_DAYS


def test_merge_keeps_old_when_nothing_fetched():
    now = int(time.time())
    old = {"1": _rows(now - 86400)}
    merged, info = merge_hist(old, {})
    assert info["action"] == "keep"
    assert merged == old


def test_tidy_drops_expired_rows():
    now = int(time.time())
    hist = {"1": _rows(now - 900 * 86400, now - 86400)}
    out, info = tidy(hist, keep_days=730)
    assert len(out["1"]) == 1
    assert info["rows"] == 1


def test_tidy_caps_row_count():
    now = int(time.time())
    hist = {"1": _rows(*[now - i * 3600 for i in range(10)])}
    out, info = tidy(hist, keep_days=730, max_rows=4)
    assert info["rows"] <= 4


def test_describe_reads_like_a_range():
    now = int(time.time())
    _, info = merge_hist({}, {"1": _rows(now - 86400, now)})
    text = describe(info)
    assert "~" in text and "1 个卡池" in text


def test_tidy_returns_range_metadata():
    now = int(time.time())
    out, info = tidy({"7": _rows(now - 3 * 86400, now - 86400)}, keep_days=730)
    assert info["pools"] == 1 and info["rows"] == 2
    assert info["start"] < info["end"] <= now


def test_merge_accepts_raw_dict_rows():
    """同步时传入的是接口原始字典，落盘是压缩列表，两种都要能算时间。"""
    now = int(time.time())
    fresh = {"9": [{"giftType": 1, "objectId": 100, "createdAt": now - 3600}]}
    merged, info = merge_hist({}, fresh)
    assert info["rows"] == 1
    assert info["start"] == now - 3600


def test_merge_never_shrinks_on_keep():
    """keep 分支（本次没拉到新记录）必须原样保留，不能变少。"""
    from core.hist_store import merge_hist

    old = {"1": [[1, 100, 1700000000]], "2": [[1, 200, 1700000100]]}
    merged, info = merge_hist(old, {})
    assert info["action"] == "keep"
    assert len(merged) == 2
