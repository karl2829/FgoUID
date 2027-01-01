"""用固定事实+概率分配构造与 ``history_model`` 兼容的输出。

这是新引擎的适配层：全局分配只调用一次，再把请求年份的分配组装成旧卡片
需要的结构。当前通过环境变量 ``FGOUID_PROB_HISTORY=1`` 可做影子验证，默认
仍走旧实现。
"""
from __future__ import annotations

import copy
import time
from collections import defaultdict

from . import game_year
from .history_facts import build_fact_events, event_source, fixed_copies
from .history_probability import infer_allocations
from .gacha_types import KIND_BAG, KIND_NORMAL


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
                         copies: dict[int, dict], rb: dict | None = None,
                         name_hints: dict[str, set[int]] | None = None) -> dict:
    """纯输出适配，便于不依赖 DB 的单测。"""
    gacha_cats = {"圣晶石常驻", "常驻", "期间限定", "剧情限定",
                  "圣晶石期间限定", "常驻（圣晶石）"}
    hard_rows: list[dict] = []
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
    hard_by_sid: dict[int, int] = defaultdict(int)
    # 侧车已确认的赠送/自选是硬事实。
    for item in info.get("supplement") or []:
        if not isinstance(item, dict):
            continue
        src = str(item.get("src") or "")
        if src not in ("gift", "pick", "self"):
            continue
        try:
            sid = int(item.get("svt_id") or 0)
            n = int(item.get("count") or 0)
            y = int(item.get("year") or 0)
        except (TypeError, ValueError):
            continue
        if not sid or n <= 0 or sid not in five_names:
            continue
        hard_rows.append({
            "sid": sid, "year": y, "gid": 0, "name": "赠送" if src == "gift" else "自选",
            "kind": "赠送" if src == "gift" else "自选", "source": src,
            "count": n, "conf": 1.0, "ts": int(item.get("ts") or 0),
        })
        hard_by_sid[sid] += n
        _sub_hard(sid, n)
    # 侧车未定位的自选机会：按候选年份和年度自选次数硬分配。
    try:
        from .history_year import _pick_windows
        pick_windows = _pick_windows()
    except Exception:
        pick_windows = {}
    pick_used: dict[int, int] = defaultdict(int)
    for key, row in (info.get("servants") or {}).items():
        if not isinstance(row, dict):
            continue
        if str(row.get("unlocated_reason") or "") != "self_select_candidate":
            continue
        try:
            sid = int(key)
            left = int(row.get("unlocated") or 0)
        except (TypeError, ValueError):
            continue
        cands = []
        for c in row.get("unlocated_candidates") or []:
            if isinstance(c, dict):
                try:
                    cands.append(int(c.get("year") or 0))
                except (TypeError, ValueError):
                    pass
        for y in sorted({y for y in cands if y > 0}):
            if left <= 0:
                break
            cap = int((pick_windows.get(y) or {}).get("count") or 0)
            room = max(0, cap - pick_used.get(y, 0))
            n = min(left, room)
            if n <= 0:
                continue
            hard_rows.append({
                "sid": sid, "year": y, "gid": 0, "name": "自选", "kind": "自选",
                "source": "pick", "count": n, "conf": 1.0,
                "ts": int((pick_windows.get(y) or {}).get("start") or 0),
            })
            hard_by_sid[sid] += n
            pick_used[y] += n
            left -= n
            _sub_hard(sid, n)
    # 补齐副本数（极少数侧车重复计数时不把负库存写成缺失）
    for sid, n in hard_by_sid.items():
        total = sum(int(r["count"]) for r in hard_rows if int(r["sid"]) == sid)
        if total > int((copies.get(sid) or {}).get("count") or 0):
            # 回退：不重复记赠送/自选，保持总量
            hard_rows = [r for r in hard_rows if not (int(r["sid"]) == sid)]
            gacha_copies[sid] = dict(copies.get(sid) or {})
    built = build_fact_events(
        all_pools, nums, five_names, categories,
        copies=gacha_copies, allow_unobserved_up=True,
        name_hints=name_hints)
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
    by_gid = {int(e["gid"]): e for e in events}
    pool_year = {}
    for e in events:
        pool_year[int(e["gid"])] = _first_year(int(e.get("start") or 0), starts)
    rows = list(hard_rows)
    for (sid, gid), count in result["allocations"].items():
        e = by_gid.get(int(gid))
        if not e:
            continue
        src = event_source(e, sid, categories)
        ts = int(e.get("start") or 0)
        conf = 0.72 if not e.get("unobserved_up") else 0.35
        rows.append({
            "sid": int(sid), "year": pool_year.get(int(gid), 0),
            "gid": int(gid), "name": str(e.get("name") or ""),
            "kind": str(e.get("kind") or ""), "source": src,
            "count": int(count), "conf": conf, "ts": ts,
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
    st["bag_times"] = len(bags)
    for k in ("unknown", "up", "off", "normal", "bag", "self", "total",
              "bag_times"):
        st.setdefault(k, 0)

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
    name_hints: dict[str, set[int]] = defaultdict(set)
    try:
        from .db import _conn
        con = _conn()
        try:
            rows = con.execute(
                "SELECT id, name_cn, aliases FROM servant_entities WHERE rarity=5"
            ).fetchall()
            for row in rows:
                try:
                    sid = int(row["id"])
                except (TypeError, ValueError, KeyError):
                    continue
                vals = [str(row["name_cn"] or "")]
                vals.extend(str(row["aliases"] or "").replace("，", ",").split(","))
                for val in vals:
                    val = val.strip()
                    if len(val) < 2 or val.isdigit() or val not in val.strip("0123456789"):
                        continue
                    name_hints[val].add(sid)
        finally:
            con.close()
    except Exception:
        name_hints = {}
    return build_history_output(
        base_model, data, want, meta, five_names=five_names,
        all_pools=all_pools, starts=starts, categories=categories,
        nums=nums, copies=copies, rb=data, name_hints=name_hints)
