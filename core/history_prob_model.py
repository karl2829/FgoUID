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


def build_history_output(base_model, data, want: int, meta: dict, *,
                         five_names: dict, all_pools: list[dict], starts: dict,
                         categories: dict[int, str], nums: dict[int, int],
                         copies: dict[int, dict]) -> dict:
    """纯输出适配，便于不依赖 DB 的单测。"""
    gacha_cats = {"圣晶石常驻", "常驻", "期间限定", "剧情限定",
                  "圣晶石期间限定", "常驻（圣晶石）"}
    hard_rows: list[dict] = []
    gacha_copies: dict[int, dict] = {}
    for sid, row in (copies or {}).items():
        count = int((row or {}).get("count") or 0)
        if count <= 0:
            continue
        if str(categories.get(int(sid), "") or "") not in gacha_cats:
            # 非抽卡来源（如通关报酬）是固定事实，不参与卡池分配。
            first_ts = int((row or {}).get("first_ts") or 0)
            hard_rows.append({
                "sid": int(sid), "year": _first_year(first_ts, starts),
                "gid": 0, "name": "通关报酬" if str(
                    categories.get(int(sid), "")) == "通关报酬" else "赠送",
                "kind": "赠送", "source": "gift", "count": count,
                "conf": 1.0, "ts": first_ts,
            })
            continue
        gacha_copies[int(sid)] = dict(row)
    built = build_fact_events(
        all_pools, nums, five_names, categories,
        copies=gacha_copies, allow_unobserved_up=True)
    events = built["events"]
    result = infer_allocations(gacha_copies, events)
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

    groups: dict[int, dict] = {}
    for r in year_rows:
        gid = r["gid"]
        g = groups.get(gid)
        if g is None:
            e = by_gid.get(gid) or {}
            g = groups[gid] = {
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
        nums=nums, copies=copies)
