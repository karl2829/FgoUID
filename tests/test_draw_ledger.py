# -*- coding: utf-8 -*-
"""抽卡明细：逐池状态与「是否计入统计」的原因。"""
import time

from core import draw_ledger as dl
from core import recent_record as rr
from core.draw_ledger_card import html as ledger_html

SVT = {100: {"name": "五星A", "rarity": 5}, 101: {"name": "五星B", "rarity": 5},
       200: {"name": "四星C", "rarity": 4}}
CE = {}


def _patch(monkeypatch, gacha):
    monkeypatch.setattr(rr, "_gacha_table", lambda: gacha)
    monkeypatch.setattr(dl, "_card_tables", lambda: (SVT, CE))


def _meta(hist, nums):
    return {"sync": {"hist": hist, "nums": nums, "hist_base": {}, "hist_gaps": []}}


def test_ledger_lists_all_drawn_pools_with_status(monkeypatch):
    now = int(time.time())
    gacha = {
        1: {"name": "已核实池", "gtype": "stone", "started_at": now - 500,
            "ended_at": now - 100},
        2: {"name": "起点前的池", "gtype": "stone", "started_at": now - 200000,
            "ended_at": now - 190000},
        3: {"name": "缺口池", "gtype": "stone", "started_at": now - 450,
            "ended_at": now - 100},
        4: {"name": "友情点召唤", "gtype": "friendPoint", "started_at": now - 400,
            "ended_at": now},
    }
    hist = {"1": [[1, 100, now - 400]], "2": [[1, 101, now - 300]],
            "3": [[1, 100, now - 350]], "4": [[1, 200, now - 250]],
            "5": [[1, 101, now - 200]]}          # 5 没有卡池信息
    nums = {"1": 1, "2": 1, "3": 5, "4": 20}
    _patch(monkeypatch, gacha)
    data = dl.build(_meta(hist, nums), 50, "u1")
    # 友情池整条不展示
    assert data["total"] == 4 and data["shown"] == 4
    by_gid = {p["gid"]: p for p in data["pools"]}
    assert "4" not in by_gid
    assert by_gid["1"]["counted"] is True
    assert "~" in by_gid["1"]["period"]
    assert by_gid["2"]["counted"] is False
    assert by_gid["2"]["reason"] == "早于有效统计起点"
    assert by_gid["3"]["reason"] == "记录有缺口"
    assert by_gid["5"]["reason"] == "开池时间未知"
    assert data["counted"] == 1 and data["uncounted"] == 3


def test_ledger_sorted_by_last_draw_and_limit(monkeypatch):
    now = int(time.time())
    gacha = {i: {"name": f"池{i}", "gtype": "stone",
                 "started_at": now - 1000 - i, "ended_at": now} for i in range(1, 8)}
    hist = {str(i): [[1, 100, now - i * 10]] for i in range(1, 8)}
    _patch(monkeypatch, gacha)
    data = dl.build(_meta(hist, {str(i): 1 for i in range(1, 8)}), 3, "u1")
    assert data["total"] == 7 and data["shown"] == 3
    assert [p["gid"] for p in data["pools"]] == ["1", "2", "3"]


def test_pool_with_draws_but_no_hist_is_listed(monkeypatch):
    """userGacha 有抽数、但没有逐抽记录：也要展示并标原因。"""
    now = int(time.time())
    gacha = {1: {"name": "有记录池", "gtype": "stone", "started_at": now - 500},
             9: {"name": "无明细池", "gtype": "stone", "started_at": now - 100}}
    _patch(monkeypatch, gacha)
    data = dl.build(_meta({"1": [[1, 100, now - 400]]}, {"1": 1, "9": 25}), 50, "u1")
    by_gid = {p["gid"]: p for p in data["pools"]}
    assert by_gid["9"]["draws"] == 25
    assert by_gid["9"]["has_hist"] is False
    assert by_gid["9"]["reason"] == "无逐抽记录"
    assert data["total"] == 2


def test_friend_pool_not_shown_at_all(monkeypatch):
    """友情池（含未收录 ID 的经验卡池）整条不展示。"""
    now = int(time.time())
    _patch(monkeypatch, {})
    rows = [[1, 100, now - 100], [1, 200, now - 90], [11, 8400010, now - 80]]
    data = dl.build(_meta({"18": rows}, {"18": 520}), 50, "u1")
    assert data["total"] == 0 and data["pools"] == []


def test_ledger_no_hist_text_and_html():
    data = dl.build(_meta({}, {}), 50)
    assert data["total"] == 0
    assert "暂无逐抽记录" in dl.text(data)
    data = {"total": 0, "shown": 0, "counted": 0, "uncounted": 0, "limit": 50,
            "pools": []}
    h = ledger_html(data, 0)
    assert "抽卡明细" in h and "暂无逐抽记录" in h
    assert "{{" not in h


def test_manual_gacha_name_override():
    """卡池表未收录的 gachaId 用 overrides/gacha_names_manual.json 补名。"""
    from core.recent_record import _gacha_overrides

    info = _gacha_overrides().get(5003762)
    assert info and "英灵极点" in info["name"]
    assert info["gtype"] == "stone"
