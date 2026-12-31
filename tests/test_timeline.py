# -*- coding: utf-8 -*-
"""抽卡时间轴：近一年 五星出货 / 新增图鉴 / 抽数 / 出货率 / 福袋。"""
import time

from core import timeline, timeline_card


def test_window_is_twelve_months():
    mo = timeline._month_of(int(time.time()))
    m = timeline.build({"monthly_five": {mo: [1, 1]}})
    assert len(m["rows"]) == 12


def test_five_total_vs_unique():
    m = timeline.build({"monthly_five": {"2026-08": [3, 5]}})
    assert m["window"]["five"] == 5      # 含重复
    assert m["window"]["unique"] == 3    # 图鉴


def test_draws_and_bag_by_pool_month():
    m = timeline.build({"monthly_five": {"2026-08": [1, 1]},
                        "monthly_draws": {"2026-08": 300, "2026-09": 200},
                        "monthly_bag": {"2026-08": 1}})
    assert m["window"]["draws"] == 500
    assert m["window"]["bag"] == 1


def test_year_rate():
    m = timeline.build({"monthly_five": {"2026-08": [1, 5]},
                        "monthly_draws": {"2026-08": 500}})
    assert abs(m["window"]["rate"] - 1.0) < 1e-9


def test_old_int_format_still_works():
    m = timeline.build({"monthly_five": {"2026-08": 4}})
    assert m["window"]["five"] == 4 and m["window"]["unique"] == 4


def test_outside_window_ignored():
    m = timeline.build({"monthly_five": {"2020-01": [5, 9], "2026-08": [1, 1]}})
    assert m["window"]["five"] == 1


def test_empty_returns_nothing():
    assert timeline.build({"monthly_five": {}}) == {}


def test_html_renders_without_missing_keys():
    from core import timeline, timeline_card

    m = timeline.build({"monthly_five": {"2026-08": [3, 5]},
                        "monthly_draws": {"2026-08": 495},
                        "monthly_bag": {"2026-08": 1},
                        "coll_five": 480, "draws": 39275, "rate": 1.1563})
    html = timeline_card.timeline_html(m)
    for label in ("五 星 出 货", "近一年新增图鉴", "总 抽 数", "福 袋"):
        assert label in html
    assert "首次获得" in html and "不重复五星" not in html
    assert "{{" not in html
    assert 'class="nf">0</div>' in html   # 没五星显示 0，不是破折号
    assert f'<div class="v" style="color:{m["tier_color"]}">{m["window"]["rate"]:.2f}<s>%</s></div>' in html


def test_december_end_rolls_into_january():
    """12-30 及之后（福袋/新年池）算下一年 1 月；12-25 圣诞池仍算 12 月。"""
    from core.timeline import _month_of

    dec31 = time.mktime((2025, 12, 31, 15, 5, 0, 0, 0, -1))
    dec25 = time.mktime((2025, 12, 25, 20, 0, 0, 0, 0, -1))
    dec29 = time.mktime((2025, 12, 29, 20, 0, 0, 0, 0, -1))
    assert _month_of(dec31) == "2026-01"
    assert _month_of(dec25) == "2025-12"
    assert _month_of(dec29) == "2025-12"


def test_only_drawn_five_stars_counted():
    """自选/赠送/未定不进时间轴，只统计卡池 UP/歪 与福袋。"""
    now = int(time.time())
    month = timeline._month_of(now)
    gy = [
        {"ts": now, "count": 1, "src": "up", "svt_id": 1},
        {"ts": now, "count": 1, "src": "bag", "svt_id": 2},
        {"ts": now, "count": 3, "src": "self", "svt_id": 3},
        {"ts": now, "count": 1, "src": "gift", "svt_id": 4},
        {"ts": now, "count": 1, "src": "pick", "svt_id": 5},
        {"ts": now, "count": 1, "src": "unknown", "svt_id": 6},
    ]
    m = timeline.build({"grid_year": gy,
                        "monthly_draws": {month: 110}})
    assert m["window"]["five"] == 2
    assert m["window"]["unique"] == 2
    assert m["window"]["bag"] == 1
    assert abs(m["window"]["rate"] - 1.0) < 0.2


def test_timeline_has_master_identity():
    m = timeline.build({"monthly_five": {"2026-08": [1, 1]},
                        "name": "测试御主", "lv": 150, "friend_code": "100100000001",
                        "start": "2020-01-01", "login_days": 100,
                        "push": {"name": "斯卡哈"}})
    assert m["master"]["name"] == "测试御主"
    assert m["master"]["uid"] == "100100000001"
    assert m["master"]["push_name"] == "斯卡哈"
    html = timeline_card.timeline_html(m)
    assert "测试御主" in html and "100100000001" in html
    assert html.index("测试御主") < html.index("五 星 出 货")


def test_hist_counts_recent_months_including_duplicates():
    """有逐抽记录的月份以明细为准：重复抽到已持有的五星也要计入。"""
    now = int(time.time())
    mo = timeline._month_of(now)
    meta = {"sync": {"hist": {"p": [[1, 705100, now - 10],
                                    [1, 705100, now - 9]]}}}
    m = timeline.build({"monthly_draws": {mo: 2}}, meta)
    row = [r for r in m["rows"] if r["month"] == mo][0]
    assert row["five"] == 2 and row["unique"] == 1


def test_window_rate_uses_window_five_and_bag_times():
    """回归：不能拿 year_stat 的 up/off（可能少算）除窗口抽数；福袋分母按次数×11。"""
    now = time.localtime()
    mo = f"{now.tm_year}-{now.tm_mon:02d}"
    ts = int(time.time())
    gy = ([{"ts": ts, "count": 1, "src": "up", "svt_id": i}
           for i in range(14)]
          + [{"ts": ts, "count": 1, "src": "bag", "svt_id": 100 + i}
             for i in range(6)])
    model = {
        "year": now.tm_year,
        "grid_year": gy,
        "monthly_draws": {mo: 1347},
        "monthly_bag": {mo: 7},
        # 故意给一个偏小的 up/off：旧实现会得到 11/(1347-66)=0.859
        "year_stat": {"total": 24, "up": 11, "off": 0, "bag": 6, "bag_times": 7},
    }
    m = timeline.build(model)
    assert m["window"]["five"] == 20
    assert m["window"]["bag"] == 6
    assert m["window"]["bag_times"] == 7
    assert m["window"]["sources"]["bag"] == 6
    assert m["window"]["sources"]["up"] == 14
    # 统一口径：分子扣福袋次数 7，不扣实际定位到的 6 个福袋五星。
    assert abs(m["window"]["rate"] - 13 / (1347 - 77) * 100) < 1e-9


def test_pool_window_excludes_friend_point(monkeypatch):
    """展示时重算窗口抽数：友情点池不能进时间轴分母。"""
    from core import db

    now = time.localtime()
    ts = int(time.time())

    class _Cur:
        def fetchall(self):
            return [(1, "stone", ts), (2, "friendPoint", ts),
                    (3, "chargeStone", ts)]

    class _Con:
        def execute(self, _sql):
            return _Cur()

        def close(self):
            pass

    monkeypatch.setattr(db, "_conn", lambda: _Con())
    meta = {"sync": {"gacha_raw": [
        {"gachaId": 1, "num": 100},
        {"gachaId": 2, "num": 5000},
        {"gachaId": 3, "num": 11},
    ]}}
    draws, bags = timeline._pool_window(meta)
    mo = timeline._month_of(ts)
    assert draws == {mo: 111}
    assert bags == {mo: 1}


def test_timeline_shows_rebuild_labels_without_mixing_totals():
    rb = {
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "years": {
            "2026": {"confirmed": 38, "inferred": 3, "total": 41, "partial": False},
            "2027": {"confirmed": 9, "inferred": 0, "total": 9, "partial": True},
        },
        "totals": {"confirmed": 47, "inferred": 3, "unlocated": 1},
    }
    now = time.time()
    mo = time.strftime("%Y-%m", time.localtime(now))
    m = timeline.build({
        "monthly_five": {mo: [1, 1]},
        "_year_rebuild": rb,
    })
    assert m["window"]["five"] == 1
    assert m["rebuild"]["confirmed"] == 47
    assert m["rebuild"]["inferred"] == 3
    assert m["rebuild"]["unlocated"] == 1
    html = timeline_card.timeline_html(m)
    assert "年度重建" in html and "确认" in html and "推定" in html and "未定位" in html
    assert "2020-2027 全期" in html
    assert "全来源口径" in html
    # 候选只在重建区块展示，不改变时间轴窗口统计。
    rb["servants"] = {"100100": {
        "name": "阿尔托莉雅·潘德拉贡", "unlocated": 1,
        "unlocated_reason": "self_select_candidate",
        "unlocated_candidates": [{"year": 2024, "campaign": "FSN"}],
    }}
    rb["detail_available"] = False
    m2 = timeline.build({"monthly_five": {mo: [1, 1]}, "_year_rebuild": rb})
    html2 = timeline_card.timeline_html(m2)
    assert "未定位候选" in html2 and "不参与时间轴统计" in html2
    assert "2024 FSN" in html2 and "无逐抽明细" in html2
    assert m2["window"]["five"] == m["window"]["five"]


def test_timeline_loads_rebuild_from_meta_account(monkeypatch):
    rb = {
        "period": {"start": 2020, "end": 2027, "partial_end": True},
        "years": {}, "totals": {"confirmed": 2, "inferred": 3, "unlocated": 4},
    }
    monkeypatch.setattr(timeline.year_rebuild, "load", lambda _acct: rb)
    now = time.time()
    mo = time.strftime("%Y-%m", time.localtime(now))
    m = timeline.build({"monthly_five": {mo: [1, 1]}},
                       {"account": "android:1"})
    assert m["rebuild"]["unlocated"] == 4


def test_timeline_merges_previous_year_grid(monkeypatch):
    """跨年后近 12 个月窗口前半段从 meta.prev_model.grid_year 补五星。"""
    now_ts = time.mktime((2027, 1, 15, 12, 0, 0, 0, 0, -1))
    monkeypatch.setattr(timeline.time, "time", lambda: now_ts)
    monkeypatch.setattr(
        timeline.game_year, "month_key",
        lambda ts, starts=None: time.strftime("%Y-%m", time.localtime(int(ts))))
    prev = {
        "year": 2026,
        "grid_year": [
            {"ts": time.mktime((2026, 11, 10, 12, 0, 0, 0, 0, -1)),
             "count": 2, "src": "up", "svt_id": 1},
            {"ts": time.mktime((2026, 12, 20, 12, 0, 0, 0, 0, -1)),
             "count": 1, "src": "gift", "svt_id": 2},
        ],
    }
    model = {
        "year": 2027,
        "grid_year": [
            {"ts": time.mktime((2027, 1, 10, 12, 0, 0, 0, 0, -1)),
             "count": 1, "src": "up", "svt_id": 3},
        ],
        "monthly_draws": {"2026-11": 10, "2027-01": 20},
    }
    m = timeline.build(model, {"prev_model": prev})
    rows = {r["month"]: r for r in m["rows"]}
    assert m["rows"][0]["month"] == "2026-02"
    assert rows["2026-11"]["five"] == 2
    assert rows["2026-12"]["five"] == 0          # 上一年的赠送不计入
    assert rows["2027-01"]["five"] == 1
    assert m["window"]["five"] == 3


def test_timeline_merges_previous_year_monthly_five_fallback(monkeypatch):
    """没有 grid_year 的老模型也按月份从上一游戏年度补 monthly_five。"""
    now_ts = time.mktime((2027, 1, 15, 12, 0, 0, 0, 0, -1))
    monkeypatch.setattr(timeline.time, "time", lambda: now_ts)
    monkeypatch.setattr(
        timeline.game_year, "month_key",
        lambda ts, starts=None: time.strftime("%Y-%m", time.localtime(int(ts))))
    model = {"year": 2027, "monthly_five": {"2027-01": [1, 1]},
             "monthly_draws": {"2027-01": 20}}
    meta = {"prev_model": {"year": 2026,
                           "monthly_five": {"2026-11": [2, 3]}}}
    m = timeline.build(model, meta)
    rows = {r["month"]: r for r in m["rows"]}
    assert rows["2026-11"]["five"] == 3
    assert rows["2026-11"]["unique"] == 2
    assert rows["2027-01"]["five"] == 1


def test_source_breakdown_from_grid_and_total():
    """每月/窗口的五星星来源必须与总数对账；自选/赠送/未定不进时间轴。"""
    now = int(time.time())
    month = timeline._month_of(now)
    gy = [
        {"ts": now, "count": 1, "src": "up", "svt_id": 1},
        {"ts": now, "count": 2, "src": "up", "svt_id": 2},
        {"ts": now, "count": 1, "src": "off", "svt_id": 3},
        {"ts": now, "count": 1, "src": "bag", "svt_id": 4},
        {"ts": now, "count": 9, "src": "self", "svt_id": 5},
    ]
    m = timeline.build({"grid_year": gy, "monthly_draws": {month: 300}})
    row = next(r for r in m["rows"] if r["month"] == month)
    assert row["five"] == 5
    assert row["sources"] == {"up": 3, "off": 1, "bag": 1, "normal": 0, "unknown": 0}
    assert sum(row["sources"].values()) == row["five"]
    assert m["window"]["sources"] == row["sources"]


def test_hist_source_breakdown_uses_pool_featured(monkeypatch):
    """近 60 天逐抽比图鉴多算时，按卡池 UP 名单给出来源，不只写未定。"""
    from core import recent_record

    monkeypatch.setattr(
        recent_record, "gacha_table_for",
        lambda meta: {1: {"gtype": "stone", "name": "测试限定池",
                          "featured": {705100}, "available": set()}})
    now = int(time.time())
    mo = timeline._month_of(now)
    meta = {"sync": {"hist": {"1": [[1, 705100, now - 10],
                                    [1, 705100, now - 9]]}}}
    m = timeline.build({"monthly_draws": {mo: 2}}, meta)
    row = next(r for r in m["rows"] if r["month"] == mo)
    assert row["five"] == 2
    assert row["sources"] == {"up": 2, "off": 0, "bag": 0, "normal": 0, "unknown": 0}
    assert row["unique"] == 1


def test_timeline_card_shows_sources_and_rate_formula():
    """示例：3000 抽、7 个福袋、30 个五星 → 展示带具体数量的算式与来源。"""
    now = int(time.time())
    month = timeline._month_of(now)
    gy = ([{"ts": now, "count": 1, "src": "up", "svt_id": i}
           for i in range(23)]
          + [{"ts": now, "count": 1, "src": "bag", "svt_id": 100 + i}
             for i in range(7)])
    m = timeline.build({
        "grid_year": gy,
        "monthly_draws": {month: 3000},
        "monthly_bag": {month: 7},
        "year": time.localtime().tm_year,
    })
    assert m["window"]["five"] == 30
    assert m["window"]["bag"] == 7
    assert m["window"]["bag_times"] == 7
    assert m["window"]["sources"]["up"] == 23
    assert m["window"]["sources"]["bag"] == 7
    html = timeline_card.timeline_html(m)
    assert "（五星总数 30 − 福袋次数 7）" in html
    assert "（总抽数 3,000 − 福袋次数 7×11）" in html
    assert "= 23 ÷ 2,923 = 0.79%" in html
    # KPI 来源（五星出货右侧）与柱状图每月来源都要出现
    assert '<span class="srcitem s-up">UP 23</span>' in html
    assert '<span class="srcitem s-bag">福袋 7</span>' in html
    assert '<div class="ns s-up">UP 23</div>' in html
    assert '<div class="ns s-bag">福袋 7</div>' in html
    # 两行三列对齐的 KPI 网格与横跨整行的出货率评价卡
    assert '<div class="kpi-panel">' in html
    assert '<div class="an wide">' in html
    # 三张公式卡说明与去掉右上角图例、柱形标题配色
    assert "（非福袋抽数 2,923 + 福袋次数 7×11）" in html
    assert "（每袋 11 抽，共 77 抽）" in html
    assert "金＝五星（柱上标来源" not in html
    assert "每月五星" in html and "u-draw" in html


def test_unlocated_bag_five_is_counted_without_stealing_up():
    """福袋池的未定位五星计入 bag/总数，不能把已定位的 UP 五星挪去补福袋次数。"""
    now = int(time.time())
    mo = timeline._month_of(now)
    gy = ([{"ts": now, "count": 1, "src": "up", "svt_id": i}
           for i in range(5)]
          + [{"ts": now, "count": 1, "src": "bag", "svt_id": 100 + i}
             for i in range(2)])
    m = timeline.build({
        "grid_year": gy,
        "monthly_draws": {mo: 3000},
        "monthly_bag": {mo: 3},
        "year_pools": [{
            "kind": "福袋",
            "cards": [{"src": "bag", "svt_id": 0, "count": 1, "ts": now}],
        }],
    })
    assert m["window"]["five"] == 8
    assert m["window"]["unique"] == 7       # 未定位只计数量，不当成新从者
    assert m["window"]["bag_times"] == 3
    assert m["window"]["bag"] == 3
    assert m["window"]["sources"]["up"] == 5
    assert m["window"]["sources"]["bag"] == 3
    assert abs(m["window"]["rate"] - 5 / (3000 - 33) * 100) < 1e-9
    row = next(r for r in m["rows"] if r["month"] == mo)
    assert row["five"] == 8 and row["sources"]["up"] == 5 and row["sources"]["bag"] == 3


def test_rate_subtracts_bag_times_and_keeps_double_bag_lucky():
    """福袋双黄多出的五星留在分子里：7 次福袋出 8 个五星，按 7 扣。"""
    now = int(time.time())
    mo = timeline._month_of(now)
    gy = [{"ts": now, "count": 1, "src": "bag", "svt_id": 100 + i}
          for i in range(8)]
    m = timeline.build({
        "grid_year": gy,
        "monthly_draws": {mo: 1000},
        "monthly_bag": {mo: 7},
    })
    assert m["window"]["five"] == 8
    assert m["window"]["bag"] == 8
    assert m["window"]["bag_times"] == 7
    # 分子 8-7=1，分母 1000-77=923；双黄那 1 个算玩家欧。
    assert abs(m["window"]["rate"] - 1 / 923 * 100) < 1e-9
    assert m["avg_per_five"] == 923.0
    html = timeline_card.timeline_html(m)
    assert "（五星总数 8 − 福袋次数 7）" in html
    assert "= 1 ÷ 923 = 0.11%" in html


def test_analysis_wide_last_card_only_for_odd_item_count():
    """有逐抽明细时会多出「最常抽卡的时段」，共 6 项应两两成行、不出现半行空缺。"""
    base = {
        "best_draw_month": "2026-08", "best_draws": 1127,
        "avg_monthly": 318, "draw_months": 12,
        "five_month": "2026-07", "five_month_n": 8,
        "hour_pref": "晚上", "hour_pct": 43,
        "avg_per_five": 124.7,
        "tier": "迦勒底非酋", "tier_desc": "每次出金都要先打一场圣杯战争。",
        "tier_style": "color:#F08080",
    }
    six = timeline_card._analysis(base)
    assert six.count('<div class="an') == 6
    assert '<div class="an wide">' not in six
    assert '<div class="k">最常抽卡的时段</div>' in six
    assert '<div class="k">出货率评价</div>' in six

    five = dict(base)
    five.pop("hour_pref"); five.pop("hour_pct")
    html = timeline_card._analysis(five)
    assert html.count('<div class="an') == 5
    assert html.count('<div class="an wide">') == 1
    assert '<div class="an wide"><div class="k">出货率评价</div>' in html


def test_new_collection_first_ever_only_and_global_dedup():
    """近一年新增图鉴 = 首次获得在窗口内的五星（含赠送/自选），按全窗口去重。

    from=svt 是往年已持有、今年又抽到的老从者，不能算新增图鉴；
    自选/赠送等首次获得算图鉴新增，但不进五星出货与来源。
    """
    now = int(time.time())
    mo = timeline._month_of(now)
    gy = [
        {"ts": now, "count": 1, "src": "up", "svt_id": 1, "from": "coll"},
        {"ts": now, "count": 1, "src": "up", "svt_id": 1, "from": "coll"},   # 重复条目只算一次
        {"ts": now, "count": 1, "src": "up", "svt_id": 2, "from": "svt"},    # 往年已有、复抽
        {"ts": now, "count": 3, "src": "up", "svt_id": 4, "from": "coll"},   # 多宝只算一个图鉴
        {"ts": now, "count": 1, "src": "gift", "svt_id": 5, "from": "coll"}, # 赠送首次获得
        {"ts": now, "count": 1, "src": "self", "svt_id": 6, "from": "coll"}, # 自选首次获得
        {"ts": now, "count": 1, "src": "off", "svt_id": 7, "from": "coll"},  # 歪出的新从者
    ]
    m = timeline.build({"grid_year": gy, "monthly_draws": {mo: 300}})
    assert m["window"]["five"] == 7        # 抽到的 up 6 + off 1；送礼/自选不入出货
    assert m["window"]["unique"] == 5      # new ids: 1,4,5,6,7（id2 是旧从者复抽）
    assert m["window"]["sources"] == {
        "up": 6, "off": 1, "bag": 0, "normal": 0, "unknown": 0}
