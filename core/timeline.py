# -*- coding: utf-8 -*-
"""抽卡时间轴：按月统计「抽数 / 五星 / 出货率」。

数据来源（按精度从高到低）：
  1. ``meta.sync.hist`` —— 每个卡池的逐抽记录（giftType/objectId/createdAt），
     只有新版同步的账号才有，能精确到天
  2. ``model.pools[].last_ts`` + ``draws`` —— 老账号只有「卡池最后抽取时间 + 抽数」，
     按最后抽取时间归月（近似，误差集中在跨月卡池）
  3. ``model.grid[].ts`` —— 五星获得时间，精确

游戏端 ``userGachaDrawLog`` 只保留约 60 天，所以更早的数据只能靠卡池汇总。
"""
from __future__ import annotations

import time

from . import game_year, player_identity, year_rebuild
from .gacha_types import classify_pool, source_for

# 展示最近 12 个月（含当月）
MONTHS = 12
NON_GACHA_FIVE = 4   # 非抽卡获得的五星（自选/赠送/兑换），和抽卡记录同口径
SOURCE_KEYS = ("up", "off", "bag", "normal", "unknown")


def _empty_sources() -> dict[str, int]:
    return {key: 0 for key in SOURCE_KEYS}


def _unlocated_bag_by_month(model: dict, prev_model: dict | None,
                            axis: list[str]) -> dict[str, int]:
    """福袋池的「未定位」五星（只知道中了一个五星，星名没匹配到）。

    这些是实际抽到的福袋五星，来源明确是 bag，不能因为星级身份未知就从时间轴消失；
    从年度模型的 year_pools 取出，按卡片时间戳归月。只统计窗口内、无 svt_id 的
    福袋卡，不增加「近一年图鉴」的不重复从者数。
    """
    wanted = set(axis)
    out: dict[str, int] = {}
    for mm in (prev_model or {}, model or {}):
        for entry in (mm or {}).get("year_pools") or []:
            if entry.get("kind") != "福袋":
                continue
            for card in entry.get("cards") or []:
                if str(card.get("src") or "") != "bag":
                    continue
                if int(card.get("svt_id") or 0):
                    continue
                ts = int(card.get("ts") or 0)
                if not ts:
                    continue
                mo = _month_of(ts)
                if mo in wanted:
                    out[mo] = out.get(mo, 0) + int(card.get("count") or 1)
    return out




def _month_of(ts: int, starts: dict[int, int] | None = None) -> str:
    """归属统计月份；按月归到游戏年度（新年池开池后归次年的 01 月）。"""
    return game_year.month_key(ts, starts)


def _recent_months(n: int = MONTHS) -> list[str]:
    now_key = game_year.month_key(int(time.time()))
    if not now_key:
        now = time.localtime()
        now_key = f"{now.tm_year:04d}-{now.tm_mon:02d}"
    y, m = int(now_key[:4]), int(now_key[5:7])
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))


# 时段划分：凌晨 / 上午 / 下午 / 晚上
SLOTS = ((0, 6, "凌晨"), (6, 12, "上午"), (12, 18, "下午"), (18, 24, "晚上"))


def _pool_window(meta: dict | None) -> tuple[dict[str, int], dict[str, int]] | None:
    """用 userGacha 原始行 + 卡池表重算窗口抽数/福袋次数。

    旧版 ``model.monthly_draws`` 可能把友情点池算进抽数（早期同步建的模型），
    时间轴展示时必须再按 ``gacha_type`` 过滤一次；拿不到原始行/卡池表就返回 None，
    由调用方退回 model 里的月度数据。
    """
    raw = ((meta or {}).get("sync") or {}).get("gacha_raw") or []
    if not raw:
        return None
    try:
        from .db import _conn

        con = _conn()
        try:
            rows = con.execute(
                "SELECT id, gacha_type, started_at FROM gacha_names "
                "WHERE COALESCE(region, 'CN') = 'CN'").fetchall()
        finally:
            con.close()
        gtype = {int(r[0]): (str(r[1] or ""), int(r[2] or 0)) for r in rows}
    except Exception:
        return None
    draws: dict[str, int] = {}
    bags: dict[str, int] = {}
    for row in raw:
        try:
            gid = int(row.get("gachaId") or 0)
            n = int(row.get("num") or 0)
        except (TypeError, ValueError, AttributeError):
            continue
        if gid <= 0 or n <= 0:
            continue
        typ, started = gtype.get(gid, ("", 0))
        if not typ:
            typ = str(row.get("gachaType") or row.get("type") or "")
        if typ == "friendPoint":
            continue
        if not started:
            try:
                started = int(row.get("openedAt") or row.get("startedAt") or 0)
            except (TypeError, ValueError):
                started = 0
        mo = _month_of(started)
        if not mo:
            continue
        draws[mo] = draws.get(mo, 0) + n
        if typ == "chargeStone":
            bags[mo] = bags.get(mo, 0) + 1
    return draws, bags


def _pure_rate(five_total: int, draws_total: int, bag_times: int) -> float:
    """近一年出货率：福袋统一按「次数」从分子和分母各扣一份。

    出货率 = (五星总数 - 福袋次数) / (总抽数 - 福袋次数×11) × 100。
    福袋只保证至少 1 个五星，不能逐袋核实实际出了几个；双黄多出来的
    五星留在分子里，作为玩家的运气加成。福袋抽数按国服 2020-08 后
    的 11 连计。
    """
    gacha_five = max(int(five_total) - int(bag_times), 0)
    bag_draws = max(int(bag_times), 0) * 11
    stone = max(int(draws_total) - bag_draws, 1)
    return gacha_five / stone * 100


def _hour_pref(meta: dict | None) -> tuple[str, int]:
    """从逐抽记录的时间戳统计最爱抽卡的时段（占比最高的一段）。"""
    buckets = {name: 0 for _lo, _hi, name in SLOTS}
    total = 0
    for rows in ((meta or {}).get("sync") or {}).get("hist", {}).values():
        for r in rows or []:
            try:
                ts = int(r[2]) if not isinstance(r, dict) else int(r.get("createdAt") or 0)
            except (IndexError, TypeError, ValueError):
                continue
            if not ts:
                continue
            hour = time.localtime(ts).tm_hour
            for lo, hi, name in SLOTS:
                if lo <= hour < hi:
                    buckets[name] += 1
                    total += 1
                    break
    if not total:
        return "", 0
    name = max(buckets, key=lambda k: buckets[k])
    return name, round(buckets[name] / total * 100)


def _rate(model: dict) -> float:
    """累计出货率：和「抽卡记录」卡完全同口径。

    = (五星总数 - 福袋五星 - 非抽卡五星) / 石抽数
    直接用 model["rate"]（那边算好的），拿不到才自己按同公式算。
    """
    r = model.get("rate")
    if isinstance(r, (int, float)) and r:
        return float(r)
    coll = int(model.get("coll_five") or 0)
    bag = int(model.get("bag_five") or 0)
    stone = int(model.get("stone_draws") or 0)
    pure = max(coll - bag - NON_GACHA_FIVE, 1)
    return (pure / stone * 100) if stone else 0.0


def build(model: dict, meta: dict | None = None, months: int = MONTHS) -> dict:
    """最近一年的抽卡汇总：五星出货 / 新增图鉴 / 抽数 / 出货率 / 福袋。

    口径：
      * 五星出货 = 窗口内实际抽到的五星（UP/歪/福袋），按 totalGetNum 累加（含重复）
      * 近一年新增图鉴 = 首次获得时间落在窗口内的五星从者，按 svt_id 全局去重；
        自选/赠送等首次获得也算（图鉴新增），旧模型缺 from 字段时退回旧按月去重
      * 抽数 / 福袋 = 卡池开卡时间落在窗口内的卡池汇总（卡池级，跨月略有偏差）
    """
    model = model or {}
    axis = _recent_months(months)

    # 近 12 个月经常跨游戏年度：当前 model 只保存本年度 grid_year，
    # 上一游戏年度（尤其 1 月）的五星在 meta.prev_model.grid_year 里。
    # 不把两者合并，跨年后窗口前半段会全部显示 0。
    prev_model = None
    if isinstance(meta, dict) and str(model.get("mode") or "") != "all":
        candidate = meta.get("prev_model")
        if isinstance(candidate, dict):
            model_year = int(model.get("year") or 0)
            prev_year = int(candidate.get("year") or 0)
            if prev_year and (not model_year or prev_year == model_year - 1):
                prev_model = candidate

    # 抽数/福袋模型里通常已是全部年份的按月汇总；旧档只用本年度时用上一年补缺。
    md = dict((prev_model or {}).get("monthly_draws") or {})
    md.update(model.get("monthly_draws") or {})
    mb = dict((prev_model or {}).get("monthly_bag") or {})
    mb.update(model.get("monthly_bag") or {})
    # 展示时重算一次：排除旧模型里可能混进来的友情点池
    pools = _pool_window(meta)
    if pools is not None:
        md, mb = pools

    mf = dict((prev_model or {}).get("monthly_five") or {})
    mf.update(model.get("monthly_five") or {})

    # 五星按 grid_year 逐只统计（和「抽卡记录」同口径：含今年重复获得的），
    # 没有 grid_year 的老档案才退回 monthly_five；跨年时合并上一游戏年度。
    gy = list(model.get("grid_year") or [])
    if prev_model:
        gy = list(prev_model.get("grid_year") or []) + gy
    # 近一年新增图鉴：grid_year 里 from=coll 是当年首次获得（①）；from=svt/hist/usv
    # 是往年已持有、后来再抽到。跨游戏年度合并后按 svt_id 全局去重，避免同一从者
    # 在两个年度各算一次；自选/赠送首次获得也属于图鉴新增。
    has_from = any("from" in g for g in gy)
    new_by_month: dict[str, int] = {}
    if has_from:
        wanted = set(axis)
        new_seen: set[int] = set()
        for g in gy:
            if str(g.get("from") or "") != "coll":
                continue
            try:
                sid = int(g.get("svt_id") or 0)
                ts = int(g.get("ts") or 0)
            except (TypeError, ValueError):
                continue
            if not sid or not ts:
                continue
            mo = _month_of(ts)
            # 按 svt_id 全局去重：同一从者跨年度/重复出现也只算一次。
            if mo not in wanted or sid in new_seen:
                continue
            new_seen.add(sid)
            new_by_month[mo] = new_by_month.get(mo, 0) + 1
    gy_months: dict[str, list[int]] = {}
    gy_sources: dict[str, dict[str, int]] = {}
    if gy:
        has_src = any("src" in g for g in gy)
        for g in gy:
            # 只统计实际抽到的五星：卡池 UP/歪、福袋；自选/赠送/未定不进入时间轴
            src = str(g.get("src") or "")
            if has_src and src not in ("up", "off", "bag"):
                continue
            ts = int(g.get("ts") or 0)
            if not ts:
                continue
            mo = _month_of(ts)
            n = int(g.get("count") or 1)
            slot = gy_months.setdefault(mo, [0, 0, 0])
            slot[1] += n                                 # 总数（含重复）
            slot[0] += 1                                  # 不重复角色数
            if src == "bag":
                slot[2] += n
            bucket = src if src in ("up", "off", "bag") else "unknown"
            gy_sources.setdefault(mo, _empty_sources())[bucket] += n
    unlocated_bag = _unlocated_bag_by_month(model, prev_model, axis)
    rows, five_total, five_unique = [], 0, 0
    for mo in axis:
        v = gy_months.get(mo)
        if v is None:
            v = mf.get(mo)
        if isinstance(v, list) and len(v) >= 2:
            uniq, tot = int(v[0] or 0), int(v[1] or 0)
        elif isinstance(v, list):
            uniq, tot = int(v[0] or 0), int(v[0] or 0)
        elif isinstance(v, int):         # 老档案只有个数
            uniq, tot = v, v
        else:
            uniq = tot = 0
        if has_from:
            uniq = int(new_by_month.get(mo, 0))
        draws = int(md.get(mo) or 0)
        v3 = gy_months.get(mo, [0, 0, 0]) if gy_months else None
        bag = int(v3[2] or 0) if v3 else int(mb.get(mo) or 0)
        sources = dict(gy_sources.get(mo) or {})
        if not sources:
            sources = _empty_sources()
            sources["unknown"] = tot
        # 老档案 / 月度回退没有来源字段：已知的福袋次数单列，其余记未定，
        # 保证各来源之和等于本月总数；不把未知来源猜成 UP/歪。
        if bag and not any(sources.get(k) for k in ("up", "off", "bag")):
            b = min(int(bag), int(tot))
            sources = _empty_sources()
            sources["bag"] = b
            sources["unknown"] = max(0, int(tot) - b)
        extra_bag = int(unlocated_bag.get(mo) or 0)
        if extra_bag:
            tot += extra_bag
            bag += extra_bag
            sources["bag"] = int(sources.get("bag") or 0) + extra_bag
        rows.append({"month": mo, "five": tot, "unique": uniq,
                     "draws": draws, "bag": bag, "sources": sources,
                     "rate": (tot / draws * 100) if draws else None})
        five_total += tot
        five_unique += uniq

    # 有逐抽记录的月份，以逐抽明细为准（能正确统计「重复抽到已持有」的五星）；
    # 图鉴 grid_year 只能给出首次/旧副本时间，不能反映本月又抽到的重复。
    hist = ((meta or {}).get("sync") or {}).get("hist") or {}
    if hist:
        try:
            from .recent_record import _card_tables, _cards, _resolve, gacha_table_for

            svt, ce = _card_tables()
            try:
                gacha = gacha_table_for(meta)
            except Exception:
                gacha = {}
            hist_months: dict[str, dict] = {}

            def _known(sources: dict[str, int]) -> int:
                return sum(int(v or 0) for k, v in sources.items() if k != "unknown")

            for pid, hrows in hist.items():
                try:
                    gid = int(pid)
                except (TypeError, ValueError):
                    gid = 0
                ginfo = gacha.get(gid) if gid else None
                if ginfo:
                    kind = classify_pool(
                        str(ginfo.get("gtype") or ""),
                        str(ginfo.get("name") or ""),
                        ginfo.get("featured") or (),
                        ginfo.get("available") or ())
                    feats = ginfo.get("featured") or ()
                    avail = ginfo.get("available") or ()
                else:
                    kind, feats, avail = "", (), ()
                for c in _cards(hrows):
                    mo = _month_of(int(c.get("ts") or 0))
                    if not mo:
                        continue
                    slot = hist_months.setdefault(
                        mo, {"five": 0, "ids": set(), "sources": _empty_sources()})
                    info = _resolve(c, svt, ce)
                    if (info and info.get("kind") == "servant"
                            and int(info.get("rarity") or 0) == 5):
                        sid = int(info.get("id") or 0)
                        slot["five"] += 1
                        slot["ids"].add(sid)
                        src = source_for(kind, feats, avail, sid)
                        bucket = src if src in SOURCE_KEYS else "unknown"
                        slot["sources"][bucket] += 1
            if hist_months:
                for r in rows:
                    slot = hist_months.get(r["month"])
                    if slot is not None:
                        # 逐抽记录可能只覆盖这个月的一部分（约 60 天窗口），
                        # 不能把整月 grid 数直接替换成部分 hist 数，否则会少算。
                        old_five = int(r["five"])
                        hist_five = int(slot["five"])
                        r["five"] = max(old_five, hist_five)
                        if not has_from:
                            r["unique"] = max(int(r["unique"]), len(slot["ids"]))
                        # 逐抽比图鉴多出五星（常见于重复获得）时，用逐抽的来源分类；
                        # 旧图鉴完全没有来源字段时也优先用逐抽分类。
                        if (hist_five > old_five
                                or (hist_five == old_five
                                    and not _known(r["sources"])
                                    and _known(slot["sources"]))):
                            r["sources"] = dict(slot["sources"])
                five_total = sum(r["five"] for r in rows)
                five_unique = sum(r["unique"] for r in rows)
        except Exception:
            pass

    # 来源计数必须能和每月总数对账；任何未覆盖的差额记未定，不猜来源。
    for r in rows:
        diff = int(r["five"]) - sum(int(v or 0) for v in r["sources"].values())
        if diff > 0:
            r["sources"]["unknown"] = int(r["sources"].get("unknown") or 0) + diff
        elif diff < 0:
            take = -diff
            for key in ("unknown", "normal", "off", "up", "bag"):
                have = int(r["sources"].get(key) or 0)
                use = min(have, take)
                if use:
                    r["sources"][key] = have - use
                    take -= use
                if not take:
                    break

    if not five_total and not any(r["draws"] for r in rows):
        return {}

    window_sources = _empty_sources()
    for r in rows:
        for key in SOURCE_KEYS:
            window_sources[key] += int((r.get("sources") or {}).get(key) or 0)
    source_known = any(window_sources[k]
                       for k in ("up", "off", "bag", "normal"))

    push = model.get("push") or {}
    master_face, master_face_url = player_identity.push_face(model)
    master = {
        "name": str(model.get("name") or "未知御主"),
        "lv": int(model.get("lv") or 0),
        "uid": str(model.get("friend_code") or ""),
        "push_name": str(push.get("name") or ""),
        "face": master_face,
        "face_url": master_face_url,
        "start": str(model.get("start") or "未知"),
        "login_days": int(model.get("login_days") or 0),
        "seq_days": int(model.get("seq_days") or 0),
    }

    draws_total = sum(r["draws"] for r in rows)
    # ── 数据分析：最活跃月份 / 月均 / 五星最多月份 / 抽卡时段偏好 ──
    draw_rows = [r for r in rows if r["draws"]]
    best_draw = max(draw_rows, key=lambda r: r["draws"]) if draw_rows else {"month": "", "draws": 0}
    five_month = max(rows, key=lambda r: r["five"]) if rows else {"month": "", "five": 0}
    hour_pref, hour_pct = _hour_pref(meta)
    from .rating import rating as _rating_of, style as _rating_style

    # 窗口内的福袋：五星数取 grid_year 的 bag 五星；次数取 monthly_bag 的卡池次数。
    # 老档案没有 gy 时 monthly_bag 只有次数，按「一袋一五星」处理。
    gy_bag_win = sum(int((gy_months.get(mo) or [0, 0, 0])[2] or 0)
                     for mo in axis) if gy else 0
    bag_times_win = sum(int(mb.get(mo) or 0) for mo in axis)
    if gy:
        bag_five_win = gy_bag_win
        if not bag_times_win:
            bag_times_win = bag_five_win
    else:
        bag_five_win = bag_times_win
    if source_known:
        # 来源拆分能对上每月总数时，福袋五数以同一套来源为准，公式与图例一致。
        bag_five_win = int(window_sources["bag"])
    # 只在窗口完全落在当前自然年（12 月）时，才用 year_stat 的全年福袋数兜底，
    # 避免 1 月/年中把上一年/下一年算进来；有来源拆分后不再覆盖来源数。
    ys = model.get("year_stat") or {}
    cur_year = game_year.current_year()
    if (not source_known and ys and int(model.get("year") or 0) == cur_year
            and axis and axis[0].startswith(f"{cur_year}-")):
        bag_five_win = max(bag_five_win, int(ys.get("bag") or 0))
        bag_times_win = max(bag_times_win, int(ys.get("bag_times") or 0))
    bag_draws_win = bag_times_win * 11
    pure_five_win = max(five_total - bag_times_win, 0)
    pure_draws_win = max(draws_total - bag_draws_win, 1)
    win_rate = _pure_rate(five_total, draws_total, bag_times_win)
    tier, tier_desc, tier_color = _rating_of(win_rate)
    tier_style = _rating_style(win_rate)
    # 年度历史重建（独立侧车）：只做展示摘要，不混入上方逐抽/月度统计与命中率。
    rebuild = model.get("_year_rebuild")
    if not rebuild and isinstance(meta, dict) and meta.get("account"):
        try:
            rebuild = year_rebuild.load(meta["account"])
        except Exception:
            rebuild = None
    rebuild_view = year_rebuild.display_summary(rebuild) if rebuild else {}
    if rebuild_view:
        rebuild_view["years"] = []
        for yy in sorted({int(r["month"][:4]) for r in rows
                          if str(r.get("month") or "")[:4].isdigit()}):
            yv = year_rebuild.display_summary(rebuild, yy).get("year")
            if yv:
                rebuild_view["years"].append(yv)

    # 福袋按「开池时间」归年：有些福袋是跟着主线进度慢慢放出来的，
    # ended_at 是 2038 这种占位值，不能用；按官方开池日期算，
    # 等价于按「已经打完主线的玩家」的进度。
    top = max(rows, key=lambda r: r["five"]) if rows else {"month": "", "five": 0}
    return {
        "rows": rows,
        "master": master,
        "span": f"{axis[0]} ~ {axis[-1]}",
        "rebuild": rebuild_view,
        "window": {
            "five": five_total,
            "unique": five_unique,
            "draws": draws_total,
            "bag": bag_five_win,
            "bag_times": bag_times_win,
            "rate": win_rate,
            "sources": window_sources,
        },
        "max_five": max([r["five"] for r in rows] + [1]),
        "best_draw_month": best_draw["month"],
        "best_draws": best_draw["draws"],
        "draw_months": len(draw_rows),
        "avg_monthly": round(draws_total / len(draw_rows)) if draw_rows else 0,
        "five_month": five_month["month"],
        "five_month_n": five_month["five"],
        "tier": tier,
        "tier_desc": tier_desc,
        "tier_color": tier_color,
        "tier_style": tier_style,
        "hour_pref": hour_pref,
        "hour_pct": hour_pct,
        "avg_per_five": round(pure_draws_win / pure_five_win, 1) if pure_five_win else 0.0,
        "best_month": top["month"],
        "best_five": top["five"],
        "active_months": len([r for r in rows if r["five"]]),
        "cumulative": {
            "five": int(model.get("coll_five") or model.get("five") or 0),
            "draws": int(model.get("draws") or 0),
            "rate": _rate(model),
        },
    }
