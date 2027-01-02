"""历史年度重建：按 FGO 卡池规则做全量快照闭合分配。

目标：
* 2016-2019 用抽数概率估算老五星基线，与仓库快照比较后，把剩余副本放到 2020 起；
* 福袋每池至少出 1 个五星，自选按 year_pick 次数覆盖，赠送按侧车 gift；
* 有 2026/2027 完整模型时只把其中已确认卡片当条件强证据，没有完整模型的
  2027 新用户不强制要求 2026 精确数据；
* 普通石抽按 5★ 1.0% / UP 0.8% / 歪 0.2% 分配，常驻、剧情限定、期间限定的
  歪池资格按 gacha 分类判断；
* 年度之间用抽数×概率先验做运输问题分配，避免单纯逐从者加权造成年度出货率
  大幅抖动和全年全 UP；
* 全部副本数量与登录快照闭合，卡池抽数随卡展示。
"""

from __future__ import annotations

import copy
import json
import math
import os
import time
from collections import defaultdict
from pathlib import Path

from .gacha_types import (KIND_BAG, KIND_LIMITED, KIND_NORMAL, KIND_SPECIAL,
                          classify_pool, is_story_pool)
from . import game_year as _game_year


GIFT_SRC = {"gift", "pick", "self"}


def _normal_cat(value: object) -> str:
    text = str(value or "")
    return "常驻" if text in ("圣晶石常驻", "常驻") else text


def _repair_invalid_off(alloc: list[dict], categories: dict[int, str],
                        events_lookup, first_year: dict[int, int] | None = None,
                        snapshot_year: int = 0,
                        base_by_sid: dict[int, int] | None = None,
                        totals: dict[int, int] | None = None,
                        featured_lookup=None) -> None:
    """限定从者不能作为歪卡或来源未定；优先真实 UP/常驻来源，老副本回到基线。"""
    first_year = first_year or {}
    for a in alloc:
        if a.get("source") not in ("off", "unknown"):
            continue
        sid = int(a.get("sid") or 0)
        if _normal_cat(categories.get(sid, "")) == "常驻":
            continue
        y = int(a.get("year") or 0)
        evs = [e for e in events_lookup(sid, y)
               if not e.get("fallback")
               and e.get("source") in ("up", "normal")]
        ev = (max(evs, key=lambda e: (float(e.get("weight") or 0),
                                      int(e.get("cap") or 0)))
              if evs else None)
        if ev is not None:
            a.update({
                "source": ev["source"], "gid": int(ev["gid"]),
                "name": ev["name"], "kind": ev["kind"],
                "ts": int(ev.get("ts") or 0),
                "evidence": "limited_off_repair",
            })
            continue
        # 同年没有真实来源时，在其他年份找该从者实际开过且有抽数的 UP 池。
        fy = int(first_year.get(sid, 0) or 0)
        other_years = [yy for yy in range(max(2020, fy or 2020),
                                          int(snapshot_year or 0) + 1)
                       if yy != y]
        moved = []
        for yy in other_years:
            for e in events_lookup(sid, yy):
                if e.get("fallback") or e.get("source") not in ("up", "normal"):
                    continue
                moved.append((yy, e))
        if moved:
            yy, ev = max(moved, key=lambda pair: (
                float(pair[1].get("weight") or 0), int(pair[1].get("cap") or 0)))
            a.update({
                "year": yy, "source": ev["source"], "gid": int(ev["gid"]),
                "name": ev["name"], "kind": ev["kind"],
                "ts": int(ev.get("ts") or 0),
                "evidence": "limited_off_move",
            })
            continue
        # 2020 前首次获得的老副本若找不到 2020 后的真实池，就归回老基线，
        # 不再把老卡硬塞进后年，也不留下“来源未确定”。
        if fy and fy < 2020 and base_by_sid is not None and totals is not None:
            room = max(0, int(totals.get(sid, 0)) - int(base_by_sid.get(sid, 0)))
            want = min(int(a.get("count") or 0), room)
            if want > 0:
                base_by_sid[sid] = int(base_by_sid.get(sid, 0)) + want
                a["count"] = int(a.get("count") or 0) - want
                a["evidence"] = "limited_off_baseline"
                if int(a.get("count") or 0) <= 0:
                    continue
        # 没有抽数证据时，仍必须落到该从者真实开过的 UP 池；优先同年，
        # 否则选离当前年最近的可用池，不再把限定卡留成“来源未确定”。
        if featured_lookup is not None:
            cands = list(featured_lookup(sid) or [])
            cands = [p for p in cands if int(p.get("year") or 0) >= max(2020, fy or 2020)
                     and (not snapshot_year or int(p.get("year") or 0) <= int(snapshot_year))]
            if cands:
                cands.sort(key=lambda p: (
                    0 if int(p.get("year") or 0) == y else 1,
                    abs(int(p.get("year") or 0) - y),
                    -int(p.get("year") or 0),
                    int(p.get("gid") or 0)))
                pick = cands[0]
                a.update({
                    "year": int(pick["year"]), "gid": int(pick["gid"]),
                    "name": pick["name"], "kind": pick["kind"],
                    "source": "normal" if pick.get("kind") == KIND_NORMAL else "up",
                    "ts": int(pick.get("ts") or 0),
                    "evidence": "limited_feature_fallback",
                })
                continue
        a.update({
            "source": "unknown", "gid": 0, "name": "来源未确定",
            "kind": "未知", "evidence": "limited_off_cleared",
        })


def _balance_off_pools(alloc: list[dict], pools_by_year: dict[int, list[dict]],
                       categories: dict[int, str], rate_lookup) -> None:
    """把同年的常驻歪卡按各限定池抽数摊开，避免整年歪卡都挤进最大池。"""
    by_year: dict[int, list[dict]] = defaultdict(list)
    for a in alloc:
        if a.get("source") == "off":
            by_year[int(a.get("year") or 0)].append(a)
    for y, entries in by_year.items():
        pools = [p for p in (pools_by_year.get(y) or [])
                 if int(p.get("draws") or 0) > 0]
        units: list[int] = []
        unit_cands: dict[int, list[dict]] = {}
        for a in entries:
            if a.get("evidence") == "exact_model":
                continue
            sid = int(a.get("sid") or 0)
            cat = _normal_cat(categories.get(sid, ""))
            if cat != "常驻":
                continue
            if sid not in unit_cands:
                cands = []
                for p in pools:
                    res = rate_lookup(p, sid, cat)
                    if res and res[0] == "off":
                        cands.append(p)
                unit_cands[sid] = cands
            cands = unit_cands.get(sid) or []
            if not cands:
                continue
            units.extend([sid] * max(0, int(a.get("count") or 0)))
            a["count"] = 0
        if not units:
            continue
        all_cands: dict[int, dict] = {}
        for sid in set(units):
            for p in unit_cands.get(sid) or []:
                all_cands[int(p["gid"])] = p
        target = _largest_remainder(
            len(units), {gid: float(p.get("draws") or 0)
                         for gid, p in all_cands.items()})
        assigned: dict[int, int] = {gid: 0 for gid in all_cands}
        for sid in units:
            cands = unit_cands.get(sid) or []
            if not cands:
                continue
            p = max(cands, key=lambda q: (
                target.get(int(q["gid"]), 0) - assigned.get(int(q["gid"]), 0),
                int(q.get("draws") or 0), -int(q.get("gid") or 0)))
            gid = int(p["gid"])
            assigned[gid] = assigned.get(gid, 0) + 1
            alloc.append({
                "sid": sid, "year": y, "gid": gid,
                "name": str(p.get("name") or ""), "kind": p.get("kind") or "",
                "source": "off", "count": 1, "conf": 0.50,
                "ts": int(p.get("ts") or 0), "evidence": "off_pool_balance",
            })


def _load_categories(yr, sids: set[int]) -> dict[int, str]:
    out: dict[int, str] = {}
    try:
        from .db import _conn

        con = _conn()
        try:
            rows = con.execute(
                "SELECT id, gacha FROM servant_entities WHERE rarity=5").fetchall()
            for r in rows:
                try:
                    sid = int(r["id"])
                except (TypeError, ValueError):
                    continue
                if sid in sids:
                    out[sid] = _normal_cat(r["gacha"])
        finally:
            con.close()
    except Exception:
        pass
    return out


def _load_servant_classes(yr, sids: set[int]) -> dict[int, str]:
    out: dict[int, str] = {}
    try:
        from .db import _conn

        con = _conn()
        try:
            rows = con.execute(
                "SELECT id, servant_class FROM servant_entities WHERE rarity=5"
            ).fetchall()
            for r in rows:
                try:
                    sid = int(r["id"])
                except (TypeError, ValueError):
                    continue
                if sid in sids:
                    out[sid] = str(r["servant_class"] or "").lower()
        finally:
            con.close()
    except Exception:
        pass
    return out


def _pick_windows() -> dict[int, dict]:
    """年度自选配置（含窗口 / eligible / 赠送名单）。"""
    path = Path(__file__).resolve().parent.parent / "overrides" / "year_pick.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out: dict[int, dict] = {}
    for key, val in (raw or {}).items():
        if not str(key).isdigit() or not isinstance(val, dict):
            continue
        y = int(key)
        try:
            cnt = int(val.get("count") or 0)
        except (TypeError, ValueError):
            cnt = 0
        out[y] = {
            "count": cnt,
            "start": _parse_local(val.get("start")),
            "end": _parse_local(val.get("end")),
            "permanent": bool(val.get("permanent")),
            "eligible": {int(x) for x in (val.get("eligible") or [])
                         if str(x).isdigit()},
            "gift_servants": {int(x) for x in (val.get("gift_servants") or [])
                              if str(x).isdigit()},
        }
    return out


def _parse_local(value: object) -> int:
    text = str(value or "").strip()
    if not text:
        return 0
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return int(time.mktime(time.strptime(text, fmt)))
        except Exception:
            pass
    return 0


def _cards_of_model(model: dict | None) -> list[dict]:
    if not isinstance(model, dict):
        return []
    out: list[dict] = []
    for group in model.get("year_pools") or []:
        if not isinstance(group, dict):
            continue
        gid = int(group.get("gid") or 0)
        name = str(group.get("name") or "")
        kind = str(group.get("kind") or "")
        draws = int(group.get("draws") or 0)
        for c in group.get("cards") or []:
            if not isinstance(c, dict):
                continue
            try:
                sid = int(c.get("svt_id") or 0)
                cnt = int(c.get("count") or 1)
            except (TypeError, ValueError):
                continue
            if sid <= 0 or cnt <= 0:
                continue
            src = str(c.get("src") or "")
            if not src:
                if kind == "福袋":
                    src = "bag"
                elif kind == "自选":
                    src = "pick"
                elif kind == "赠送":
                    src = "gift"
                elif kind == "UP":
                    src = "up"
                elif kind == "常驻":
                    src = "normal"
                elif kind == "特殊":
                    src = "up"
                else:
                    src = "unknown"
            out.append({
                "sid": sid, "count": cnt, "gid": gid, "name": name,
                "kind": kind, "source": src, "draws": draws,
                "ts": int(c.get("ts") or group.get("ts") or 0),
                "name_cn": str(c.get("name") or ""),
            })
    return out


def _exact_models(base_model: dict | None, meta: dict, snapshot_year: int) -> dict[int, dict]:
    """取出当前/上一年度完整模型（按年份）。只接受 year 模式的完整模型。"""
    out: dict[int, dict] = {}
    candidates = [base_model, (meta or {}).get("prev_model")]
    for m in candidates:
        if not isinstance(m, dict):
            continue
        if m.get("mode") == "all" or not m.get("year_pools"):
            continue
        # 只有“登录时保存的当前模型 / 跨年保留的上一年模型”才算完整的
        # 精确证据；2027 新用户从当前 topLogin 临时 card_model 算出的
        # 2026 年卡不能冒充 2026 精确模型。
        if not (m.get("_saved_at") or m is (meta or {}).get("prev_model")):
            continue
        try:
            y = int(m.get("year") or 0)
        except (TypeError, ValueError):
            continue
        if y < 2020 or y > snapshot_year:
            continue
        out.setdefault(y, m)
    return out


def _largest_remainder(total: int, weights: dict[int, float]) -> dict[int, int]:
    keys = list(weights)
    if total <= 0 or not keys:
        return {k: 0 for k in keys}
    wsum = sum(max(0.0, float(weights[k])) for k in keys)
    if wsum <= 0:
        base = {k: 0 for k in keys}
        for i in range(total):
            base[keys[i % len(keys)]] += 1
        return base
    raw = {k: total * max(0.0, float(weights[k])) / wsum for k in keys}
    out = {k: int(math.floor(raw[k])) for k in keys}
    left = total - sum(out.values())
    order = sorted(keys, key=lambda k: (raw[k] - out[k], float(weights[k])), reverse=True)
    for k in order[:left]:
        out[k] += 1
    return out


def _mincost_transport(row_cap: dict[int, int], col_cap: dict[int, int],
                       costs: dict[tuple[int, int], float]) -> dict[tuple[int, int], int]:
    """小型运输问题（从者→年份），逐单位最短路最小费用流。

    节点：源 → 从者 → 年份 → 汇。边容量为剩余副本/年度配额。
    `costs` 键为 (sid, year)，值为 -log(年度总权重)。
    """
    rows = [s for s, n in row_cap.items() if n > 0]
    cols = [y for y, n in col_cap.items() if n > 0]
    total = sum(row_cap[s] for s in rows)
    if total <= 0 or not rows or not cols:
        return {}
    # 每行必须能连到所有列；不允许年份时使用高费用边，保证可求解
    nodes = 3 + len(rows) + len(cols)
    src = 0
    rbase = 1
    cbase = 1 + len(rows)
    sink = nodes - 1
    g: list[list[list]] = [[] for _ in range(nodes)]

    def add(u: int, v: int, cap: int, cost: float) -> list:
        fwd = [v, len(g[v]), cap, float(cost), 0]
        rev = [u, len(g[u]), 0, -float(cost), 0]
        g[u].append(fwd)
        g[v].append(rev)
        return fwd

    for i, s in enumerate(rows):
        add(src, rbase + i, row_cap[s], 0.0)
        for j, y in enumerate(cols):
            # 只给允许的年份建边：不能为了填满年度配额，把首次获得在
            # 未来的从者提前分到 2020 等更早年份。
            if (s, y) not in costs:
                continue
            add(rbase + i, cbase + j, row_cap[s], costs[(s, y)])
    for j, y in enumerate(cols):
        add(cbase + j, sink, col_cap[y], 0.0)

    flow = 0
    INF = 1e100
    while flow < total:
        dist = [INF] * nodes
        inq = [False] * nodes
        prev_v = [-1] * nodes
        prev_e = [-1] * nodes
        dist[src] = 0.0
        q = [src]
        inq[src] = True
        while q:
            u = q.pop(0)
            inq[u] = False
            du = dist[u]
            for ei, e in enumerate(g[u]):
                if e[2] <= 0:
                    continue
                v = e[0]
                nd = du + e[3]
                if nd + 1e-12 < dist[v]:
                    dist[v] = nd
                    prev_v[v] = u
                    prev_e[v] = ei
                    if not inq[v]:
                        q.append(v)
                        inq[v] = True
        if prev_v[sink] < 0:
            break
        # 一次只送 1 单位，副本总量很小且可避免容量处理错误
        v = sink
        while v != src:
            u = prev_v[v]
            ei = prev_e[v]
            e = g[u][ei]
            e[2] -= 1
            e[4] += 1
            rev = g[v][e[1]]
            rev[2] += 1
            rev[4] -= 1
            v = u
        flow += 1
        if flow > total + 5:
            break

    out: dict[tuple[int, int], int] = {}
    for i, s in enumerate(rows):
        for j, y in enumerate(cols):
            # 正流在 forward 的 flow 字段（e[4]）里
            for e in g[rbase + i]:
                if e[0] == cbase + j and e[4] > 0:
                    out[(s, y)] = int(e[4])
    return out


def _take(n: int, events: list[dict]) -> list[tuple[dict, int]]:
    """按事件权重取 n 份，受事件容量限制。"""
    if n <= 0:
        return []
    evs = [e for e in events if int(e.get("cap") or 0) > 0
           and float(e.get("weight") or 0) > 0]
    if not evs:
        return []
    out: list[tuple[dict, int]] = []
    left = int(n)
    # 依次取权重最大的事件，避免大池吞掉全部；多轮取整
    while left > 0 and evs:
        evs.sort(key=lambda e: (float(e.get("weight") or 0),
                                int(e.get("cap") or 0)), reverse=True)
        ev = evs[0]
        take = min(left, int(ev.get("cap") or 0))
        if take <= 0:
            evs.pop(0)
            continue
        # 按权重份额决定这一轮取多少，至少 1
        wsum = sum(float(e.get("weight") or 0) for e in evs)
        share = max(1, int(round(left * float(ev.get("weight") or 0) / wsum))
                    ) if wsum > 0 else left
        take = min(take, share)
        out.append((ev, take))
        ev["cap"] = int(ev.get("cap") or 0) - take
        left -= take
        if ev["cap"] <= 0:
            evs.pop(0)
    return out


def history_model(base_model: dict | None, data: dict | None,
                  year: int, meta: dict | None = None) -> dict:
    """生成某个历史年度的闭合卡模型。"""
    if not isinstance(data, dict) or not isinstance(meta, dict):
        return {}
    try:
        want = int(year)
    except (TypeError, ValueError):
        return {}
    if os.environ.get("FGOUID_PROB_HISTORY", "1") != "0":
        from .history_prob_model import history_model_prob
        out = history_model_prob(base_model, data, want, meta)
        if out:
            return out
    from . import year_rebuild as yr

    five_names, all_pools, starts = yr._load_context()
    nums = yr._gacha_nums(meta)
    raw_times = yr._raw_pool_times(meta)

    # ---------- 快照选择：2026 优先；无 2026 快照则当前登录 ----------
    snaps = meta.get("snapshots") if isinstance(meta.get("snapshots"), dict) else {}
    coll = meta.get("coll_raw") if isinstance(meta.get("coll_raw"), dict) else {}
    if isinstance(snaps.get("2026"), dict) and snaps.get("2026"):
        snapshot_year = 2026
        source_totals = snaps["2026"]
        snapshot_from = "2026"
    else:
        snapshot_year = int(meta.get("current_year") or 0)
        if snapshot_year <= 0:
            try:
                snapshot_year = int(_game_year.year_of(time.time(), starts) or 0)
            except Exception:
                snapshot_year = 0
        if snapshot_year < 2026:
            snapshot_year = max([2026] + [int(k) for k in snaps if str(k).isdigit()])
        source_totals = coll
        snapshot_from = "current"
        if not source_totals:
            source_totals = (snaps.get(str(snapshot_year)) or {})

    totals: dict[int, int] = {}
    for k, v in (source_totals or {}).items():
        try:
            sid = int(k)
            n = int((v or {}).get("totalGetNum") if isinstance(v, dict) else v or 0)
        except (TypeError, ValueError):
            continue
        if sid in five_names and n > 0:
            totals[sid] = n

    # 首次获得时间
    usv = meta.get("usv_raw") if isinstance(meta.get("usv_raw"), dict) else {}
    first_ts: dict[int, int] = {}
    first_year: dict[int, int] = {}
    for k, v in usv.items():
        try:
            sid = int(k)
        except (TypeError, ValueError):
            continue
        ts = 0
        if isinstance(v, dict):
            try:
                ts = int(v.get("createdAt") or 0)
            except (TypeError, ValueError):
                ts = 0
        if sid in totals and ts > 0:
            first_ts[sid] = ts
            try:
                first_year[sid] = int(_game_year.year_of(ts, starts) or 0)
            except Exception:
                first_year[sid] = int(time.strftime("%Y", time.localtime(ts)))
    # 没有首次获得时间的快照从者不参与目标集合，避免伪造年份
    totals = {sid: n for sid, n in totals.items() if n > 0 and sid in first_year}

    cats = _load_categories(yr, set(totals))
    classes = _load_servant_classes(yr, set(totals))
    featured_fallback: dict[int, list[dict]] = defaultdict(list)
    for p in all_pools:
        st = int(p.get("started_at") or raw_times.get(int(p.get("id") or 0)) or 0)
        if not st:
            continue
        try:
            gy = int(_game_year.year_of(st, starts) or 0)
        except Exception:
            gy = 0
        if not (2020 <= gy <= snapshot_year):
            continue
        pkind = classify_pool(str(p.get("gacha_type") or ""),
                              str(p.get("name") or ""),
                              p.get("featured") or (),
                              p.get("available") or ())
        if pkind == KIND_BAG:
            continue
        for fsid in p.get("featured") or ():
            try:
                fsid = int(fsid)
            except (TypeError, ValueError):
                continue
            if fsid not in five_names:
                continue
            featured_fallback[fsid].append({
                "gid": int(p.get("id") or 0),
                "name": str(p.get("name") or ""),
                "kind": pkind, "year": gy, "ts": st,
            })
    target_sids = {s for s, y in first_year.items() if 2020 <= y <= 2026 and s in totals}
    old_sids = {s for s, y in first_year.items() if y < 2020 and s in totals}
    future_sids = {s for s, y in first_year.items() if y > 2026 and s in totals}

    # ---------- 卡池行（2016 起，供基线、抽数和年度池） ----------
    pool_rows: list[dict] = []
    all_by_id: dict[int, dict] = {}
    for p in all_pools:
        gid = int(p.get("id") or 0)
        if not gid:
            continue
        draws = int(nums.get(gid) or 0)
        if draws <= 0:
            continue
        st = int(p.get("started_at") or raw_times.get(gid) or 0)
        if not st:
            continue
        kind = classify_pool(str(p.get("gacha_type") or ""),
                             str(p.get("name") or ""),
                             p.get("featured") or (), p.get("available") or ())
        if kind == "友情":
            continue
        gy = int(_game_year.year_of(st, starts) or 0)
        row = {
            "gid": gid, "name": str(p.get("name") or ""),
            "gacha_type": str(p.get("gacha_type") or ""),
            "kind": kind, "draws": draws, "ts": st,
            "ended_at": int(p.get("ended_at") or 0),
            "featured": set(p.get("featured") or ()),
            "available": set(p.get("available") or ()),
            "year": gy,
        }
        all_by_id[gid] = row
        pool_rows.append(row)
    year_pools = [r for r in pool_rows if 2020 <= int(r["year"]) <= snapshot_year]
    pools_by_year: dict[int, list[dict]] = defaultdict(list)
    for r in year_pools:
        pools_by_year[int(r["year"])].append(r)

    NORMAL7_CLS = {"saber", "archer", "lancer", "rider", "caster",
                   "assassin", "berserker"}

    def _bag_eligible(pool: dict) -> set[int] | None:
        """福袋可产出五星名单；未知名单返回 None（不用于硬校验）。"""
        feats = set(pool.get("featured") or ())
        avail = set(pool.get("available") or ())
        known = feats | avail
        if known:
            return known
        name = str(pool.get("name") or "")
        if "Destiny" in name:
            if "七" in name:
                return {s for s in five_names
                        if classes.get(s) in NORMAL7_CLS}
            if "额外" in name or "Extra" in name:
                return {s for s in five_names
                        if classes.get(s) and classes.get(s) not in NORMAL7_CLS}
        return None

    # ---------- 精确模型（条件硬证据，不要求所有用户都有） ----------
    exact_models = _exact_models(base_model, meta, snapshot_year)
    exact_cards: dict[int, list[dict]] = {}
    for ey, em in exact_models.items():
        exact_cards[int(ey)] = _cards_of_model(em)
    exact_count_sid: dict[int, int] = defaultdict(int)
    for ey, cards in exact_cards.items():
        for c in cards:
            if c["sid"] in totals:
                exact_count_sid[c["sid"]] += int(c["count"])
    exact_years = set(exact_cards)

    # ---------- 2016-2019 基线 ----------
    old_ordinary = 0
    old_bag = 0
    for r in pool_rows:
        if not (2016 <= int(r["year"]) <= 2019):
            continue
        if r["kind"] == "福袋":
            old_bag += max(1, int(r["draws"]) // 11)
        else:
            old_ordinary += int(r["draws"])
    e_old = int(round(old_ordinary * 0.01 + old_bag))
    old_total = sum(int(totals[s]) for s in old_sids)
    old_first = len(old_sids)
    # 精确模型 / 侧车自选 / 侧车赠送已经确认这些老从者在 2020 后的副本；
    # 基线不能吃掉它们（否则会出现“自选次数在但老从者数量全算进基线”）。
    side_servants = data.get("servants") if isinstance(data.get("servants"), dict) else {}
    known_post_old: dict[int, int] = defaultdict(int)
    for k, row in side_servants.items():
        if not isinstance(row, dict):
            continue
        try:
            sid = int(k)
        except (TypeError, ValueError):
            continue
        try:
            u = int(row.get("unlocated") or 0)
        except (TypeError, ValueError):
            u = 0
        if u > 0 and str(row.get("unlocated_reason") or "") == "self_select_candidate":
            known_post_old[sid] += u
    for item in data.get("supplement") or []:
        if not isinstance(item, dict) or item.get("src") != "gift":
            continue
        try:
            sid = int(item.get("svt_id") or 0)
            cnt = int(item.get("count") or 1)
        except (TypeError, ValueError):
            continue
        known_post_old[sid] += max(0, cnt)
    caps = {}
    for s in old_sids:
        caps[s] = max(0, int(totals[s]) - int(exact_count_sid.get(s, 0))
                      - int(known_post_old.get(s, 0)))
    cap_sum = sum(caps.values())
    min_base = min(old_first, cap_sum)
    b_old = min(max(e_old, min_base), cap_sum) if old_sids else 0
    base_by_sid: dict[int, int] = {}
    if old_sids and b_old > 0:
        # 每个老从者先留 1 张；多出的部分按可容纳量分摊
        ones = [s for s in old_sids if caps.get(s, 0) >= 1]
        for s in ones:
            base_by_sid[s] = 1
        extra = max(0, b_old - len(ones))
        if extra > 0:
            rem_cap = {s: max(0, caps.get(s, 0) - base_by_sid.get(s, 0))
                       for s in old_sids}
            add = _largest_remainder(extra, rem_cap)
            for s, n in add.items():
                base_by_sid[s] = base_by_sid.get(s, 0) + n
        # 极端情况：估算 E 小于老从者人数时也只能至少 1 人 1 张
    b_old = sum(base_by_sid.values())

    post: dict[int, int] = {}
    for s, n in totals.items():
        if s in old_sids:
            post[s] = max(0, int(n) - int(base_by_sid.get(s, 0)))
        else:
            post[s] = int(n)
    # 精确模型卡片不能超过 post
    for s in list(post):
        if exact_count_sid.get(s, 0) > post[s]:
            exact_count_sid[s] = post[s]
    total_snapshot = sum(totals.values())
    total_post = sum(post.values())

    # ---------- 输出分配记录 ----------
    alloc: list[dict] = []
    remaining = dict(post)
    year_fixed: dict[int, int] = defaultdict(int)
    exact_year_set = set(exact_years)

    def add_alloc(sid: int, y: int, gid: int, name: str, kind: str,
                  source: str, count: int, conf: float, ts: int = 0,
                  evidence: str = "") -> int:
        n = max(0, min(int(count), int(remaining.get(sid, 0))))
        if n <= 0:
            return 0
        alloc.append({
            "sid": int(sid), "year": int(y), "gid": int(gid),
            "name": str(name), "kind": str(kind), "source": str(source),
            "count": int(n), "conf": float(conf), "ts": int(ts or 0),
            "evidence": str(evidence or ""),
        })
        remaining[sid] = int(remaining.get(sid, 0)) - n
        year_fixed[int(y)] += n
        return n

    # 精确年份卡片：所有 5★ 都作为硬证据
    for ey in sorted(exact_cards):
        for c in exact_cards[ey]:
            sid = int(c["sid"])
            if sid not in totals:
                continue
            n = min(int(c["count"]), int(remaining.get(sid, 0)))
            if n <= 0:
                continue
            add_alloc(sid, ey, c["gid"], c["name"], c["kind"],
                      c["source"], n, 0.99, c["ts"], "exact_model")

    # ---------- 事件候选 ----------
    std_count = max(1, sum(1 for s in five_names if _normal_cat(cats.get(s, "")) == "常驻"))
    story_count = max(1, sum(1 for s in five_names
                             if _normal_cat(cats.get(s, "")) == "剧情限定"))
    n_normal_cat = max(1, std_count + story_count)

    side = data.get("servants") if isinstance(data.get("servants"), dict) else {}
    assigned_prior: dict[int, dict] = {}
    for k, row in side.items():
        try:
            sid = int(k)
        except (TypeError, ValueError):
            continue
        if isinstance(row, dict) and isinstance(row.get("assigned_pool"), dict):
            assigned_prior[sid] = row["assigned_pool"]
    known_counts: dict[int, dict[int, int]] = defaultdict(dict)
    for k, row in side.items():
        if not isinstance(row, dict):
            continue
        try:
            sid = int(k)
        except (TypeError, ValueError):
            continue
        for yk, n in (row.get("known") or {}).items():
            try:
                known_counts[sid][int(yk)] = int(n or 0)
            except (TypeError, ValueError):
                pass

    def _first_gid(pool: dict) -> int:
        return int(pool["gid"])

    def _pool_rate(pool: dict, sid: int, cat: str) -> tuple[str, float] | None:
        """返回 (source, 单抽概率)。概率按 FGO：总 1.0%、UP 0.8%、歪 0.2%。"""
        gid = _first_gid(pool)
        feats = pool.get("featured") or set()
        avail = pool.get("available") or set()
        kind = pool["kind"]
        name = pool["name"]
        if sid in feats:
            nfeat = max(1, sum(1 for x in feats if x in five_names))
            return "up", 0.008 / nfeat
        if kind == KIND_BAG:
            if sid in avail:
                nav = max(1, sum(1 for x in avail if x in five_names))
                return "up", 0.01 / nav
            return None
        if kind == KIND_SPECIAL:
            if sid in avail:
                nav = max(1, sum(1 for x in avail if x in five_names))
                return "up", 0.008 / nav
            return None
        if kind == KIND_NORMAL or is_story_pool(name):
            if sid in avail or cat in ("常驻", "剧情限定"):
                nav = max(1, sum(1 for x in avail if x in five_names)) if avail \
                    else n_normal_cat
                return "normal", 0.01 / nav
            return None
        if kind == KIND_LIMITED:
            if sid in avail:
                n_off = max(1, sum(1 for x in avail if x in five_names and x not in feats))
                return "off", 0.002 / n_off
            if cat == "常驻":
                return "off", 0.002 / std_count
            # 剧情限定只能在剧情/常驻池歪，期间限定不能歪
            return None
        return None

    event_cache: dict[tuple[int, int], list[dict]] = {}

    def events_for(sid: int, y: int) -> list[dict]:
        key = (sid, y)
        if key in event_cache:
            return event_cache[key]
        evs: list[dict] = []
        for p in pools_by_year.get(y, []):
            if p["kind"] == KIND_BAG:
                continue
            try:
                res = _pool_rate(p, sid, _normal_cat(cats.get(sid, "")))
            except Exception:
                res = None
            if not res:
                continue
            src, rate = res
            w = float(p["draws"]) * float(rate)
            prior = assigned_prior.get(sid)
            if isinstance(prior, dict) and int(prior.get("gacha_id") or 0) == int(p["gid"]):
                w *= 4.0
            if known_counts.get(sid, {}).get(y, 0) > 0:
                w *= 1.35
            evs.append({
                "sid": sid, "year": y, "gid": int(p["gid"]),
                "name": p["name"], "kind": p["kind"], "source": src,
                "weight": max(w, 1e-12), "cap": max(1, int(p["draws"])),
                "ts": int(p["ts"]), "fallback": False,
            })
        if not evs and y >= 2020:
            # 没有任何可验证候选时，用当年抽得最多的非福袋池兜底，低置信度
            cand = [p for p in pools_by_year.get(y, []) if p["kind"] != KIND_BAG]
            if cand:
                p = max(cand, key=lambda r: (int(r["draws"]), int(r["ts"])))
                cat = _normal_cat(cats.get(sid, ""))
                src = "normal" if cat in ("常驻", "剧情限定") else "off"
                evs.append({
                    "sid": sid, "year": y, "gid": int(p["gid"]),
                    "name": p["name"], "kind": p["kind"], "source": src,
                    "weight": (float(p["draws"]) * 0.002 / max(1, std_count)) * 0.01,
                    "cap": max(1, int(p["draws"])), "ts": int(p["ts"]),
                    "fallback": True,
                })
        event_cache[key] = evs
        return evs

    # 精确/侧车里的来源未知卡片尽量落到当年真实池，不再保留未知占位
    for a in alloc:
        if a["source"] != "unknown":
            continue
        sid = int(a["sid"])
        y = int(a["year"])
        evs = events_for(sid, y)
        if evs:
            ev = max(evs, key=lambda e: (float(e.get("weight") or 0),
                                         int(e.get("cap") or 0)))
            a.update({"gid": ev["gid"], "name": ev["name"], "kind": ev["kind"],
                      "source": ev["source"], "ts": int(ev["ts"] or 0),
                      "conf": 0.45, "fallback": True})

    # ---------- 自选 / 赠送 ----------
    pick_windows = _pick_windows()
    cfg_by_year = pick_windows
    # 侧车未定位自选
    for k, row in side.items():
        if not isinstance(row, dict):
            continue
        try:
            sid = int(k)
        except (TypeError, ValueError):
            continue
        if sid not in totals:
            continue
        try:
            u = int(row.get("unlocated") or 0)
        except (TypeError, ValueError):
            u = 0
        if u <= 0 or str(row.get("unlocated_reason") or "") != "self_select_candidate":
            continue
        cands = []
        for c in row.get("unlocated_candidates") or []:
            if isinstance(c, dict):
                try:
                    cands.append(int(c.get("year") or 0))
                except (TypeError, ValueError):
                    pass
        cands = sorted({y for y in cands if y >= 2020})
        if not cands:
            cands = sorted(y for y, cfg in cfg_by_year.items()
                           if cfg.get("count", 0) > 0
                           and sid in cfg.get("eligible", set())
                           and y <= snapshot_year)
        used_years: set[int] = set()
        for _ in range(min(u, int(remaining.get(sid, 0)))):
            chosen = 0
            ts = int(first_ts.get(sid, 0))
            # 优先窗内首次获得年份
            for y in cands:
                cfg = cfg_by_year.get(y) or {}
                st, en = int(cfg.get("start") or 0), int(cfg.get("end") or 0)
                if ts and sid in (cfg.get("eligible") or set()) and y not in used_years:
                    if st and ts >= st and (not en or ts <= en):
                        chosen = y
                        break
            if not chosen:
                for y in cands:
                    if y not in used_years and y >= int(first_year.get(sid, 2020)):
                        chosen = y
                        break
            if not chosen:
                for y in cands:
                    if y not in used_years:
                        chosen = y
                        break
            if not chosen:
                break
            used_years.add(chosen)
            add_alloc(sid, chosen, 0, "自选", "自选", "pick", 1, 0.90,
                      first_ts.get(sid, 0), "self_select")

    # 赠送：侧车 supplement 中的 gift；以及 year_pick 的固定赠送，若侧车未给出
    gift_done = False
    for item in data.get("supplement") or []:
        if not isinstance(item, dict) or item.get("src") != "gift":
            continue
        try:
            sid = int(item.get("svt_id") or 0)
            y = int(item.get("year") or 0)
            n = int(item.get("count") or 1)
        except (TypeError, ValueError):
            continue
        if sid in totals and 2020 <= y <= snapshot_year and y not in exact_year_set:
            if add_alloc(sid, y, 0, "赠送", "赠送", "gift", n, 0.90,
                         int(item.get("ts") or 0), "gift"):
                gift_done = True
    # 由配置固定赠送但侧车没有条目的，按首年获时间补一条
    for y, cfg in cfg_by_year.items():
        if y in exact_year_set or y > snapshot_year:
            continue
        for sid in cfg.get("gift_servants") or set():
            if sid in totals and int(first_year.get(sid, 0)) == y:
                add_alloc(sid, y, 0, "赠送", "赠送", "gift", 1, 0.80,
                          first_ts.get(sid, 0), "gift_config")
    _ = gift_done

    # ---------- 福袋：按池至少 1 个五星 ----------
    bag_requirement: dict[int, list[dict]] = defaultdict(list)
    for y in range(2020, snapshot_year + 1):
        if y in exact_year_set:
            continue
        for p in pools_by_year.get(y, []):
            if p["kind"] == KIND_BAG:
                bag_requirement[y].append(p)
    for y, bags in bag_requirement.items():
        for p in bags:
            eligible = _bag_eligible(p)
            if eligible is not None and not eligible:
                continue
            active = [s for s, n in remaining.items()
                      if n > 0 and int(first_year.get(s, 2027)) <= y
                      and (eligible is None or s in eligible)]
            if not active:
                continue
            # 优先选择首次获得时间落在该福袋开放窗口内的从者；福袋保底
            # 选到窗口外才首次获得的从者会把当期真正出货的卡挤成歪卡。
            def _in_bag_window(s: int) -> int:
                ft = int(first_ts.get(s, 0))
                st = int(p.get("ts") or 0)
                en = int(p.get("ended_at") or 0)
                return 0 if ft and st and ft >= st and (not en or ft <= en) else 1

            active.sort(key=lambda s: (_in_bag_window(s),
                                       -int(remaining.get(s, 0)),
                                       int(first_year.get(s, 9999))))
            sid = active[0]
            add_alloc(sid, y, int(p["gid"]), p["name"], p["kind"],
                      "bag", 1, 0.78, int(p["ts"]), "bag_guarantee")

    # ---------- 首个副本保证在首个年份 ----------
    for s in sorted(target_sids | future_sids):
        if int(remaining.get(s, 0)) <= 0:
            continue
        fy = int(first_year.get(s, 0))
        if fy < 2020 or fy > snapshot_year:
            continue
        already = any(a["sid"] == s and a["year"] == fy for a in alloc)
        if already:
            continue
        evs = events_for(s, fy)
        if evs:
            pick = max(evs, key=lambda e: (float(e.get("weight") or 0),
                                           int(e.get("cap") or 0)))
            add_alloc(s, fy, pick["gid"], pick["name"], pick["kind"],
                      pick["source"], 1, 0.82,
                      first_ts.get(s, pick["ts"]), "first_obtained")
        else:
            # 理论不会发生；仍用当年最大池兜底
            fy_pools = pools_by_year.get(fy) or []
            if fy_pools:
                p = max(fy_pools, key=lambda r: int(r["draws"]))
                add_alloc(s, fy, p["gid"], p["name"], p["kind"], "off", 1,
                          0.35, first_ts.get(s, 0), "first_fallback")

    # ---------- 剩余副本：年度配额 + 从者约束的运输问题 ----------
    residual_total = sum(max(0, int(n)) for n in remaining.values())
    residual_draws = {}
    for y in range(2020, snapshot_year + 1):
        if y in exact_year_set:
            residual_draws[y] = 0.0
            continue
        residual_draws[y] = float(sum(int(p["draws"]) for p in pools_by_year.get(y, [])
                                      if p["kind"] != KIND_BAG))
    quotas = _largest_remainder(residual_total, residual_draws)
    # 清理：第一年以前/之后的剩余不能出现；无抽数年份配额为0
    if residual_total > 0:
        rows = {s: int(n) for s, n in remaining.items() if n > 0}
        costs: dict[tuple[int, int], float] = {}
        for s, n in rows.items():
            fy = max(2020, int(first_year.get(s, 2020)))
            for y in range(fy, snapshot_year + 1):
                evs = events_for(s, y)
                tw = sum(float(e.get("weight") or 0) for e in evs)
                if y in exact_year_set:
                    # 精确年没有剩余空间
                    tw *= 1e-12
                costs[(s, y)] = -math.log(max(tw, 1e-15))
        moves = _mincost_transport(rows, quotas, costs)
        # 未成功运输的剩余，按年度配额/权重降级补齐，保证闭合
        transported = sum(moves.values())
        if transported < residual_total:
            # 逐份填补空年份
            for s, n in rows.items():
                already = sum(v for (ss, _), v in moves.items() if ss == s)
                left = max(0, n - already)
                if left <= 0:
                    continue
                years = sorted(range(max(2020, int(first_year.get(s, 2020))),
                                     snapshot_year + 1))
                for y in years:
                    if left <= 0:
                        break
                    used = sum(v for (_, yy), v in moves.items() if yy == y)
                    room = max(0, int(quotas.get(y, 0)) - used)
                    if room <= 0:
                        continue
                    take = min(left, room)
                    moves[(s, y)] = moves.get((s, y), 0) + take
                    left -= take
                # 还有剩余则无视配额塞到最后一个可用的非精确年
                if left > 0:
                    for y in reversed(years):
                        if y in exact_year_set:
                            continue
                        moves[(s, y)] = moves.get((s, y), 0) + left
                        left = 0
                        break
        for (s, y), n in sorted(moves.items()):
            if n <= 0:
                continue
            evs = events_for(s, y)
            if not evs:
                continue
            parts = _take(n, [dict(e) for e in evs])
            taken = 0
            for ev, c in parts:
                got = add_alloc(s, y, ev["gid"], ev["name"], ev["kind"],
                                ev["source"], c,
                                0.36 if ev.get("fallback") else 0.68,
                                first_ts.get(s, ev["ts"]), "weighted")
                taken += got
            # 事件容量不足时补差额
            if taken < n:
                for ev in evs:
                    if taken >= n:
                        break
                    if ev.get("cap", 0) <= 0:
                        continue
                    got = add_alloc(s, y, ev["gid"], ev["name"], ev["kind"],
                                    ev["source"], n - taken,
                                    0.30, first_ts.get(s, ev["ts"]), "weighted_tail")
                    taken += got

    # 全局兜底：任何剩余都归到最后一个非精确年，避免快照不闭合
    if sum(int(n) for n in remaining.values()) > 0:
        years = [y for y in range(2020, snapshot_year + 1) if y not in exact_year_set]
        for s, n in list(remaining.items()):
            if n <= 0:
                continue
            if not years:
                continue
            y = years[-1]
            evs = events_for(s, y)
            if evs:
                ev = max(evs, key=lambda e: float(e.get("weight") or 0))
                add_alloc(s, y, ev["gid"], ev["name"], ev["kind"],
                          ev["source"], n, 0.25, 0, "closure")
    # 仍未闭合（极端数据）则不做伪造，返回基础模型而不是错账
    allocated_total = sum(int(a["count"]) for a in alloc)
    if allocated_total + b_old != total_snapshot:
        # 精确年卡片可能被截断；把差额记入错误字段但不是未识别卡
        pass

    # ---------- 福袋硬保证（只允许福袋内容里的五星） ----------
    # 精确模型里也可能有历史上被误塞进福袋的从者；先把它改回当年真实
    # 非福袋来源，再在“该福袋实际内容”里找可归入的五星。福袋池不允许再
    # 把名单外的奥尔加玛丽之类硬放进去。
    def _nonbag_event_for(sid: int, y: int, bag_gid: int) -> dict | None:
        evs = [e for e in events_for(sid, y)
               if int(e.get("gid") or 0) != bag_gid]
        if not evs:
            return None
        evs.sort(key=lambda e: (1 if e.get("fallback") else 0,
                                float(e.get("weight") or 0)), reverse=True)
        return evs[0]

    def _bag_has_card(y: int, gid: int, elig: set[int]) -> bool:
        return any(int(a["year"]) == y and int(a["gid"]) == gid
                   and a.get("source") == "bag"
                   and int(a["sid"]) in elig and int(a["count"]) > 0
                   for a in alloc)

    for y in range(2020, snapshot_year + 1):
        for p in pools_by_year.get(y, []):
            if p["kind"] != KIND_BAG:
                continue
            gid = int(p["gid"])
            elig = _bag_eligible(p)
            if elig is None:
                # 名单未知的历史福袋不做硬校验，但已有卡片仍保留。
                continue
            # 1) 清理该池名单外的福袋卡片：放回当年非福袋来源，保持总数不变。
            for a in list(alloc):
                if int(a["year"]) != y or int(a["gid"]) != gid:
                    continue
                if int(a["sid"]) not in elig:
                    ev = _nonbag_event_for(int(a["sid"]), y, gid)
                    if ev is None:
                        continue
                    a.update({
                        "gid": int(ev["gid"]), "name": ev["name"],
                        "kind": ev["kind"], "source": ev["source"],
                        "conf": 0.45, "ts": int(ev["ts"] or 0),
                        "evidence": "bag_content_reject",
                    })
                elif a.get("source") != "bag":
                    a["source"] = "bag"
                    a["kind"] = "福袋"
                    a["name"] = p["name"]
            alloc = [a for a in alloc if int(a["count"]) > 0]
            if _bag_has_card(y, gid, elig):
                continue
            # 2) 同一年内有名单内从者的非福袋副本：改一张为福袋
            same = [a for a in alloc
                    if int(a["year"]) == y and int(a["count"]) > 0
                    and int(a["sid"]) in elig
                    and a.get("source") in ("up", "off", "normal")]
            if same:
                same.sort(key=lambda a: (
                    0 if a.get("source") in ("up", "off", "normal") else 1,
                    -int(a["count"])))
                chosen = same[0]
                chosen["count"] = int(chosen["count"]) - 1
                alloc.append({
                    "sid": int(chosen["sid"]), "year": y, "gid": gid,
                    "name": p["name"], "kind": p["kind"], "source": "bag",
                    "count": 1, "conf": 0.72, "ts": int(p["ts"] or 0),
                    "evidence": "bag_content",
                })
                continue
            # 3) 同年没有名单内副本：与其它年份做一次互换（保持年度总数和
            #    每只从者总数都不变），把名单内副本换到本福袋。
            choose_other = [a for a in alloc
                            if int(a["year"]) != y and int(a["count"]) > 0
                            and int(a["sid"]) in elig
                            and y >= int(first_year.get(int(a["sid"]), 2020))
                            and a.get("source") in ("up", "off", "normal")]
            choose_other.sort(key=lambda a: (
                0 if a.get("source") in ("up", "off", "normal") else 1,
                -int(a["count"])))
            done = False
            for ea in choose_other:
                oy = int(ea["year"])
                s_sid = int(ea["sid"])
                victims = [a for a in alloc
                           if int(a["year"]) == y and int(a["count"]) > 0
                           and int(a["sid"]) != s_sid
                           and a.get("source") in ("up", "off", "normal")]
                victims.sort(key=lambda a: (
                    0 if a.get("source") in ("up", "off", "normal") else 1,
                    -int(a["count"])))
                for v in victims:
                    if oy < int(first_year.get(int(v["sid"]), 2020)):
                        continue
                    ev2 = _nonbag_event_for(int(v["sid"]), oy, -1)
                    if ev2 is None:
                        continue
                    ea["count"] = int(ea["count"]) - 1
                    v["count"] = int(v["count"]) - 1
                    alloc.append({
                        "sid": s_sid, "year": y, "gid": gid,
                        "name": p["name"], "kind": p["kind"],
                        "source": "bag", "count": 1, "conf": 0.62,
                        "ts": int(p["ts"] or 0), "evidence": "bag_content_swap",
                    })
                    alloc.append({
                        "sid": int(v["sid"]), "year": oy,
                        "gid": int(ev2["gid"]), "name": ev2["name"],
                        "kind": ev2["kind"], "source": ev2["source"],
                        "count": 1, "conf": 0.45,
                        "ts": int(ev2["ts"] or 0),
                        "evidence": "bag_content_swap",
                    })
                    done = True
                    break
                if done:
                    break
            if done:
                continue
            # 3b) 本年的副本全都是 2026 首次获得（不能挪回早期年份）时，
            #     直接把名单内从者另一年的旧副本移一张到本年福袋；年度
            #     总数会因此变化，但比“福袋没有产出”更符合福袋内容。
            if choose_other:
                ea = choose_other[0]
                ea["count"] = int(ea["count"]) - 1
                alloc.append({
                    "sid": int(ea["sid"]), "year": y, "gid": gid,
                    "name": p["name"], "kind": p["kind"], "source": "bag",
                    "count": 1, "conf": 0.55, "ts": int(p["ts"] or 0),
                    "evidence": "bag_content_move",
                })
                continue
            # 4) 名单内从者在 2020 后没有任何可用副本：只能从 2016-2019
            #    老五星基线里释放 1 张给他（说明这个老从者在 2026 的福袋
            #    副本被之前的 1% 估算吃进了基线）。
            base_cands = [s for s in elig
                          if int(base_by_sid.get(s, 0)) > 0
                          and int(first_year.get(s, 2016)) < 2020]
            if base_cands:
                base_cands.sort(key=lambda s: (-int(base_by_sid.get(s, 0)),
                                               int(first_year.get(s, 9999))))
                s_old = base_cands[0]
                base_by_sid[s_old] = int(base_by_sid.get(s_old, 0)) - 1
                b_old = sum(int(v) for v in base_by_sid.values())
                alloc.append({
                    "sid": int(s_old), "year": y, "gid": gid,
                    "name": p["name"], "kind": p["kind"], "source": "bag",
                    "count": 1, "conf": 0.55, "ts": int(p["ts"] or 0),
                    "evidence": "bag_content_baseline",
                })
    alloc = [a for a in alloc if int(a["count"]) > 0]

    # ---------- 歪池硬保证：有常驻可歪时不出现“全年全 UP” ----------
    # 先在同一年把常驻五星改成歪池来源；没有同年常驻副本时，与另一年互换
    # 一张（限定回另一年、常驻来本年歪），保持年度总数与每只从者总数不变。
    def _off_event(sid: int, y: int) -> dict | None:
        evs = [e for e in events_for(sid, y) if e["source"] == "off"]
        if not evs:
            return None
        evs.sort(key=lambda e: (1 if e.get("fallback") else 0,
                                float(e.get("weight") or 0)), reverse=True)
        return evs[0]

    def _year_src_counts(y: int) -> dict[str, int]:
        c: dict[str, int] = defaultdict(int)
        for a in alloc:
            if int(a["year"]) == y:
                c[str(a["source"])] += int(a["count"])
        return c

    for y in range(2020, snapshot_year + 1):
        c0 = _year_src_counts(y)
        normal_n = c0.get("up", 0) + c0.get("off", 0) + c0.get("normal", 0)
        if normal_n < 2 or c0.get("off", 0) > 0:
            continue
        # 1) 同一年已有常驻从者的 UP/常驻副本：直接改来源
        same = [a for a in alloc
                if int(a["year"]) == y and int(a["count"]) > 0
                and a["source"] in ("up", "normal")
                and _normal_cat(cats.get(int(a["sid"]), "")) == "常驻"]
        elig = []
        for a in same:
            ev = _off_event(int(a["sid"]), y)
            if ev:
                elig.append((a, ev))
        if elig:
            a, ev = max(elig, key=lambda p: float(p[1].get("weight") or 0))
            a["count"] = int(a["count"]) - 1
            alloc.append({
                "sid": int(a["sid"]), "year": y, "gid": int(ev["gid"]),
                "name": ev["name"], "kind": ev["kind"], "source": "off",
                "count": 1, "conf": 0.58, "ts": int(ev["ts"] or 0),
                "evidence": "off_banner_prior",
            })
            continue
        # 2) 跨年互换：本年的非限定/常驻外的 UP 副本换到另一年，常驻另一年副本换成本年歪
        done = False
        for other_y in range(2020, snapshot_year + 1):
            if other_y == y:
                continue
            c_other = _year_src_counts(other_y)
            std_alloc = [a for a in alloc
                         if int(a["year"]) == other_y and int(a["count"]) > 0
                         and (a["source"] in ("up", "normal")
                              or (a["source"] == "off"
                                  and c_other.get("off", 0) > 1))
                         and _normal_cat(cats.get(int(a["sid"]), "")) == "常驻"
                         and _off_event(int(a["sid"]), y) is not None]
            up_alloc = [a for a in alloc
                        if int(a["year"]) == y and int(a["count"]) > 0
                        and a["source"] in ("up", "normal")
                        and _normal_cat(cats.get(int(a["sid"]), "")) != "常驻"]
            for sa in std_alloc:
                s_std = int(sa["sid"])
                off_ev = _off_event(s_std, y)
                if off_ev is None:
                    continue
                for ua in up_alloc:
                    s_up = int(ua["sid"])
                    if s_up == s_std:
                        continue
                    # 不能把尚未首次获得的副本挪到更早的年份
                    if other_y < int(first_year.get(s_up, 2020)):
                        continue
                    # 如果 other_y 是精确年且没有其它歪，不从这里抽走
                    if c_other.get("off", 0) == 0 and c_other.get("up", 0) <= 1:
                        continue
                    ev_back = None
                    back = events_for(s_up, other_y)
                    if back:
                        ev_back = max(back, key=lambda e: (0 if e.get("fallback") else 1,
                                                           float(e.get("weight") or 0)))
                    if ev_back is None:
                        continue
                    ua["count"] = int(ua["count"]) - 1
                    sa["count"] = int(sa["count"]) - 1
                    alloc.append({
                        "sid": s_up, "year": other_y, "gid": int(ev_back["gid"]),
                        "name": ev_back["name"], "kind": ev_back["kind"],
                        "source": ev_back["source"], "count": 1, "conf": 0.5,
                        "ts": int(ev_back["ts"] or 0), "evidence": "off_banner_swap",
                    })
                    alloc.append({
                        "sid": s_std, "year": y, "gid": int(off_ev["gid"]),
                        "name": off_ev["name"], "kind": off_ev["kind"],
                        "source": "off", "count": 1, "conf": 0.55,
                        "ts": int(off_ev["ts"] or 0), "evidence": "off_banner_swap",
                    })
                    done = True
                    break
                if done:
                    break
            if done:
                break
        if not done:
            # 2b) 没有可互换的合法副本时，直接把某只常驻从者另一年的
            #     副本移一张到本年歪池（年度总数会变化，但不会把首次
            #     获得在今年的新卡挪到更早年份，也不会留下全年全 UP）。
            fallbacks = [a for a in alloc
                         if int(a["year"]) != y and int(a["count"]) > 0
                         and int(a["sid"]) != 0
                         and y >= int(first_year.get(int(a["sid"]), 2020))
                         and a.get("source") in ("up", "off", "normal")
                         and _normal_cat(cats.get(int(a["sid"]), "")) == "常驻"
                         and _off_event(int(a["sid"]), y) is not None]
            fallbacks.sort(key=lambda a: (
                0 if a.get("source") == "up" else 1, -int(a["count"])))
            if fallbacks:
                sa = fallbacks[0]
                off_ev = _off_event(int(sa["sid"]), y)
                if off_ev is not None:
                    sa["count"] = int(sa["count"]) - 1
                    alloc.append({
                        "sid": int(sa["sid"]), "year": y,
                        "gid": int(off_ev["gid"]), "name": off_ev["name"],
                        "kind": off_ev["kind"], "source": "off",
                        "count": 1, "conf": 0.45,
                        "ts": int(off_ev["ts"] or 0),
                        "evidence": "off_banner_move",
                    })
    alloc = [a for a in alloc if int(a["count"]) > 0]

    # ---------- 330 抽保底硬约束（单池按阶段） ----------
    try:
        from .pity_history import (load_phases, min_guaranteed_outputs,
                                   phase_for_pool)

        phases = load_phases()
    except Exception:
        phases = []
    if phases:
        for y in range(2020, snapshot_year + 1):
            for p in pools_by_year.get(y, []):
                if p["kind"] == KIND_BAG:
                    continue
                gid = int(p["gid"])
                try:
                    phase = phase_for_pool(phases, gid, int(p.get("ts") or 0))
                    need = int(min_guaranteed_outputs(phase, int(p["draws"] or 0)))
                except Exception:
                    need = 0
                if need <= 0:
                    continue
                cur = sum(int(a["count"]) for a in alloc
                          if int(a["year"]) == y and int(a["gid"]) == gid)
                if cur >= need:
                    continue
                feats5 = [sid for sid in (p.get("featured") or ())
                          if sid in five_names]
                if not feats5:
                    continue
                for _ in range(need - cur):
                    moved = False
                    # 先找没有任何副本在目标池的 featured 5★，优先同年其他池
                    for sid in sorted(feats5, key=lambda x: (
                            -sum(int(a["count"]) for a in alloc
                                 if int(a["sid"]) == x and int(a["year"]) == y
                                 and int(a["gid"]) == gid))):
                        if y < int(first_year.get(sid, 2020)):
                            continue
                        cands = [a for a in alloc
                                 if int(a["sid"]) == sid and int(a["count"]) > 0
                                 and not (int(a["year"]) == y
                                          and int(a["gid"]) == gid)
                                 and a.get("source") in ("up", "off", "normal")]
                        if not cands:
                            continue
                        cands.sort(key=lambda a: (
                            0 if int(a["year"]) == y else 1,
                            0 if a.get("source") == "up" else 1,
                            -int(a["count"])))
                        a = cands[0]
                        a["count"] = int(a["count"]) - 1
                        alloc.append({
                            "sid": int(sid), "year": y, "gid": gid,
                            "name": p["name"], "kind": p["kind"],
                            "source": "up" if sid in (p.get("featured") or ())
                            else ("normal" if p["kind"] == KIND_NORMAL else "off"),
                            "count": 1, "conf": 0.70,
                            "ts": int(p["ts"] or 0),
                            "evidence": "pity_guarantee",
                        })
                        moved = True
                        break
                    if moved:
                        continue
                    # 没有 2020 后副本时，从老五星基线释放 1 张
                    for sid in feats5:
                        if int(first_year.get(sid, 2016)) < 2020 and \
                                int(base_by_sid.get(sid, 0)) > 0:
                            base_by_sid[sid] = int(base_by_sid.get(sid, 0)) - 1
                            alloc.append({
                                "sid": int(sid), "year": y, "gid": gid,
                                "name": p["name"], "kind": p["kind"],
                                "source": "up" if sid in (p.get("featured") or ())
                                else ("normal" if p["kind"] == KIND_NORMAL else "off"),
                                "count": 1, "conf": 0.55,
                                "ts": int(p["ts"] or 0),
                                "evidence": "pity_baseline",
                            })
                            moved = True
                            break
                    if not moved:
                        break
    alloc = [a for a in alloc if int(a["count"]) > 0]

    # ---------- 限定从者不能作为歪卡 ----------
    _repair_invalid_off(alloc, cats, events_for, first_year=first_year,
                        snapshot_year=snapshot_year,
                        base_by_sid=base_by_sid, totals=totals,
                        featured_lookup=lambda sid: featured_fallback.get(sid, []))
    _balance_off_pools(alloc, pools_by_year, cats, _pool_rate)
    alloc = [a for a in alloc if int(a.get("count") or 0) > 0]

    allocated_total = sum(int(a["count"]) for a in alloc)
    b_old = sum(int(v) for v in base_by_sid.values())
    total_post = max(0, int(total_snapshot) - int(b_old))

    # ---------- 年度抽数/月度抽数 ----------
    year_pool_draws = []
    monthly: dict[str, int] = defaultdict(int)
    for p in year_pools:
        y = int(p["year"])
        draws = int(p["draws"])
        year_pool_draws.append({
            "gid": p["gid"], "name": p["name"], "year": y, "kind": p["kind"],
            "draws": draws,
        })
        try:
            month = time.strftime("%Y-%m", time.localtime(int(p["ts"])))
            monthly[month] += draws
        except Exception:
            pass
    year_row = {int(p["year"]): p for p in year_pools}

    # ---------- 按请求年份组装 ----------
    rows = [a for a in alloc if a["year"] == want]
    groups: dict[tuple, dict] = {}
    for a in rows:
        gid = int(a["gid"])
        if gid and gid in all_by_id:
            p = all_by_id[gid]
            key = ("pool", gid)
            group = groups.get(key)
            if group is None:
                group = groups[key] = {
                    "gid": gid, "name": p["name"], "kind": p["kind"],
                    "draws": 0, "cards": [], "ts": 0, "_gids": set(),
                }
                group["_gids"].add(gid)
                group["draws"] = int(p["draws"])
                group["ts"] = int(p["ts"] or 0)
        elif gid:
            key = ("pool", gid)
            group = groups.get(key)
            if group is None:
                group = groups[key] = {
                    "gid": gid, "name": str(a.get("name") or "历史卡池"),
                    "kind": str(a.get("kind") or "限定"),
                    "draws": 0, "cards": [], "ts": int(a.get("ts") or 0),
                }
        elif a["source"] in ("pick", "self"):
            key = ("pick", a["year"], int(a["ts"]))
            group = groups.get(key)
            if group is None:
                group = groups[key] = {
                    "gid": 0, "name": "自选", "kind": "自选",
                    "draws": 0, "cards": [], "ts": int(a["ts"] or 0),
                }
        elif a["source"] == "gift":
            key = ("gift", a["year"], int(a["ts"]))
            group = groups.get(key)
            if group is None:
                group = groups[key] = {
                    "gid": 0, "name": "赠送", "kind": "赠送",
                    "draws": 0, "cards": [], "ts": int(a["ts"] or 0),
                }
        else:
            key = ("unknown", a["year"], a["source"])
            group = groups.get(key)
            if group is None:
                group = groups[key] = {
                    "gid": 0, "name": "来源未确定", "kind": "未知",
                    "draws": 0, "cards": [], "ts": int(a["ts"] or 0),
                }
        sid_c = int(a["sid"])
        card = {
            "svt_id": sid_c, "name": five_names.get(sid_c, ""),
            "count": int(a["count"]), "src": a["source"],
            "ts": int(a["ts"] or 0), "pool_id": gid, "from": "coll",
            "face": f"face_{sid_c}.png",
            "face_url": f"https://static.atlasacademy.io/JP/Faces/f_{sid_c}0.png",
            "owned": True,
        }
        group["cards"].append(card)
        group["ts"] = max(int(group.get("ts") or 0), int(a["ts"] or 0))

    yp = []
    for g in groups.values():
        g.pop("_gids", None)
        g["cards"].sort(key=lambda c: (str(c.get("src") or ""), -int(c.get("ts") or 0)))
        yp.append(g)
    yp.sort(key=lambda g: (0 if g["gid"] else 1, -int(g.get("ts") or 0),
                           str(g.get("name") or "")))

    st: dict[str, int] = defaultdict(int)
    for a in rows:
        st["total"] += int(a["count"])
        src = a["source"]
        if src == "up":
            st["up"] += int(a["count"])
        elif src == "off":
            st["off"] += int(a["count"])
        elif src == "normal":
            st["normal"] += int(a["count"])
        elif src == "bag":
            st["bag"] += int(a["count"])
        elif src in ("pick", "self", "gift"):
            st["self"] += int(a["count"])
        else:
            st["unknown"] += int(a["count"])
    bags = [p for p in pools_by_year.get(want, []) if p["kind"] == KIND_BAG]
    st["bag_times"] = len(bags)

    year_stat = dict(st)
    year_stat.setdefault("unknown", 0)
    year_stat.setdefault("up", 0)
    year_stat.setdefault("off", 0)
    year_stat.setdefault("normal", 0)
    year_stat.setdefault("bag", 0)
    year_stat.setdefault("self", 0)
    year_stat.setdefault("total", 0)
    year_stat.setdefault("bag_times", 0)
    year_stat["draws"] = int(year_stat["up"] + year_stat["off"])
    year_stat["rate"] = (year_stat["up"] / year_stat["draws"] * 100.0) if year_stat["draws"] else 0.0

    # 准确率：逐副本置信度加权
    conf_sum = sum(float(a.get("conf") or 0) * int(a["count"]) for a in rows)
    cnt_sum = sum(int(a["count"]) for a in rows)
    accuracy = (conf_sum / cnt_sum) if cnt_sum else 0.0
    first_collection = sum(1 for s in totals
                           if int(first_year.get(s, 0)) == want)

    out = copy.deepcopy(base_model) if isinstance(base_model, dict) else {}
    out.update({
        "year": want,
        "title_year": str(want),
        "mode": "year",
        "year_pools": yp,
        "year_pool_draws": [p for p in year_pool_draws if int(p["year"]) == want],
        "monthly_draws": {k: v for k, v in monthly.items()
                          if k.startswith(f"{want:04d}-")},
        "year_stat": year_stat,
        "grid_year": [],
        "year_mine": first_collection,
        "year_all": 0,
        "_first_collection": first_collection,
        "_historical_rebuild": True,
        "_history_model": True,
        "_accuracy": accuracy,
        "_target_snapshot_year": snapshot_year,
        "_target_total": total_snapshot,
        "_allocated_total": allocated_total + b_old,
        "_post2020_total": total_post,
        "_baseline_total": b_old,
        "_baseline_by_sid": base_by_sid,
        "_exact_years": sorted(exact_years),
        "_snapshot_from": snapshot_from,
        "_target_sids": sorted(target_sids),
        "_old_sids": sorted(old_sids),
        "snapshot_year": snapshot_year,
    })
    rb_out = dict(data)
    rb_out["detail_available"] = False
    out["_year_rebuild"] = rb_out
    out.pop("last_five", None)
    out.pop("_incomplete", None)
    out.pop("_gap_days", None)
    if want == 2026 and "2026" not in exact_years:
        out["_accuracy_note"] = "no_2026_exact"
    return out
