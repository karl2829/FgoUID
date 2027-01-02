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

PROB_MODEL_VERSION = "v4"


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
        from .history_context import _pick_windows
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
            gift_count = int(row.get("count") or 0)
            if gift_count <= 0:
                continue
            hard_rows.append({
                "sid": sid, "year": yy, "gid": 0, "name": "赠送",
                "kind": "赠送", "source": "gift", "count": gift_count,
                "conf": 0.80, "ts": first_ts,
            })
            hard_by_sid[sid] += gift_count
            _sub_hard(sid, gift_count)
    # 当前/上一年度已保存的完整年卡是真实观测：把可确认的抽卡来源副本固定回
    # 其年份/卡池。否则概率回推会把后续年度（如 2027 福袋）的副本推回 2021 小池。
    exact_records = info.get("_exact_records") if isinstance(info.get("_exact_records"), list) else None
    if not exact_records:
        exact_records = []
        if (isinstance(base_model, dict)
                and not base_model.get("_history_model")
                and str(base_model.get("mode") or "year") != "all"):
            exact_records = [base_model]
    seen_models: set[int] = set()
    for em in exact_records:
        if not isinstance(em, dict) or em.get("_history_model"):
            continue
        if id(em) in seen_models:
            continue
        seen_models.add(id(em))
        try:
            ey = int(em.get("year") or 0)
        except (TypeError, ValueError):
            continue
        if ey <= 0:
            continue
        for g in em.get("year_pools") or []:
            if not isinstance(g, dict):
                continue
            try:
                gid = int(g.get("gid") or 0)
            except (TypeError, ValueError):
                gid = 0
            if gid <= 0:
                continue
            gname = str(g.get("name") or "")
            gkind = str(g.get("kind") or "")
            for c in g.get("cards") or []:
                if not isinstance(c, dict):
                    continue
                src = str(c.get("src") or "")
                if src not in ("up", "off", "normal", "bag"):
                    continue
                try:
                    sid = int(c.get("svt_id") or 0)
                    cnt = int(c.get("count") or 0)
                except (TypeError, ValueError):
                    continue
                if sid <= 0 or cnt <= 0:
                    continue
                row = gacha_copies.get(sid)
                if not row:
                    continue
                take = min(cnt, int(row.get("count") or 0))
                if take <= 0:
                    continue
                hard_rows.append({
                    "sid": sid, "year": ey, "gid": gid,
                    "name": gname or "保存记录", "kind": gkind or "",
                    "source": src, "count": take, "conf": 1.0,
                    "est": False, "ts": int(c.get("ts") or g.get("ts") or 0),
                })
                _sub_hard(sid, take)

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
    fixed_bag_by_gid: dict[int, int] = defaultdict(int)
    for r in hard_rows:
        try:
            rgid = int(r.get("gid") or 0)
            rn = int(r.get("count") or 0)
        except (TypeError, ValueError):
            continue
        if rgid > 0 and str(r.get("source") or "") == "bag" and rn > 0:
            fixed_bag_by_gid[rgid] += rn
    for e in events:
        if not (e.get("kind") == KIND_BAG or "福袋" in str(e.get("name") or "")):
            continue
        elig = {int(x) for x in (e.get("featured") or ())}
        elig |= {int(x) for x in (e.get("available") or ())}
        elig |= set((e.get("rates") or {}).keys())
        if elig:
            need = max(1, int(e.get("draws") or 0) // 11)
            need = max(0, need - fixed_bag_by_gid.get(int(e["gid"]), 0))
            if need > 0:
                required.append({
                    "gid": int(e["gid"]), "eligible": elig, "count": need,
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
    allocations = result.get("allocations") or {}
    required_gids = {int(r.get("gid") or 0) for r in (required or [])
                     if isinstance(r, dict) and int(r.get("gid") or 0)}
    # 概率模型 v4：不再做 5% 阈值拒绝，也不生成「未定」桶。
    # expected 给出每个 (从者, 池) 的期望副本数；整份库存按期望闭合。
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
        conf = 0.0
        if expected_total.get(sid_int, 0.0) > 0:
            conf = float(expected_map.get((sid_int, gid_int), 0.0) or 0.0) / expected_total[sid_int]
        rows.append({
            "sid": sid_int, "year": pool_year.get(gid_int, 0),
            "gid": gid_int, "name": str(e.get("name") or ""),
            "kind": str(e.get("kind") or ""), "source": src,
            "count": int(count), "conf": conf, "est": True, "ts": ts,
        })
    total_snapshot = sum(int((v or {}).get("count") or 0)
                         for v in copies.values())
    allocated = sum(int(r["count"]) for r in rows)
    first_year = {sid: _first_year(int((row or {}).get("first_ts") or 0), starts)
                  for sid, row in copies.items()}
    year_rows = [r for r in rows if r["year"] == int(want)]

    # ---- 按从者的概率分布（唯一展示口径）----
    # 固定事件是确定来源；其余副本按 (池抽数 × 单抽概率) 的后验权重分布。
    # 每个来源的概率 = 该来源期望副本数 / 该从者持有副本数；不设阈值/未知桶。
    hard_by_sid: dict[int, list[dict]] = defaultdict(list)
    for r in hard_rows:
        try:
            hard_by_sid[int(r["sid"])].append(r)
        except (TypeError, ValueError):
            continue
    exp_by_sid: dict[int, list[dict]] = defaultdict(list)
    for (sid, gid), val in expected_map.items():
        try:
            v = float(val or 0.0)
        except (TypeError, ValueError):
            continue
        if v <= 0.0:
            continue
        e = by_gid.get(int(gid))
        if not e:
            continue
        exp_by_sid[int(sid)].append({
            "gid": int(gid),
            "year": int(pool_year.get(int(gid), 0)),
            "name": str(e.get("name") or ""),
            "source": event_source(e, int(sid), categories),
            "kind": str(e.get("kind") or ""),
            "draws": int(e.get("draws") or 0),
            "ts": int(e.get("start") or 0),
            "expected": v,
        })
    servant_probs: list[dict] = []
    year_servants: list[dict] = []
    for sid in sorted(copies):
        total = int((copies.get(sid) or {}).get("count") or 0)
        if total <= 0:
            continue
        fixed = hard_by_sid.get(int(sid), [])
        sources: list[dict] = []
        for r in fixed:
            cnt = int(r.get("count") or 0)
            if cnt <= 0:
                continue
            sources.append({
                "name": str(r.get("name") or ""),
                "source": str(r.get("source") or ""),
                "kind": str(r.get("kind") or ""),
                "year": int(r.get("year") or 0), "gid": 0,
                "expected": float(cnt), "prob": cnt / total,
                "fixed": True, "draws": 0, "ts": int(r.get("ts") or 0),
            })
        for ent in exp_by_sid.get(int(sid), []):
            sources.append({
                "name": ent["name"], "source": ent["source"],
                "kind": ent["kind"], "year": ent["year"], "gid": ent["gid"],
                "expected": ent["expected"], "prob": ent["expected"] / total,
                "fixed": False, "draws": ent["draws"], "ts": ent["ts"],
            })
        accounted = sum(float(x["expected"]) for x in sources)
        gap = max(0.0, float(total) - accounted)
        if gap > 1e-7:
            sources.append({
                "name": "无可用卡池", "source": "missing", "kind": "数据缺口",
                "year": 0, "gid": 0, "expected": gap, "prob": gap / total,
                "fixed": False, "draws": 0, "ts": 0,
            })
        sources.sort(key=lambda x: (-float(x["prob"]), int(x["year"]), str(x["name"])))
        year_expected: dict[int, float] = defaultdict(float)
        for x in sources:
            year_expected[int(x["year"])] += float(x["expected"])
        years = [
            {"year": int(y), "expected": float(v), "prob": float(v) / total}
            for y, v in sorted(year_expected.items()) if v > 0
        ]
        conf = max((float(x["prob"]) for x in sources), default=0.0)
        entry = {
            "svt_id": int(sid), "name": five_names.get(int(sid), ""),
            "face": f"face_{int(sid)}.png", "total": total,
            "years": years, "sources": sources,
            "map_year": max(years, key=lambda x: (x["prob"], -x["year"]))["year"]
            if years else 0,
            "confidence": conf,
        }
        servant_probs.append(entry)
        target_expected = float(year_expected.get(int(want), 0.0))
        if target_expected > 1e-9:
            ye = dict(entry)
            ye["expected"] = target_expected
            ye["prob"] = target_expected / total
            year_servants.append(ye)
    year_servants.sort(key=lambda x: (-x["expected"], -x["total"], str(x["name"])))
    allocated_expected = sum(float(x.get("expected") or 0.0)
                             for ent in servant_probs
                             for x in (ent.get("sources") or []))
    baseline_expected = sum(float(x.get("expected") or 0.0)
                            for ent in servant_probs
                            for x in (ent.get("sources") or [])
                            if 0 < int(x.get("year") or 0) < 2020)
    base_by_sid_expected: dict[int, float] = defaultdict(float)
    for ent in servant_probs:
        for x in ent.get("sources") or []:
            if 0 < int(x.get("year") or 0) < 2020:
                base_by_sid_expected[int(ent["svt_id"])] += float(x.get("expected") or 0.0)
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

    # 年度展示统计：沿用定稿展示的点估计口径；模型概率分布仍保留在
    # servant_probs/year_servants 中供内部使用。这里不改变模型概率。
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
    allocated = allocated_expected
    baseline = baseline_expected
    post = allocated - baseline
    base_by_sid = base_by_sid_expected
    conf_sum = sum(float(e.get("confidence") or 0.0) * float(e.get("expected") or 0.0)
                   for e in year_servants)
    cnt_sum = sum(float(e.get("expected") or 0.0) for e in year_servants)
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
        "servant_probs": servant_probs,
        "year_servants": year_servants,
        "_probability_model_version": PROB_MODEL_VERSION,
    })
    out.pop("last_five", None)
    out.pop("_incomplete", None)
    out.pop("_gap_days", None)
    return out


def history_model_prob(base_model, data, year: int, meta: dict) -> dict:
    """生产数据入口：读取当前 DB/固定事实并生成概率年度模型。"""
    if data is None:
        data = {}
    if not isinstance(data, dict) or not isinstance(meta, dict):
        return {}
    try:
        want = int(year)
    except (TypeError, ValueError):
        return {}
    from .history_context import _gacha_nums, _load_categories, _load_context

    five_names, all_pools, starts = _load_context()
    nums = _gacha_nums(meta)
    copies = fixed_copies(meta, five_names)
    categories = _load_categories(set(five_names))
    return build_history_output(
        base_model, data, want, meta, five_names=five_names,
        all_pools=all_pools, starts=starts, categories=categories,
        nums=nums, copies=copies, rb=data)
