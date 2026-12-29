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


def test_ledger_default_limit_is_thirty(monkeypatch):
    """抽卡明细默认只展示最近 30 个池，不分页；这是现行展示规则。"""
    now = int(time.time())
    gacha = {i: {"name": f"池{i}", "gtype": "stone",
                 "started_at": now - 1000 - i, "ended_at": now} for i in range(1, 36)}
    hist = {str(i): [[1, 100, now - i * 10]] for i in range(1, 36)}
    _patch(monkeypatch, gacha)
    data = dl.build(_meta(hist, {str(i): 1 for i in range(1, 36)}), uid="u1")
    assert data["limit"] == 30 and data["total"] == 35 and data["shown"] == 30
    assert [p["gid"] for p in data["pools"]] == [str(i) for i in range(1, 31)]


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


def test_imported_ledger_falls_back_to_model_pool_draws(monkeypatch):
    """fgo导入旧档无 sync：用 model.year_pool_draws 显示全部池，核实/已统计=0，原因走旧规则。"""
    now = int(time.time())
    _patch(monkeypatch, {})
    model = {
        "name": "导入御主", "lv": 150, "friend_code": "123456",
        "start": "2020-01-01", "login_days": 10, "seq_days": 2,
        "year_pool_draws": [
            {"gid": 11, "name": "导入限定池", "kind": "限定", "draws": 33, "ts": now - 100},
            {"gid": 12, "name": "导入常驻池", "kind": "常驻", "draws": 5, "ts": now - 50},
            {"gid": 13, "name": "没抽的池", "kind": "限定", "draws": 0, "ts": now - 20},
        ],
    }
    data = dl.build({"source": "import"}, 50, "android:123456", model)
    assert data["total"] == 2 and data["shown"] == 2
    assert data["counted"] == 0 and data["uncounted"] == 2
    assert data["verified_draws"] == 0
    by_gid = {p["gid"]: p for p in data["pools"]}
    assert by_gid["11"]["draws"] == 33 and by_gid["11"]["recorded"] == 0
    assert by_gid["11"]["counted"] is False and by_gid["11"]["reason"] == "无逐抽记录"
    assert by_gid["12"]["draws"] == 5 and by_gid["12"]["reason"] == "无逐抽记录"
    assert "13" not in by_gid
    text = dl.text(data)
    assert "共 2 个有明细的卡池" in text and "未统计·无逐抽记录" in text


def test_imported_sync_nums_without_hist_is_unverified(monkeypatch):
    """新导入有 meta.sync.nums 但无 hist：显示池行，核实抽数/已统计仍为 0。"""
    _patch(monkeypatch, {})
    meta = {"source": "import", "sync": {"hist": {}, "nums": {"21": 12}}}
    data = dl.build(meta, 50, "android:123456", {})
    assert data["total"] == 1 and data["pools"][0]["draws"] == 12
    assert data["counted"] == 0 and data["verified_draws"] == 0
    assert data["pools"][0]["counted"] is False
    assert data["pools"][0]["reason"] == "无逐抽记录"


def test_ledger_cap_reason_and_cap_note(monkeypatch):
    """官方单池上限：明细不标普通「记录有缺口」，而标官方删除原因并带提醒。"""
    now = int(time.time())
    gacha = {1: {"name": "官方上限池", "gtype": "stone",
                 "started_at": now - 500, "ended_at": now + 500}}
    hist = {"1": [[1, 100, now - 400 + i] for i in range(506)]}
    _patch(monkeypatch, gacha)
    meta = _meta(hist, {"1": 606})
    meta["sync"]["hist_base"] = {"1": {"num": 606, "cards": 506,
                                       "partial": True}}
    meta["sync"]["gacha_raw"] = [{"gachaId": "1",
                                  "createdAt": str(now - 500)}]
    data = dl.build(meta, 50, "u1")
    p = data["pools"][0]
    assert p["counted"] is False and p["cap_hit"] is True
    assert p["reason"].startswith("官方单池履历约500条")
    assert "官方已删除最早 100 抽" in data["cap_note"]
    text = dl.text(data)
    assert "官方单池履历约500条" in text
