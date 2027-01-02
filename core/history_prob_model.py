"""用固定事实+概率分配构造与 ``history_model`` 兼容的输出。

这是新引擎的适配层：全局分配只调用一次，再把请求年份的分配组装成旧卡片
需要的结构。当前默认启用；设置 ``FGOUID_PROB_HISTORY=0`` 可回退旧实现做对照。
"""
from __future__ import annotations

import copy
import math
import time
from collections import defaultdict

from . import game_year
from .history_facts import build_fact_events, event_source, fixed_copies
from .history_probability import infer_allocations
from .gacha_types import KIND_BAG, KIND_NORMAL

PROB_MODEL_VERSION = "v2"


def _first_year(ts: int, starts: dict) -> int:
    if not ts:
        return 0
    try:
        return int(game_year.year_of(int(ts), starts) or 0)
    except Exception:
        try:
            return int(time.strftime("%Y", time.localtime(int(ts))))
        except Exception:
            return 0


# 国服 9 周年（2025-07-27 22:00）后追加技能/120 级使 NP6 有实际用途。
NP6_START_TS = 1753624800


def _extra_copy_weight(categories: dict[int, str], copies: dict[int, dict]):
    def _weight(event: dict, sid: int) -> float:
        row = copies.get(int(sid)) or {}
        first_ts = int(row.get("first_ts") or 0)
        if first_ts and first_ts >= NP6_START_TS:
            # 9 周年后才可获得的从者，NP6 是正常追求目标，不强行归因福袋。
            return 1.0
        cat = str(categories.get(int(sid), "") or "")
        limited = cat in ("期间限定", "圣晶石期间限定")
        name = str(event.get("name") or "")
        kind = str(event.get("kind") or "")
        is_bag = kind == KIND_BAG or "福袋" in name
        start = int(event.get("start") or 0)
        if is_bag:
            return 1000.0 if limited else 5.0
        if start >= NP6_START_TS:
            return 2.0
        # 9 周年前，满宝后继续在普通池追到 NP6 的玩家极少；没有福袋/9 周后
        # 普通池可用时仍保留基础权重，不人为制造空位。
        return 1.0
    return _weight


def build_history_output(base_model, data, want: int, meta: dict, *,
                         five_names: dict, all_pools: list[dict], starts: dict,
                         categories: dict[int, str], nums: dict[int, int],
                         copies: dict[int, dict], rb: dict | None = None) -> dict:
    """纯输出适配，便于不依赖 DB 的单测。"""
    gacha_cats = {"圣晶石常驻", "常驻", "期间限定", "剧情限定",
                  "圣晶石期间限定", "常驻（圣晶石）"}
    hard_rows: list[dict] = []
    hard_by_sid: dict[int, int] = defaultdict(int)
    gacha_copies: dict[int, dict] = {}
    # 非抽卡分类（例如通关报酬）全部是固定赠送；其余副本进入概率分配。
    for sid, row in (copies or {}).items():
        count = int((row or {}).get("count") or 0)
        if count <= 0:
            continue
        first_ts = int((row or {}).get("first_ts") or 0)
        if str(categories.get(int(sid), "") or "") not in gacha_cats:
            hard_rows.append({
                "sid": int(sid), "year": _first_year(first_ts, starts),
                "gid": 0, "name": "通关报酬" if str(
                    categories.get(int(sid), "")) == "通关报酬" else "赠送",
                "kind": "赠送", "source": "gift", "count": count,
                "conf": 1.0, "ts": first_ts,
            })
            hard_by_sid[int(sid)] += count
        else:
            gacha_copies[int(sid)] = dict(row)

    def _sub_hard(sid: int, count: int) -> None:
        row = gacha_copies.get(int(sid))
        if not row:
            return
        row["count"] = max(0, int(row.get("count") or 0) - int(count))
        if row["count"] <= 0:
            gacha_copies.pop(int(sid), None)

    info = rb if isinstance(rb, dict) else {}
    pick_used: dict[int, int] = defaultdict(int)
    picked_sids: set[int] = set()
    # 侧车已确认的赠送/自选/福袋双黄是硬事实。
    for item in info.get("supplement") or []:
        if not isinstance(item, dict):
            continue
        src = str(item.get("src") or "")
        if src not in ("gift", "pick", "self", "bag"):
            continue
        try:
            sid = int(item.get("svt_id") or 0)
            n = int(item.get("count") or 0)
            y = int(item.get("year") or 0)
        except (TypeError, ValueError):
            continue
        if not sid or n <= 0 or sid not in five_names:
            continue
        if sid not in gacha_copies:
            # 通关报酬等非抽卡分类已按全部副本记成硬事实，侧车 supplement
            # 不能再重复加一次。
            continue
        if src == "bag":
            name, kind = "福袋", "福袋"
        elif src == "gift":
            name, kind = "赠送", "赠送"
        else:
            name, kind = "自选", "自选"
        hard_rows.append({
            "sid": sid, "year": y, "gid": 0, "name": name,
            "kind": kind, "source": src,
            "count": n, "conf": 1.0, "ts": int(item.get("ts") or 0),
        })
        hard_by_sid[sid] += n
        if src in ("pick", "self"):
            pick_used[y] += n
            picked_sids.add(sid)
        _sub_hard(sid, n)
    try:
        from .history_year import _pick_windows
        pick_windows = _pick_windows()
    except Exception:
        pick_windows = {}
    # 固定赠送：侧车 supplement 通常只记 NP5 多出来的 4 份，基础 1 份只写在
    # year_pick.gift_servants。若剩余库存里还有这份，补成赠送硬事实，不能留成
    # 无来源的抽卡副本（所罗门 NP5 常见）。
    for y, cfg in (pick_windows or {}).items():
        try:
            yy = int(y)
        except (TypeError, ValueError):
            continue
        for sid in (cfg or {}).get("gift_servants") or set():
            sid = int(sid)
            row = gacha_copies.get(sid)
            if not row:
                continue
            first_ts = int((row or {}).get("first_ts") or 0)
            if _first_year(first_ts, starts) != yy:
                continue
            hard_rows.append({
                "sid": sid, "year": yy, "gid": 0, "name": "赠送",
                "kind": "赠送", "source": "gift", "count": 1,
                "conf": 0.80, "ts": first_ts,
            })
            hard_by_sid[sid] += 1
            _sub_hard(sid, 1)
    # 补齐副本数（极少数侧车重复计数时不把负库存写成缺失）
    for sid, n in hard_by_sid.items():
        total = sum(int(r["count"]) for r in hard_rows if int(r["sid"]) == sid)
        if total > int((copies.get(sid) or {}).get("count") or 0):
            # 回退：不重复记赠送/自选，保持总量
            hard_rows = [r for r in hard_rows if not (int(r["sid"]) == sid)]
            gacha_copies[sid] = dict(copies.get(sid) or {})
    built = build_fact_events(
        all_pools, nums, five_names, categories,
        copies=gacha_copies, allow_unobserved_up=True)
    events = built["events"]
    required = []
    for e in events:
        if not (e.get("kind") == KIND_BAG or "福袋" in str(e.get("name") or "")):
            continue
        elig = {int(x) for x in (e.get("featured") or ())}
        elig |= {int(x) for x in (e.get("available") or ())}
        elig |= set((e.get("rates") or {}).keys())
        if elig:
            required.append({
                "gid": int(e["gid"]), "eligible": elig,
                "count": max(1, int(e.get("draws") or 0) // 11),
            })
    try:
        from .pity_history import (load_phases, min_guaranteed_outputs,
                                   phase_for_pool)
        phases = load_phases()
    except Exception:
        phases = []
    if phases:
        for e in events:
            if e.get("kind") == KIND_BAG or "福袋" in str(e.get("name") or ""):
                continue
            gid = int(e.get("gid") or 0)
            draws = int(e.get("draws") or 0)
            start = int(e.get("start") or 0)
            try:
                need = int(min_guaranteed_outputs(
                    phase_for_pool(phases, gid, start), draws))
            except Exception:
                need = 0
            feats = {int(x) for x in (e.get("featured") or ())
                     if int(x) in (e.get("rates") or {})}
            if need > 0 and feats:
                required.append({"gid": gid, "eligible": feats, "count": need})
    result = infer_allocations(
        gacha_copies, events, required=required,
        extra_weight=_extra_copy_weight(categories, gacha_copies))
    # 自选按“开图鉴 / 首次拥有”推断：只看首次获得时间落在兑换期、且当时
    # 没有 UP/福袋来源的 5★；每个活动机会全局最多 1 次，每名从者最多 1 次。
    # 侧车标注的 unlocated self-select 不再是唯一入口：赛季首获通常已被预填
    # 为“今年获得 1 只”，旧逻辑会完全漏掉自选。
    if pick_windows:
        gift_sids: set[int] = set()
        for cfg in pick_windows.values():
            gift_sids.update(int(x) for x in (cfg.get("gift_servants") or set()))
        # 活动期间如果确实抽过该从者为 UP 的池，优先解释为抽卡，不抢自选。
        def _has_featured_source(sid: int, first_ts: int) -> bool:
            for e in events:
                if int(e.get("draws") or 0) <= 0 or sid not in (e.get("rates") or {}):
                    continue
                st, en = int(e.get("start") or 0), int(e.get("end") or 0)
                if st and first_ts < st:
                    continue
                if en and first_ts > en:
                    continue
                if event_source(e, sid, categories) in ("up", "bag"):
                    return True
            return False
        candidate_rows: list[tuple[bool, int, int, list[tuple[int, int]]]] = []
        for sid, row in gacha_copies.items():
            if sid in picked_sids or sid in gift_sids:
                continue
            first_ts = int((row or {}).get("first_ts") or 0)
            if not first_ts:
                continue
            matches: list[tuple[int, int]] = []
            for y, cfg in pick_windows.items():
                try:
                    yy = int(y)
                    cap = int((cfg or {}).get("count") or 0)
                    st, en = int((cfg or {}).get("start") or 0), int((cfg or {}).get("end") or 0)
                    eligible = (cfg or {}).get("eligible") or set()
                except (TypeError, ValueError):
                    continue
                if cap <= 0 or sid not in eligible or not st:
                    continue
                if first_ts < st or (en and first_ts > en):
                    continue
                matches.append((st, yy))
            if not matches:
                continue
            if _has_featured_source(sid, first_ts):
                continue
            # 未分配副本比“挤到歪/常驻池”的副本更像自选；其余按开池后越早越优先。
            unallocated = int((result.get("unallocated") or {}).get(sid) or 0) > 0
            candidate_rows.append((unallocated, first_ts, sid, sorted(matches, reverse=True)))
        inferred_picks = 0
        # 全局账本：每名从者取一个匹配机会；优先最近开放且还有额度的活动，
        # 最近活动已满则回退到更早但仍覆盖首次获得的永久/限时机会。
        for _unalloc, first_ts, sid, matches in sorted(
                candidate_rows, key=lambda x: (0 if x[0] else 1, x[1], x[2])):
            if sid not in gacha_copies:
                continue
            chosen_y = 0
            for _st, yy in matches:
                cap = int((pick_windows.get(yy) or {}).get("count") or 0)
                if cap > 0 and int(pick_used.get(yy, 0)) < cap:
                    chosen_y = yy
                    break
            if not chosen_y:
                continue
            hard_rows.append({
                "sid": sid, "year": chosen_y, "gid": 0, "name": "自选",
                "kind": "自选", "source": "pick", "count": 1,
                "conf": 0.85, "ts": first_ts,
            })
            hard_by_sid[sid] += 1
            pick_used[chosen_y] += 1
            picked_sids.add(sid)
            _sub_hard(sid, 1)
            inferred_picks += 1
        if inferred_picks:
            # 自选副本不再参与抽卡概率分配；重新求剩余副本的整数分配。
            result = infer_allocations(
                gacha_copies, events, required=required,
                extra_weight=_extra_copy_weight(categories, gacha_copies))
    by_gid = {int(e["gid"]): e for e in events}
    pool_year = {}
    for e in events:
        pool_year[int(e["gid"])] = _first_year(int(e.get("start") or 0), starts)
    expected_map = result.get("expected") or {}
    expected_total: dict[int, float] = defaultdict(float)
    for (_sid, _gid), _val in expected_map.items():
        try:
            expected_total[int(_sid)] += max(0.0, float(_val or 0.0))
        except (TypeError, ValueError):
            continue
    # 侧车 known 是已确认的年度数量（来自精确年模型/逐抽/首获），不能因为
    # 新概率引擎忘了它而把 2027 的副本挪回 2021 的小抽数池。先按 known
    # 年度下限补齐；当前年份没有可按卡池的事件时，落成该年度的“未定”行。
    known_moves = 0
    known_unmet = 0
    known_required: dict[tuple[int, int], int] = {}
    known_unknown: dict[tuple[int, int], int] = defaultdict(int)
    allocations = result.get("allocations") or {}
    hard_year: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    for r in hard_rows:
        try:
            hard_year[int(r["sid"])][int(r["year"])] += int(r["count"] or 0)
        except (TypeError, ValueError, KeyError):
            continue
    used_gid: dict[int, int] = defaultdict(int)
    for (_sid, _gid), _n in allocations.items():
        used_gid[int(_gid)] += max(0, int(_n or 0))
    required_gids = {int(r.get("gid") or 0) for r in (required or [])
                     if isinstance(r, dict) and int(r.get("gid") or 0)}

    def _pool_weight(e: dict, sid: int) -> float:
        try:
            return float((e.get("rates") or {}).get(sid) or 0.0) * int(e.get("draws") or 0)
        except (TypeError, ValueError):
            return 0.0

    known_sources = (info.get("servants") if isinstance(info, dict) else {}) or {}
    for sid_s, srv in known_sources.items():
        if not isinstance(srv, dict):
            continue
        try:
            sid = int(sid_s)
        except (TypeError, ValueError):
            continue
        if int((copies.get(sid) or {}).get("count") or 0) <= 0:
            continue
        known_years: dict[int, int] = {}
        for y_s, n_s in (srv.get("known") or {}).items():
            try:
                yy, nn = int(y_s), int(n_s or 0)
            except (TypeError, ValueError):
                continue
            if yy and nn > 0:
                known_years[yy] = nn
        if not known_years:
            continue
        required: dict[int, int] = {}
        for yy, nn in known_years.items():
            extra = max(0, nn - int(hard_year.get(sid, {}).get(yy, 0)))
            if extra:
                required[yy] = extra
        total_gacha = sum(max(0, int(n or 0)) for (s, _g), n in allocations.items()
                          if int(s) == sid)
        if not required or sum(required.values()) > total_gacha:
            if sum(required.values()) > total_gacha:
                known_unmet += sum(required.values()) - total_gacha
            continue
        for _yy, _nn in required.items():
            known_required[(sid, _yy)] = int(_nn)

        def _year_alloc(y: int) -> int:
            return sum(max(0, int(n or 0)) for (s, g), n in allocations.items()
                       if int(s) == sid and int(pool_year.get(int(g), 0)) == y)

        for yy in sorted(required):
            need = required[yy] - _year_alloc(yy)
            while need > 0:
                donors = []
                for (s, g), n in list(allocations.items()):
                    if int(s) != sid or int(n or 0) <= 0:
                        continue
                    gy = int(pool_year.get(int(g), 0))
                    if gy == yy or int(g) in required_gids:
                        continue
                    # 不拿走另一个 known 年度刚补足的最低份额。
                    if _year_alloc(gy) <= int(required.get(gy, 0)):
                        continue
                    donors.append((float(expected_map.get((sid, int(g)), 0.0)),
                                   int(n), int(g)))
                if not donors:
                    # 允许从任何非目标年度挪一张，保证已知年度优先。
                    donors = [(float(expected_map.get((sid, int(g)), 0.0)),
                               int(n), int(g))
                              for (s, g), n in allocations.items()
                              if int(s) == sid and int(n or 0) > 0
                              and int(pool_year.get(int(g), 0)) != yy
                              and int(g) not in required_gids]
                if not donors:
                    known_unmet += 1
                    break
                _, _, donor_gid = min(donors, key=lambda x: (x[0], x[1], x[2]))
                targets = []
                for e in events:
                    gid = int(e["gid"])
                    if int(pool_year.get(gid, 0)) != yy:
                        continue
                    w = _pool_weight(e, sid)
                    if w <= 0:
                        continue
                    cap = int(e.get("max_cards") or e.get("draws") or 0)
                    if used_gid.get(gid, 0) >= cap:
                        continue
                    targets.append((w, gid))
                allocations[(sid, donor_gid)] = int(allocations.get((sid, donor_gid), 0)) - 1
                used_gid[donor_gid] = max(0, used_gid.get(donor_gid, 0) - 1)
                known_moves += 1
                if not targets:
                    known_unknown[(sid, yy)] += 1
                    need -= 1
                    continue
                _w, target_gid = max(targets, key=lambda x: (x[0], -x[1]))
                allocations[(sid, target_gid)] = int(allocations.get((sid, target_gid), 0)) + 1
                used_gid[target_gid] = used_gid.get(target_gid, 0) + 1
                need -= 1
    # 低概率保护：对“未确认年度”的池归属，若按该池实际抽数和单抽概率，
    # 出现当前数量的概率低于 5%，不再把它硬塞在小抽数池里（17 抽双黄、1 抽
    # UP 这类“不像 1%”的推断会进入同年未定）。已知年度 confirmed 的份额优先
    # 保留，不被这条规则误删。
    plaus_filtered = 0
    plaus_threshold = 0.05
    protected: dict[tuple[int, int], int] = defaultdict(int)

    def _plausible_count(lam: float, cap: int) -> int:
        if lam <= 0 or cap <= 0:
            return 0
        # 最大 k <= cap 使 P(Poisson(lam) >= k) >= threshold。
        term = math.exp(-lam)
        cdf = term
        best = 0
        for k in range(1, cap + 1):
            if 1.0 - cdf >= plaus_threshold:
                best = k
            else:
                break
            term *= lam / k
            cdf += term
        return best

    by_sid_year: dict[tuple[int, int], list[tuple[int, int, int]]] = defaultdict(list)
    for (_sid, _gid), _n in allocations.items():
        if int(_n or 0) > 0:
            by_sid_year[(int(_sid), int(pool_year.get(int(_gid), 0)))].append(
                (int(_sid), int(_gid), int(_n)))
    for (_sid, _yy), _cells in by_sid_year.items():
        need = int(known_required.get((_sid, _yy), 0))
        if need <= 0:
            continue
        ordered = sorted(
            _cells,
            key=lambda c: (
                float((by_gid.get(c[1]) or {}).get("rates", {}).get(_sid) or 0.0)
                * int((by_gid.get(c[1]) or {}).get("draws") or 0),
                c[2], -c[1]),
            reverse=True)
        for _s, _g, _n in ordered:
            if need <= 0:
                break
            take = min(need, _n)
            protected[(_s, _g)] += take
            need -= take
    for (_sid, _gid), _n in list(allocations.items()):
        _n = int(_n or 0)
        if _n <= 0:
            continue
        _e = by_gid.get(int(_gid))
        if not _e:
            continue
        if (int(_gid) in required_gids or _e.get("kind") == KIND_BAG
                or "福袋" in str(_e.get("name") or "")):
            continue
        _p = 0.0
        try:
            _p = float((_e.get("rates") or {}).get(int(_sid)) or 0.0)
        except (TypeError, ValueError):
            _p = 0.0
        _draws = int(_e.get("draws") or 0)
        if _p <= 0 or _draws <= 0:
            continue
        _keep = min(_n, max(protected.get((int(_sid), int(_gid)), 0),
                            _plausible_count(_p * _draws, _n)))
        if _keep < _n:
            allocations[(int(_sid), int(_gid))] = _keep
            known_unknown[(int(_sid), int(pool_year.get(int(_gid), 0)))] += _n - _keep
            plaus_filtered += _n - _keep
    # 每个从者的概率分配置信度 = 该池的期望份额（不是统一的 0.72）。
    # 旧池/低抽数池分配到的“估算副本”会因此显示较低的置信度，避免把概率最优的
    # 整数分摊误读成确定来源；精确/侧车硬事实仍用各自固定置信度。
    rows = list(hard_rows)
    for (sid, gid), count in result["allocations"].items():
        if int(count or 0) <= 0:
            continue
        e = by_gid.get(int(gid))
        if not e:
            continue
        sid_int = int(sid)
        gid_int = int(gid)
        src = event_source(e, sid_int, categories)
        ts = int(e.get("start") or 0)
        total_exp = expected_total.get(sid_int, 0.0)
        share = 0.0
        if total_exp > 0:
            try:
                share = float(expected_map.get((sid_int, gid_int), 0.0) or 0.0) / total_exp
            except (TypeError, ValueError):
                share = 0.0
        if e.get("unobserved_up"):
            conf = min(0.35, max(0.05, share))
        else:
            conf = min(0.95, max(0.05, share))
        rows.append({
            "sid": sid_int, "year": pool_year.get(gid_int, 0),
            "gid": gid_int, "name": str(e.get("name") or ""),
            "kind": str(e.get("kind") or ""), "source": src,
            "count": int(count), "conf": conf, "est": True, "ts": ts,
        })
    for (sid, yy), n in sorted(known_unknown.items()):
        if n <= 0:
            continue
        rows.append({
            "sid": int(sid), "year": int(yy), "gid": 0, "name": "未定",
            "kind": "未定", "source": "unknown", "count": int(n),
            "conf": 0.2, "est": False,
            "ts": int((copies.get(int(sid)) or {}).get("first_ts") or 0),
        })
    total_snapshot = sum(int((v or {}).get("count") or 0)
                         for v in copies.values())
    allocated = sum(int(r["count"]) for r in rows)
    first_year = {sid: _first_year(int((row or {}).get("first_ts") or 0), starts)
                  for sid, row in copies.items()}
    year_rows = [r for r in rows if r["year"] == int(want)]

    groups: dict[object, dict] = {}
    for r in year_rows:
        gid = r["gid"]
        gkey = gid if gid else (0, r["source"])
        g = groups.get(gkey)
        if g is None:
            e = by_gid.get(gid) or {}
            g = groups[gkey] = {
                "gid": gid, "name": r["name"], "kind": r["kind"],
                "draws": int(e.get("draws") or 0), "cards": [],
                "ts": int(e.get("start") or r.get("ts") or 0),
            }
        sid = r["sid"]
        g["cards"].append({
            "svt_id": sid, "name": five_names.get(sid, ""),
            "count": r["count"], "src": r["source"], "ts": r["ts"],
            "pool_id": gid, "from": "coll",
            "conf": float(r.get("conf") or 1.0),
            "est": bool(r.get("est")),
            "face": f"face_{sid}.png",
            "face_url": f"https://static.atlasacademy.io/JP/Faces/f_{sid}0.png",
            "owned": True,
        })
    yp = list(groups.values())
    for g in yp:
        g["cards"].sort(key=lambda c: (str(c["src"]), -int(c.get("ts") or 0)))
    yp.sort(key=lambda g: (-int(g.get("ts") or 0),
                           str(g.get("name") or "")))

    st = defaultdict(int)
    for r in year_rows:
        n = int(r["count"])
        st["total"] += n
        if r["source"] in ("up", "off", "normal", "bag"):
            st[r["source"]] += n
        elif r["source"] in ("gift", "pick", "self"):
            st["self"] += n
        else:
            st["unknown"] += n
    bags = [e for e in events if pool_year.get(int(e["gid"])) == int(want)
            and (e.get("kind") == KIND_BAG or "福袋" in str(e.get("name") or ""))]
    # 福袋次数按「11 抽一次购买」累计，而不是按卡池个数；同池多袋不能只算 1 次。
    st["bag_times"] = sum(max(0, math.ceil(int(e.get("draws") or 0) / 11.0))
                          for e in bags)
    for k in ("unknown", "up", "off", "normal", "bag", "self", "total",
              "bag_times"):
        st.setdefault(k, 0)
    # 与精确年模型同口径：UP 命中率 = UP / (UP + 歪)。
    st["draws"] = int(st["up"] + st["off"])
    st["rate"] = (st["up"] / st["draws"] * 100.0) if st["draws"] else 0.0

    year_pool_draws = [
        {"gid": int(e["gid"]), "name": str(e.get("name") or ""),
         "year": int(pool_year.get(int(e["gid"]), 0)),
         "kind": str(e.get("kind") or ""), "draws": int(e.get("draws") or 0)}
        for e in events if pool_year.get(int(e["gid"])) == int(want)
    ]
    monthly = defaultdict(int)
    for e in events:
        ts = int(e.get("start") or 0)
        if ts:
            try:
                monthly[time.strftime("%Y-%m", time.localtime(ts))] += int(e["draws"])
            except Exception:
                pass
    baseline = sum(int(r["count"]) for r in rows if int(r["year"] or 0) < 2020)
    post = allocated - baseline
    base_by_sid = defaultdict(int)
    for r in rows:
        if int(r["year"] or 0) < 2020:
            base_by_sid[int(r["sid"])] += int(r["count"])
    conf_sum = sum(float(r["conf"]) * int(r["count"]) for r in year_rows)
    cnt_sum = sum(int(r["count"]) for r in year_rows)
    first_collection = sum(1 for sid, fy in first_year.items()
                           if fy == int(want) and int((copies.get(sid) or {}).get("count") or 0) > 0)
    now_year = _first_year(int(time.time()), starts)
    max_year = max(pool_year.values()) if pool_year else 0
    snapshot_year = max(now_year, max_year)
    out = copy.deepcopy(base_model) if isinstance(base_model, dict) else {}
    out.update({
        "year": int(want), "title_year": str(want), "mode": "year",
        "year_pools": yp, "year_pool_draws": year_pool_draws,
        "monthly_draws": {k: v for k, v in monthly.items()
                          if k.startswith(f"{int(want):04d}-")},
        "year_stat": dict(st), "grid_year": [],
        "year_mine": first_collection, "year_all": 0,
        "_first_collection": first_collection,
        "_historical_rebuild": True, "_history_model": True,
        "_accuracy": (conf_sum / cnt_sum) if cnt_sum else 0.0,
        "_target_snapshot_year": snapshot_year,
        "_target_total": total_snapshot,
        "_allocated_total": allocated,
        "_post2020_total": post,
        "_baseline_total": baseline,
        "_baseline_by_sid": dict(base_by_sid),
        "_exact_years": [],
        "_snapshot_from": "current",
        "_target_sids": sorted(copies),
        "_old_sids": sorted(sid for sid, fy in first_year.items() if fy < 2020),
        "snapshot_year": snapshot_year,
        "_unallocated": result.get("unallocated") or {},
        "_probability_prior_audit": built.get("audit") or {},
        "_probability_capacity_repairs": int(result.get("capacity_repairs") or 0),
        "_probability_required_repairs": int(result.get("required_repairs") or 0),
        "_probability_required_unmet": result.get("required_unmet") or [],
        "_probability_first_fallback": result.get("first_fallback") or [],
        "_probability_known_year_moves": int(known_moves),
        "_probability_known_year_unmet": int(known_unmet),
        "_probability_plausibility_filtered": int(plaus_filtered),
        "_probability_model_version": PROB_MODEL_VERSION,
    })
    out.pop("last_five", None)
    out.pop("_incomplete", None)
    out.pop("_gap_days", None)
    rb_out = dict(data) if isinstance(data, dict) else {}
    rb_out["detail_available"] = False
    out["_year_rebuild"] = rb_out
    return out


def history_model_prob(base_model, data, year: int, meta: dict) -> dict:
    """生产数据入口：读取当前 DB/快照事实并生成概率重建年度模型。"""
    if not isinstance(data, dict) or not isinstance(meta, dict):
        return {}
    try:
        want = int(year)
    except (TypeError, ValueError):
        return {}
    from . import year_rebuild as yr
    from .history_year import _load_categories

    five_names, all_pools, starts = yr._load_context()
    nums = yr._gacha_nums(meta)
    copies = fixed_copies(meta, five_names)
    categories = _load_categories(yr, set(five_names))
    return build_history_output(
        base_model, data, want, meta, five_names=five_names,
        all_pools=all_pools, starts=starts, categories=categories,
        nums=nums, copies=copies, rb=data)
