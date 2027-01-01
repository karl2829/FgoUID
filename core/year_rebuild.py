# -*- coding: utf-8 -*-
"""年度历史重建（2020 → 接入时刻）。

首次接入时按「累计锚点 + 已确认记录 + 推定补足」生成一份独立的重建结果，
不写回 ``meta.snapshots``（那里只保存真实登录观测值），也不改写年度模型。

锚点：
* 用户入坑年份 ≥ 2020：所有五星都可以用接入时的累计获得数锚定；
* 用户入坑年份 < 2020：只有首次获得时间在 2020 年及之后的从者可以锚定；
* 无可靠首次时间或数据冲突的从者不强行锚定。

年度分配：
* 先统计模型 / 历史记录 / userSvt 中已确认的年度获得数；
* 锚定总数与已确认数的差额优先补到该从者作为五星 UP 的普通石抽池
  （按用户该池抽数最多、开池时间稳定排序），并标记 ``inferred``；
* 没有候选池的差额进入 ``unlocated``，不再硬塞到某个年份。
"""
from __future__ import annotations

import copy
import gzip
import hashlib
import json
import re
import time
from pathlib import Path

from . import atomic, game_year, store, userprofile
from .gacha_featured import load as load_featured
from .gacha_types import (
    KIND_BAG,
    KIND_FRIEND,
    KIND_NORMAL,
    KIND_SPECIAL,
    classify_pool,
    is_story_pool,
    source_for,
)

REBUILD_VERSION = 13
PERIOD_START = 2020
_START_RE = re.compile(r"^\s*(\d{4})")


def _root():
    return store.data_dir() / "year_rebuild"


def path_for(uid) -> Path:
    """按账号键定位重建结果侧车文件（与用户汇总档同目录树）。"""
    region, num = userprofile.split_account(uid)
    num = userprofile._safe_name(num)
    if region:
        return _root() / userprofile._safe_name(region) / f"{num}.json.gz"
    return _root() / f"{num}.json.gz"


def load(uid) -> dict | None:
    try:
        raw = path_for(uid).read_bytes()
        data = json.loads(gzip.decompress(raw))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def save(uid, data: dict) -> None:
    path = path_for(uid)
    path.parent.mkdir(parents=True, exist_ok=True)
    blob = gzip.compress(json.dumps(data, ensure_ascii=False,
                                    separators=(",", ":")).encode("utf-8"), 6)
    atomic.write_bytes(path, blob)


def gacha_data_version() -> str:
    """卡池表内容版本：id/名称/类型/时间/UP/可获得名单的稳定哈希。

    用于在 fgo-wiki 补数据或运行时 DB 更新后，让已生成的侧车自动重算。
    """
    try:
        from .db import _conn

        con = _conn()
        try:
            h = hashlib.sha1()
            for row in con.execute(
                    "SELECT id, name, COALESCE(gacha_type,''), COALESCE(started_at,0),"
                    " COALESCE(ended_at,0), COALESCE(featured,'[]'), COALESCE(available,'[]')"
                    " FROM gacha_names WHERE COALESCE(region,'CN')='CN' ORDER BY id"):
                h.update(repr(tuple(str(x) if x is not None else "" for x in row)).encode("utf-8"))
                h.update(b"\n")
            # 人工补录的 UP 名单也是卡池数据的一部分；改动后侧车自动重算。
            try:
                ov = (Path(__file__).resolve().parent.parent / "overrides"
                      / "gacha_featured.json")
                h.update(b"\nfeatured-overrides\n")
                h.update(ov.read_bytes())
            except OSError:
                pass
            return h.hexdigest()
        finally:
            con.close()
    except Exception:
        return ""


def _pick_events() -> list[dict]:
    """读取国服自选机会配置，用于给未定位副本标注候选来源。"""
    path = Path(__file__).resolve().parent.parent / "overrides" / "year_pick.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    out = []
    for key, val in (data or {}).items():
        if not str(key).isdigit() or not isinstance(val, dict):
            continue
        try:
            count = int(val.get("count") or 0)
        except (TypeError, ValueError):
            continue
        if count <= 0:
            continue
        eligible = {int(x) for x in (val.get("eligible") or []) if str(x).isdigit()}
        gifts = {int(x) for x in (val.get("gift_servants") or []) if str(x).isdigit()}
        out.append({
            "year": int(key),
            "campaign": str(val.get("campaign") or ""),
            "eligible": eligible,
            "gift_servants": gifts,
        })
    out.sort(key=lambda e: e["year"])
    return out


def year_pick_version() -> str:
    """自选规则配置版本：year_pick.json 内容变化后触发重建分类。"""
    path = Path(__file__).resolve().parent.parent / "overrides" / "year_pick.json"
    try:
        return hashlib.sha1(path.read_bytes()).hexdigest()
    except Exception:
        return ""


def repair_model_counts(model: dict, meta: dict,
                        starts: dict[int, int] | None = None) -> bool:
    """用年度末快照回正已有年度模型里被多记的年度计数（只减不增）。

    修复旧版历史年度模型把“生成时当前累计”写进首次获得年度的问题，
    同时缩减 ``grid_year`` 与 ``year_pools`` 内的数量并重算 ``year_stat``；
    不修改 ``meta.snapshots``。返回是否发生变化。
    """
    if not isinstance(model, dict) or not isinstance(meta, dict):
        return False
    try:
        year = int(model.get("year") or 0)
    except (TypeError, ValueError):
        return False
    if not year or model.get("mode") == "all":
        return False
    snaps = meta.get("snapshots") or {}
    if not isinstance(snaps, dict):
        return False
    snap_this = snaps.get(str(year)) or {}
    snap_prev = snaps.get(str(year - 1)) or {}
    if not isinstance(snap_this, dict) or not snap_this:
        return False
    if not isinstance(snap_prev, dict):
        snap_prev = {}
    try:
        year_start = game_year.year_start(year, starts)
    except Exception:
        return False
    usv = meta.get("usv_raw") or {}
    first_ts: dict[int, int] = {}
    if isinstance(usv, dict):
        for key, val in usv.items():
            try:
                if str(key).isdigit():
                    first_ts[int(key)] = int((val or {}).get("createdAt") or 0)
            except (TypeError, ValueError, AttributeError):
                continue

    targets: dict[int, int] = {}
    for key, val in snap_this.items():
        if not str(key).isdigit():
            continue
        sid = int(key)
        try:
            target_total = int(val or 0)
        except (TypeError, ValueError):
            continue
        prev = snap_prev.get(str(sid))
        base = int(prev) if prev is not None else 0
        if first_ts.get(sid, 0) and first_ts[sid] < year_start:
            base = max(base, 1)
        targets[sid] = max(target_total - max(base, 0), 0)

    changed = False

    def _reduce(rows: list, by_sid: dict[int, int]) -> None:
        nonlocal changed
        for sid, target in by_sid.items():
            group = [r for r in rows if isinstance(r, dict)
                     and int(r.get("svt_id") or 0) == sid]
            if not group:
                continue
            total = sum(max(int(r.get("count") or 1), 0) for r in group)
            excess = total - target
            if excess <= 0:
                continue
            for r in reversed(group):
                if excess <= 0:
                    break
                c = max(int(r.get("count") or 1), 0)
                take = min(c, excess)
                r["count"] = c - take
                excess -= take
            changed = True

    grid = model.get("grid_year")
    if isinstance(grid, list):
        _reduce(grid, targets)
        model["grid_year"] = [r for r in grid
                              if isinstance(r, dict) and int(r.get("count") or 0) > 0]
    pools = model.get("year_pools")
    if isinstance(pools, list):
        cards = []
        for p in pools:
            if isinstance(p, dict) and isinstance(p.get("cards"), list):
                cards.extend(p["cards"])
        _reduce(cards, targets)
        for p in pools:
            if isinstance(p, dict) and isinstance(p.get("cards"), list):
                p["cards"] = [c for c in p["cards"] if isinstance(c, dict)
                              and int(c.get("count") or 0) > 0]

    if changed:
        counts: dict[str, int] = {}
        for g in model.get("grid_year") or []:
            src = str(g.get("src") or "unknown")
            counts[src] = counts.get(src, 0) + int(g.get("count") or 1)
        st = dict(model.get("year_stat") or {})
        st["total"] = sum(counts.values())
        st["up"] = counts.get("up", 0)
        st["off"] = counts.get("off", 0)
        st["bag"] = counts.get("bag", 0)
        st["self"] = counts.get("self", 0) + counts.get("gift", 0) + counts.get("pick", 0)
        st["unknown"] = counts.get("unknown", 0)
        st["draws"] = st["up"] + st["off"]
        st["rate"] = (st["up"] / st["draws"] * 100) if st["draws"] else 0.0
        model["year_stat"] = st
    return changed


def needs_rebuild(uid, now: int | None = None,
                 gacha_version: str | None = None,
                 pick_version: str | None = None) -> bool:
    """是否需要/可以重新执行首次接入分析。"""
    data = load(uid)
    if not data or data.get("version") != REBUILD_VERSION:
        return True
    if data.get("status") != "done":
        return True
    try:
        end_year = int((data.get("period") or {}).get("end") or 0)
    except (TypeError, ValueError):
        return True
    if end_year != int(game_year.current_year(now)):
        return True
    current = gacha_data_version() if gacha_version is None else str(gacha_version)
    if str(data.get("source_gacha_version") or "") != current:
        return True
    current_pick = year_pick_version() if pick_version is None else str(pick_version)
    return str(data.get("source_year_pick_version") or "") != current_pick


def display_summary(data: dict | None, year=None) -> dict:
    """给年卡/时间轴用的展示口径：只读结构，不改变原始重建数据。"""
    if not isinstance(data, dict):
        return {}
    period = data.get("period") or {}
    totals = data.get("totals") or {}
    out = {
        "period_start": _int(period.get("start"), PERIOD_START),
        "period_end": _int(period.get("end")),
        "partial_end": bool(period.get("partial_end")),
        "confirmed": _int(totals.get("confirmed")),
        "inferred": _int(totals.get("inferred")),
        "unlocated": _int(totals.get("unlocated")),
        "unlocated_self_select": _int(totals.get("unlocated_self_select")),
        "unlocated_gift": _int(totals.get("unlocated_gift")),
        "unlocated_other": _int(totals.get("unlocated_other")),
        "anchored_servants": _int(totals.get("anchored_servants")),
        "unanchored_servants": _int(totals.get("unanchored_servants")),
        "year": None,
    }
    items = []
    for sid, row in (data.get("servants") or {}).items():
        if not isinstance(row, dict):
            continue
        n = _int(row.get("unlocated"))
        if n <= 0:
            continue
        try:
            svt_id = int(sid)
        except (TypeError, ValueError):
            svt_id = 0
        candidates = []
        for c in row.get("unlocated_candidates") or []:
            if not isinstance(c, dict):
                continue
            candidates.append({
                "year": _int(c.get("year")),
                "campaign": str(c.get("campaign") or ""),
            })
        candidates.sort(key=lambda x: (x["year"], x["campaign"]))
        items.append({
            "svt_id": svt_id,
            "name": str(row.get("name") or ""),
            "count": n,
            "reason": str(row.get("unlocated_reason") or ""),
            "candidates": candidates,
        })
    items.sort(key=lambda x: (-x["count"], x["name"], x["svt_id"]))
    out["unlocated_items"] = items
    out["detail_available"] = bool(data.get("detail_available"))
    bag_by_year = data.get("bag_unknown") or {}
    out["bag_unknown"] = sum(_int(v) for v in bag_by_year.values()) if isinstance(bag_by_year, dict) else 0
    out["gift_inferred"] = sum(
        _int(v) for sid, row in (data.get("servants") or {}).items()
        if isinstance(row, dict)
        and isinstance(row.get("assigned_pool"), dict)
        and str(row["assigned_pool"].get("kind") or "") == "gift"
        for v in (row.get("inferred") or {}).values())
    out["display_confirmed"] = out["confirmed"] + out["gift_inferred"]
    out["display_inferred"] = out["inferred"] - out["gift_inferred"] + out["bag_unknown"]
    if year is not None:
        row = (data.get("years") or {}).get(str(year))
        if isinstance(row, dict):
            out["year"] = {
                "year": int(year),
                "confirmed": _int(row.get("confirmed")),
                "inferred": _int(row.get("inferred")),
                "total": _int(row.get("total")),
                "bag_unknown": _int(row.get("bag_unknown")),
                "partial": bool(row.get("partial")),
            }
    return out


def year_breakdown(data: dict | None, year) -> dict:
    """按指定游戏年度整理重建明细，供无逐抽明细的年卡重排抽卡总结。"""
    if not isinstance(data, dict):
        return {}
    try:
        want = int(year)
    except (TypeError, ValueError):
        return {}
    yrow = (data.get("years") or {}).get(str(want)) or {}
    known_items = []
    inferred_items = []
    for sid, row in (data.get("servants") or {}).items():
        if not isinstance(row, dict):
            continue
        try:
            svt_id = int(sid)
        except (TypeError, ValueError):
            svt_id = 0
        name = str(row.get("name") or "")
        k = _int((row.get("known") or {}).get(str(want)))
        if k > 0:
            known_items.append({"svt_id": svt_id, "name": name, "count": k})
        n = _int((row.get("inferred") or {}).get(str(want)))
        if n > 0:
            pool = row.get("assigned_pool")
            pool_name = ""
            kind = ""
            if isinstance(pool, dict):
                kind = str(pool.get("kind") or "")
                if _int(pool.get("year")) == want:
                    pool_name = str(pool.get("name") or "").replace("\n", " ").strip()
            inferred_items.append({
                "svt_id": svt_id, "name": name, "count": n,
                "pool": pool_name, "kind": kind,
            })
    key = lambda x: (-x["count"], x["name"], x["svt_id"])
    known_items.sort(key=key)
    inferred_items.sort(key=key)
    unlocated = (display_summary(data).get("unlocated_items") or [])
    gift_items = [x for x in inferred_items if x.get("kind") == "gift"]
    normal_inferred = [x for x in inferred_items if x.get("kind") != "gift"]
    by_id = {}
    for x in known_items + gift_items:
        cur = by_id.setdefault(x["svt_id"], {"svt_id": x["svt_id"],
                                             "name": x["name"], "count": 0})
        cur["count"] += int(x["count"])
    confirmed_items = sorted(by_id.values(), key=key)
    bag_unknown = _int(yrow.get("bag_unknown"))
    return {
        "year": want,
        "confirmed": _int(yrow.get("confirmed")),
        "inferred": _int(yrow.get("inferred")),
        "total": _int(yrow.get("total")),
        "bag_unknown": bag_unknown,
        "partial": bool(yrow.get("partial")),
        "known_items": known_items,
        "confirmed_items": confirmed_items,
        "inferred_items": normal_inferred,
        "unlocated_items": unlocated,
        "unlocated": sum(int(x.get("count") or 0) for x in unlocated),
        "gift_inferred": sum(int(x.get("count") or 0) for x in gift_items),
        "display_confirmed": _int(yrow.get("confirmed")) + sum(int(x.get("count") or 0) for x in gift_items),
        "display_inferred": _int(yrow.get("inferred")) - sum(int(x.get("count") or 0) for x in gift_items) + bag_unknown,
        "display_total": _int(yrow.get("confirmed")) + _int(yrow.get("inferred")) + bag_unknown,
    }


def supplement_year_model(model: dict | None, data: dict | None) -> dict:
    """把重建额外副本补进年度模型的展示视图；不改 year_pools / 原始快照。"""
    if not isinstance(model, dict) or not isinstance(data, dict):
        return model
    try:
        year = int(model.get("year") or 0)
    except (TypeError, ValueError):
        return model
    items = [x for x in (data.get("supplement") or [])
             if isinstance(x, dict) and _int(x.get("year")) == year
             and _int(x.get("count")) > 0]
    if not items:
        return model
    out = copy.deepcopy(model)
    st = dict(out.get("year_stat") or {})
    for x in items:
        n = _int(x.get("count"))
        src = str(x.get("src") or "unknown")
        key = {"bag": "bag", "self": "self", "gift": "self",
               "pick": "self", "normal": "normal",
               "up": "up"}.get(src, "unknown")
        st["total"] = _int(st.get("total")) + n
        st[key] = _int(st.get(key)) + n
    out["year_stat"] = st
    gy = list(out.get("grid_year") or [])
    for x in items:
        month = str(x.get("month") or "")
        ts = _int(x.get("ts"))
        if not ts:
            try:
                yy, mm = int(month[:4]), int(month[5:7])
                ts = int(time.mktime((yy, mm, 1, 12, 0, 0, 0, 0, -1)))
            except (TypeError, ValueError, OverflowError):
                ts = 0
        gy.append({
            "svt_id": _int(x.get("svt_id")),
            "name": str(x.get("name") or "未定位"),
            "count": _int(x.get("count")),
            "ts": ts,
            "src": str(x.get("src") or "unknown"),
            "supplement": True,
        })
    out["grid_year"] = gy
    return out


def history_model(base_model: dict | None, data: dict | None,
                  year: int, meta: dict | None = None) -> dict:
    """按目标快照闭合地生成历史年度卡模型。

    目标集合：首次获得在 2020-2026 的五星；总账优先使用 2026 年度快照，
    没有 2026 快照（如 2027 新接入）则使用接入时的当前累计快照。
    年度重建侧车的 known 作为硬年份证据、assigned_pool/gift 作为候选先验；
    其余副本在 2020+ 候选卡池间按抽数与来源加权分配，不输出未识别占位。
    """
    if not isinstance(base_model, dict) or not isinstance(data, dict):
        return {}
    try:
        want = int(year)
    except (TypeError, ValueError):
        return {}
    if str(want) not in (data.get("years") or {}):
        return {}

    def _context():
        try:
            return _load_context()
        except Exception:
            return {}, [], {}

    five_names, pools, starts = _context()
    meta = meta if isinstance(meta, dict) else {}
    totals: dict[int, int] = {}
    snaps = meta.get("snapshots") or {}
    snapshot_year = 0
    snap26 = snaps.get("2026") if isinstance(snaps, dict) else None
    if isinstance(snap26, dict) and snap26:
        snapshot_year = 2026
        for k, v in snap26.items():
            try:
                totals[int(k)] = int(v or 0)
            except (TypeError, ValueError):
                continue
    else:
        coll = meta.get("coll_raw") or {}
        if isinstance(coll, dict):
            for k, v in coll.items():
                try:
                    totals[int(k)] = _total_count(v if isinstance(v, dict) else {})
                except (TypeError, ValueError):
                    continue
        try:
            snapshot_year = int(game_year.current_year(starts=starts or None))
        except Exception:
            snapshot_year = 0
        if snapshot_year <= 0:
            for k in snaps if isinstance(snaps, dict) else ():
                if str(k).isdigit():
                    snapshot_year = max(snapshot_year, int(k))
        if snapshot_year <= 0:
            snapshot_year = 2026

    first_ts: dict[int, int] = {}
    usv = meta.get("usv_raw") or {}
    if isinstance(usv, dict):
        for k, v in usv.items():
            try:
                sid = int(k)
                ts = int((v or {}).get("createdAt") or 0)
            except (TypeError, ValueError, AttributeError):
                continue
            if sid and ts:
                first_ts[sid] = ts
    for g in (base_model.get("grid") or []):
        try:
            sid, ts = int(g.get("svt_id") or 0), int(g.get("ts") or 0)
        except (TypeError, ValueError):
            continue
        if sid and ts and sid not in first_ts:
            first_ts[sid] = ts

    target: dict[int, int] = {}
    first_year_of: dict[int, int] = {}
    for sid, total in totals.items():
        if total <= 0:
            continue
        if five_names and sid not in five_names:
            continue
        ts = int(first_ts.get(sid) or 0)
        if not ts:
            continue
        try:
            fy = int(game_year.year_of(ts, starts or None) or 0)
        except Exception:
            fy = 0
        if 2020 <= fy <= 2026:
            target[sid] = int(total)
            first_year_of[sid] = fy
    if not target:
        return {}

    ymax = max([snapshot_year] + [int(x) for x in (2020, 2026, want)])
    try:
        year_start, _ = game_year.year_bounds(2020, starts or None)
    except Exception:
        year_start = 0

    nums = _gacha_nums(meta)
    pool_rows: list[dict] = []
    draws_by_year: dict[int, list[dict]] = {}
    monthly_by_year: dict[int, dict[str, int]] = {}
    pool_info: dict[int, dict] = {}
    for p in pools:
        if not isinstance(p, dict):
            continue
        try:
            gid = int(p.get("id") or 0)
            st = int(p.get("started_at") or 0)
        except (TypeError, ValueError):
            continue
        if not gid or not st:
            continue
        gtype = str(p.get("gacha_type") or "")
        if gtype == "friendPoint":
            continue
        draws = int(nums.get(gid) or 0)
        if draws <= 0:
            continue
        try:
            py = int(game_year.year_of(st, starts or None) or 0)
        except Exception:
            py = 0
        if not (2020 <= py <= ymax):
            continue
        name = str(p.get("name") or "").replace("\n", " ").strip() or f"#{gid}"
        feats = p.get("featured") or set()
        avail = p.get("available") or set()
        kind = classify_pool(gtype, name, feats, avail)
        if kind == KIND_FRIEND:
            continue
        row = {
            "gid": gid, "name": name, "kind": kind, "draws": draws,
            "ts": st, "year": py, "gtype": gtype,
            "featured": set(feats), "available": set(avail),
            "ended_at": int(p.get("ended_at") or 0),
        }
        pool_rows.append(row)
        pool_info[gid] = row
        draws_by_year.setdefault(py, []).append({
            "gid": gid, "name": name, "kind": kind, "draws": draws, "ts": st,
        })
        try:
            mo = game_year.month_key(st, starts or None)
        except Exception:
            mo = ""
        if mo:
            monthly_by_year.setdefault(py, {})[mo] = (
                monthly_by_year.setdefault(py, {}).get(mo, 0) + draws)

    # 以重建侧车作为证据：known 年数量作为硬约束，assigned_pool 作为池先验，
    # gift 作为独立赠送事件；其余不动。
    servants = data.get("servants") or {}
    gift_counts: dict[tuple[int, int], int] = {}
    for x in data.get("supplement") or []:
        if not isinstance(x, dict):
            continue
        try:
            sid = int(x.get("svt_id") or 0)
            yy = int(x.get("year") or 0)
            cnt = int(x.get("count") or 0)
        except (TypeError, ValueError):
            continue
        if sid and 2020 <= yy <= ymax and cnt > 0 and str(x.get("src") or "") == "gift":
            gift_counts[(sid, yy)] = gift_counts.get((sid, yy), 0) + cnt

    target_set = set(target)
    candidates: dict[int, dict[tuple[int, int, str], dict]] = {}
    fallback_events: dict[tuple[int, int], dict] = {}

    def _event(sid: int, row: dict, src: str, factor: float,
               prior: float = 1.0, cap: int = 0, cap_min: int = 0) -> dict:
        cap = max(int(cap or 0), int(cap_min or 0))
        if cap <= 0:
            cap = max(1, int(row.get("draws") or 1))
        return {
            "sid": sid, "year": int(row.get("year") or 0),
            "gid": int(row.get("gid") or 0), "name": str(row.get("name") or ""),
            "kind": str(row.get("kind") or "未知"), "source": src,
            "ts": int(row.get("ts") or 0), "cap": cap,
            "weight": max(1e-6, float(row.get("draws") or 1) * factor * prior),
            "taken": 0, "prior": prior > 1.0, "fallback": False,
        }

    def _fallback_pool_event(sid: int, yy: int) -> dict | None:
        """没有可验证候选池时，用当年实际抽过的池中最大抽数兜底（低置信度）。"""
        cand = [r for r in pool_rows if int(r["year"]) == int(yy)]
        if not cand:
            return None
        ts = int(first_ts.get(sid) or 0)
        if ts and int(yy) == int(first_year_of.get(sid) or 0):
            live = [r for r in cand
                    if int(r.get("ts") or 0) <= ts
                    and (not int(r.get("ended_at") or 0)
                         or int(r["ended_at"]) >= ts)]
            if live:
                cand = live
        row = max(cand, key=lambda r: (int(r.get("draws") or 0),
                                       int(r.get("ts") or 0)))
        kind = str(row.get("kind") or "")
        src = "normal" if kind == KIND_NORMAL else "off"
        ev = _event(sid, row, src, 0.01, 1.0, int(row.get("draws") or 1))
        ev["fallback"] = True
        return ev

    for sid in target:
        ts = first_ts.get(sid) or 0
        fy = first_year_of[sid]
        row_s = servants.get(str(sid)) if isinstance(servants, dict) else None
        ap = (row_s or {}).get("assigned_pool") if isinstance(row_s, dict) else None
        evs: dict[tuple[int, int, str], dict] = {}
        for row in pool_rows:
            if int(row["year"]) < fy or int(row["year"]) > ymax:
                continue
            ended = int(row.get("ended_at") or 0)
            if ts and ended and ended < ts:
                continue
            if sid not in row["featured"] and sid not in row["available"]:
                continue
            try:
                src = source_for(str(row["kind"]), row["featured"],
                                 row["available"], sid)
            except Exception:
                src = "unknown"
            if src == "unknown":
                continue
            factor = {"up": 1.0, "bag": 1.0, "off": 0.15,
                      "normal": 0.05}.get(src, 0.05)
            prior = 1.0
            if isinstance(ap, dict):
                try:
                    if int(ap.get("year") or 0) == int(row["year"]) and int(ap.get("gacha_id") or 0) == int(row["gid"]):
                        prior = 8.0
                except (TypeError, ValueError):
                    pass
            ev = _event(sid, row, src, factor, prior, int(row["draws"]))
            evs[(int(row["year"]), int(row["gid"]), src)] = ev
        # assigned_pool 即使不在当年池列表中，也作为候选事件并提高先验。
        if isinstance(ap, dict):
            try:
                ay = int(ap.get("year") or 0)
                agid = int(ap.get("gacha_id") or 0)
            except (TypeError, ValueError):
                ay, agid = 0, 0
            if ay and 2020 <= ay <= ymax and agid:
                kind = str(ap.get("kind") or "")
                src = "gift" if kind == "gift" else ("bag" if kind in ("bag", "bag_double") else "up")
                key = (ay, agid, src)
                if key not in evs:
                    row = pool_info.get(agid) or {
                        "gid": agid, "name": str(ap.get("name") or f"#{agid}"),
                        "kind": "福袋" if src == "bag" else ("赠送" if src == "gift" else "限定"),
                        "draws": int(ap.get("draws") or 1), "year": ay,
                        "ts": int(ap.get("started_at") or 0), "ended_at": 0,
                    }
                    evs[key] = _event(sid, row, src, 1.0, 12.0,
                                      int(ap.get("draws") or row.get("draws") or 1))
        # 赠送候选
        for yy in range(fy, ymax + 1):
            cnt = int(gift_counts.get((sid, yy)) or 0)
            if cnt <= 0:
                continue
            key = (yy, 0, "gift")
            if key in evs:
                continue
            evs[key] = {
                "sid": sid, "year": yy, "gid": 0, "name": "赠送",
                "kind": "赠送", "source": "gift", "ts": 0,
                "cap": max(cnt, 1), "weight": max(8.0, cnt * 8.0),
                "taken": 0, "prior": True,
            }
        if not evs:
            fb = _fallback_pool_event(sid, fy)
            if fb is not None:
                evs[(fy, fb["gid"], fb["source"])] = fb
            else:
                evs[(fy, 0, "unknown")] = {
                    "sid": sid, "year": fy, "gid": 0, "name": "来源未确定",
                    "kind": "未知", "source": "unknown", "ts": ts,
                    "cap": max(1, int(target[sid])), "weight": 1.0,
                    "taken": 0, "prior": False, "fallback": True,
                }
        candidates[sid] = evs

    def _take(n: int, evs: list[dict]) -> list[tuple[dict, int]]:
        """按权重把 n 张副本分配进事件，保持整数和容量上限。"""
        rem = int(n)
        out: list[tuple[dict, int]] = []
        while rem > 0:
            elig = [e for e in evs if e["taken"] < e["cap"] and e["weight"] > 0]
            if not elig:
                break
            tw = sum(float(e["weight"]) for e in elig) or float(len(elig))
            quotas = [(rem * float(e["weight"]) / tw, e) for e in elig]
            adds: dict[int, int] = {}
            used = 0
            for q, e in quotas:
                add = min(int(q), e["cap"] - e["taken"])
                if add > 0:
                    adds[id(e)] = add
                    used += add
            if used == 0:
                e = max(elig, key=lambda x: (float(x["weight"]),
                                             x["cap"] - x["taken"]))
                adds[id(e)] = 1
                used = 1
            else:
                left = rem - used
                if left > 0:
                    fracs = sorted(
                        ((q - int(q), e) for q, e in quotas),
                        key=lambda z: (-z[0], -float(z[1]["weight"]))
                    )
                    for _frac, e in fracs:
                        if left <= 0:
                            break
                        room = e["cap"] - e["taken"] - adds.get(id(e), 0)
                        if room > 0:
                            adds[id(e)] = adds.get(id(e), 0) + 1
                            left -= 1
                    used = sum(adds.values())
            if used <= 0:
                break
            for q, e in quotas:
                add = adds.get(id(e), 0)
                if add > 0:
                    e["taken"] += add
                    out.append((e, add))
            rem -= used
        return out

    def _event_confidence(ev: dict) -> float:
        if ev.get("fallback"):
            return 0.25
        src = str(ev.get("source") or "unknown")
        if ev.get("prior"):
            return 0.80
        if src == "gift":
            return 0.80
        if src == "bag":
            return 0.60
        if src in ("up", "off", "normal"):
            return 0.65
        return 0.25

    alloc_by_year: dict[int, list[dict]] = {}
    alloc_all: list[dict] = []

    def _record(sid: int, ev: dict, count: int, confidence: float,
                evidence: str) -> None:
        if count <= 0:
            return
        item = {
            "sid": int(sid), "year": int(ev.get("year") or 0),
            "gid": int(ev.get("gid") or 0), "name": str(ev.get("name") or ""),
            "kind": str(ev.get("kind") or "未知"), "source": str(ev.get("source") or "unknown"),
            "count": int(count), "confidence": float(confidence),
            "evidence": evidence, "ts": int(ev.get("ts") or 0),
        }
        alloc_by_year.setdefault(item["year"], []).append(item)
        alloc_all.append(item)

    for sid, total in target.items():
        total = int(total)
        fy = first_year_of[sid]
        row_s = servants.get(str(sid)) if isinstance(servants, dict) else None
        known = (row_s or {}).get("known") if isinstance(row_s, dict) else {}
        evs = candidates[sid]
        remaining = total
        # known 年份先按硬约束分配；数量不超过目标总数。
        for y_s, k_s in sorted((known or {}).items(),
                               key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else 0):
            try:
                yy, kk = int(y_s), int(k_s or 0)
            except (TypeError, ValueError):
                continue
            if kk <= 0 or yy < fy or yy < 2020 or yy > ymax:
                continue
            kk = min(kk, remaining)
            if kk <= 0:
                break
            yevs = [e for e in evs.values() if int(e["year"]) == yy]
            if not yevs:
                fb = _fallback_pool_event(sid, yy)
                if fb is not None:
                    yevs = [fb]
                    evs[(yy, fb["gid"], fb["source"])] = fb
                else:
                    yevs = [{
                        "sid": sid, "year": yy, "gid": 0, "name": "来源未确定",
                        "kind": "未知", "source": "unknown", "ts": first_ts.get(sid, 0),
                        "cap": max(1, kk), "weight": 1.0, "taken": 0,
                        "prior": False, "fallback": True,
                    }]
                    evs[(yy, 0, "unknown")] = yevs[0]
            parts = _take(kk, yevs)
            used = sum(c for _, c in parts)
            for ev, c in parts:
                _record(sid, ev, c, 0.55 if ev.get("fallback") else 0.95,
                        "known_year")
            remaining -= used
        # 第一张必须在首次获得年份；没有硬证据时强制一张。
        if remaining > 0 and not any(a["sid"] == sid and a["year"] == fy
                                     for a in alloc_all):
            fevs = [e for e in evs.values() if int(e["year"]) == fy]
            if not fevs:
                fb = _fallback_pool_event(sid, fy)
                if fb is not None:
                    evs[(fy, fb["gid"], fb["source"])] = fb
                    fevs = [fb]
                else:
                    ev = {
                        "sid": sid, "year": fy, "gid": 0, "name": "来源未确定",
                        "kind": "未知", "source": "unknown", "ts": first_ts.get(sid, 0),
                        "cap": max(1, total), "weight": 1.0, "taken": 0,
                        "prior": False, "fallback": True,
                    }
                    evs[(fy, 0, "unknown")] = ev
                    fevs = [ev]
            first_ev = None
            ts = first_ts.get(sid) or 0
            if ts:
                fit = [e for e in fevs if int(e.get("ts") or 0) and
                       int(e["ts"]) <= ts and
                       (not int(e.get("ts") or 0) or True)]
                if fit:
                    first_ev = max(fit, key=lambda e: (float(e["weight"]), -int(e["ts"] or 0)))
            if first_ev is None:
                first_ev = max(fevs, key=lambda e: float(e["weight"]))
            parts = _take(1, [first_ev])
            if not parts:
                ev = {
                    "sid": sid, "year": fy, "gid": 0, "name": "来源未确定",
                    "kind": "未知", "source": "unknown", "ts": ts,
                    "cap": max(1, total), "weight": 1.0, "taken": 0, "prior": False,
                }
                evs[(fy, 0, "unknown")] = ev
                parts = _take(1, [ev])
            for ev, c in parts:
                _record(sid, ev, c, 0.35 if ev.get("fallback") else 0.90,
                        "first_obtained")
                remaining -= c
        if remaining > 0:
            parts = _take(remaining, list(evs.values()))
            for ev, c in parts:
                _record(sid, ev, c, _event_confidence(ev), "weighted")
                remaining -= c
        if remaining > 0:
            fb = _fallback_pool_event(sid, fy)
            if fb is not None:
                fb["cap"] = max(int(fb.get("cap") or 1), remaining)
                ev = fb
            else:
                ev = {
                    "sid": sid, "year": fy, "gid": 0, "name": "来源未确定",
                    "kind": "未知", "source": "unknown", "ts": first_ts.get(sid, 0),
                    "cap": remaining, "weight": 1.0, "taken": 0,
                    "prior": False, "fallback": True,
                }
            evs[(ev["year"], int(ev.get("gid") or 0), ev["source"])] = ev
            parts = _take(remaining, [ev])
            for ev, c in parts:
                _record(sid, ev, c, 0.20, "fallback")
                remaining -= c

    # 兜底闭合：任何从者分配数与快照不等时，用未确定事件补齐（正常不应触发）。
    for sid, total in target.items():
        got = sum(int(a["count"]) for a in alloc_all if int(a["sid"]) == sid)
        diff = int(total) - got
        if diff > 0:
            ev = {"year": first_year_of.get(sid, 2020), "gid": 0,
                  "name": "来源未确定", "kind": "未知", "source": "unknown",
                  "ts": first_ts.get(sid, 0)}
            for _ in range(diff):
                _record(sid, ev, 1, 0.20, "fallback")
    if want < 2020 or want > ymax:
        return {}
    year_allocs = alloc_by_year.get(want) or []
    by_sid: dict[int, int] = {}
    for a in alloc_all:
        by_sid[int(a["sid"])] = by_sid.get(int(a["sid"]), 0) + int(a["count"])

    # 该年度池抽数（所有池，不只含五星的池）。
    ypd = list(draws_by_year.get(want) or [])
    ypd.sort(key=lambda x: (-int(x.get("ts") or 0), int(x.get("gid") or 0)))
    ypd_by_gid = {int(x["gid"]): x for x in ypd}
    monthly = dict(monthly_by_year.get(want) or {})

    groups: dict[str, dict] = {}
    for a in year_allocs:
        sid = int(a["sid"])
        gid = int(a["gid"])
        src = str(a["source"])
        if gid > 0:
            key = f"g:{gid}"
            info = pool_info.get(gid) or {}
            name = str(a.get("name") or info.get("name") or f"#{gid}")
            kind = str(a.get("kind") or info.get("kind") or "限定")
            draws = int((ypd_by_gid.get(gid) or {}).get("draws") or info.get("draws") or 0)
            ts = int(info.get("ts") or a.get("ts") or 0)
        elif src == "gift":
            key = "gift"
            name, kind, draws, ts = "赠送", "赠送", 0, int(a.get("ts") or 0)
        elif src == "bag":
            key = "bag_unknown"
            name, kind, draws, ts = "福袋未定位", "福袋", 0, int(a.get("ts") or 0)
        else:
            key = "unknown"
            name, kind, draws, ts = "来源未确定", "未知", 0, int(a.get("ts") or 0)
        ent = groups.get(key)
        if ent is None:
            ent = groups[key] = {
                "gid": gid, "name": name, "kind": kind, "draws": draws,
                "ts": ts, "cards": [],
            }
        ent["cards"].append({
            "svt_id": sid,
            "name": str(five_names.get(sid) or a.get("name") or sid),
            "count": int(a["count"]),
            "ts": int(a.get("ts") or 0),
            "pool_id": gid,
            "src": src,
            "from": "coll",
            "face": f"face_{sid}.png",
            "face_url": f"https://static.atlasacademy.io/JP/Faces/f_{sid}0.png",
            "owned": True,
        })
    year_pools = list(groups.values())
    year_pools.sort(key=lambda e: (-int(e.get("ts") or 0), -int(e.get("gid") or 0)))

    counts = {"up": 0, "off": 0, "normal": 0, "unknown": 0,
              "bag": 0, "gift": 0}
    total = 0
    conf_weighted = 0.0
    for a in year_allocs:
        c = int(a["count"])
        total += c
        src = str(a["source"])
        if src in counts:
            counts[src] += c
        else:
            counts["unknown"] += c
        conf_weighted += c * float(a["confidence"])
    accuracy = (conf_weighted / total) if total else 0.0
    bag_times = sum(1 for p in ypd if p.get("kind") == KIND_BAG)
    fc = 0
    for sid, fy in first_year_of.items():
        if int(fy) == want and int(target.get(sid) or 0) > 0:
            fc += 1

    out = copy.deepcopy(base_model)
    out["mode"] = "year"
    out["year"] = want
    out["title_year"] = str(want)
    out["grid_year"] = []
    out["year_pools"] = year_pools
    out["year_pool_draws"] = ypd
    out["monthly_draws"] = monthly
    out["year_stat"] = {
        "total": total,
        "up": counts["up"], "off": counts["off"], "normal": counts["normal"],
        "unknown": counts["unknown"], "bag": counts["bag"],
        "self": counts["gift"], "bag_times": bag_times,
    }
    out["year_mine"] = 0
    out["year_all"] = 0
    out["_first_collection"] = fc
    out["_historical_rebuild"] = True
    out["_history_model"] = True
    out["_accuracy"] = accuracy
    out["_target_snapshot_year"] = snapshot_year
    out["_target_total"] = sum(int(v) for v in target.values())
    out["_allocated_total"] = sum(int(a["count"]) for a in alloc_all)
    rb = dict(data)
    rb["detail_available"] = False
    out["_year_rebuild"] = rb
    out.pop("last_five", None)
    out.pop("_incomplete", None)
    out.pop("_gap_days", None)
    return out

def summary(uid) -> str:
    data = load(uid)
    if not data:
        return "年度重建：未生成"
    period = data.get("period") or {}
    totals = data.get("totals") or {}
    partial = "（当前年度 partial）" if period.get("partial_end") else ""
    return (
        f"年度重建：v{data.get('version', '?')} · "
        f"{period.get('start', PERIOD_START)}-{period.get('end', '?')}{partial} · "
        f"锚定 {int(totals.get('anchored_servants') or 0)} / "
        f"未锚定 {int(totals.get('unanchored_servants') or 0)} · "
        f"确认 {int(totals.get('confirmed') or 0)} / "
        f"推定 {int(totals.get('inferred') or 0)} / "
        f"未定位 {int(totals.get('unlocated') or 0)}"
        + (f"（自选候选 {int(totals.get('unlocated_self_select') or 0)} / "
           f"赠送 {int(totals.get('unlocated_gift') or 0)} / "
           f"其他 {int(totals.get('unlocated_other') or 0)}）"
           if int(totals.get("unlocated") or 0) else ""))


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _ids(value) -> set[int]:
    if isinstance(value, (set, list, tuple)):
        raw = value
    else:
        try:
            raw = json.loads(value or "[]")
        except (TypeError, ValueError):
            return set()
    if not isinstance(raw, (list, tuple, set)):
        return set()
    out = set()
    for x in raw:
        try:
            out.add(int(x))
        except (TypeError, ValueError):
            continue
    return out


def _total_count(row: dict | None) -> int:
    """与年度卡一致的获得数量口径：图鉴累计、持有数量、宝具等级取最大。"""
    if not isinstance(row, dict):
        return 0
    return max(
        _int(row.get("totalGetNum")),
        _int(row.get("getNum")),
        _int(row.get("treasureDeviceLv1")),
    )


def _start_year(model: dict) -> int:
    m = _START_RE.match(str((model or {}).get("start") or ""))
    if not m:
        return 0
    try:
        return int(m.group(1))
    except ValueError:
        return 0


def _load_context() -> tuple[dict[int, str], list[dict], dict[int, int]]:
    """读取五星名称、CN 卡池元数据和游戏年度起点。"""
    from .db import _conn

    five: dict[int, str] = {}
    pools: list[dict] = []
    con = _conn()
    try:
        for r in con.execute(
                "SELECT id, name_cn FROM servant_entities WHERE rarity=5"):
            try:
                five[int(r["id"])] = str(r["name_cn"] or "")
            except (TypeError, ValueError, KeyError):
                continue
        rows = con.execute(
            "SELECT id, name, gacha_type, started_at, ended_at, featured, available"
            " FROM gacha_names WHERE COALESCE(region,'CN')='CN'").fetchall()
        for r in rows:
            try:
                gid = int(r["id"])
            except (TypeError, ValueError):
                continue
            feats = _ids(r["featured"])
            avail = _ids(r["available"])
            pools.append({
                "id": gid,
                "name": str(r["name"] or ""),
                "gacha_type": str(r["gacha_type"] or ""),
                "started_at": _int(r["started_at"]),
                "ended_at": _int(r["ended_at"]),
                "featured": feats,
                "available": avail,
            })
    finally:
        con.close()
    try:
        for gid, sids in load_featured().items():
            for p in pools:
                if int(p["id"]) == int(gid):
                    p["featured"] = {int(x) for x in sids}
                    break
    except Exception:
        pass
    return five, pools, game_year.newyear_starts()


def _gacha_nums(meta: dict) -> dict[int, int]:
    sync = (meta or {}).get("sync") or {}
    out: dict[int, int] = {}
    for k, v in (sync.get("nums") or {}).items():
        try:
            gid, n = int(k), int(v or 0)
        except (TypeError, ValueError):
            continue
        if gid and n > 0:
            out[gid] = n
    for row in sync.get("gacha_raw") or []:
        if not isinstance(row, dict):
            continue
        try:
            gid = int(row.get("gachaId") or 0)
            n = int(row.get("num") or 0)
        except (TypeError, ValueError):
            continue
        if gid and n > 0:
            out.setdefault(gid, n)
    return out


def _raw_pool_times(meta: dict) -> dict[int, int]:
    out: dict[int, int] = {}
    for row in ((meta or {}).get("sync") or {}).get("gacha_raw") or []:
        if not isinstance(row, dict):
            continue
        try:
            gid = int(row.get("gachaId") or 0)
            ts = int(row.get("createdAt") or row.get("openedAt") or 0)
        except (TypeError, ValueError):
            continue
        if gid and ts > 0:
            out.setdefault(gid, ts)
    return out


def _row_fields(row) -> tuple[int, int, int]:
    """兼容逐抽字典行和压缩三元组，返回 (giftType, objectId, createdAt)。"""
    if isinstance(row, dict):
        return (_int(row.get("giftType")), _int(row.get("objectId")),
                _int(row.get("createdAt")))
    if isinstance(row, (list, tuple)) and len(row) >= 3:
        return _int(row[0]), _int(row[1]), _int(row[2])
    return 0, 0, 0


def build(meta: dict, model: dict, *, now: int | None = None,
          five_names: dict[int, str] | None = None,
          pools: list[dict] | None = None,
          starts: dict[int, int] | None = None,
          gacha_version: str | None = None,
          pick_version: str | None = None) -> dict:
    """生成可写入侧车的重建结果（不修改 meta / model）。"""
    meta = meta or {}
    model = model or {}
    if starts is None:
        starts = game_year.newyear_starts()
    if five_names is None or pools is None:
        _five, _pools, _starts = _load_context()
        five_names = _five if five_names is None else five_names
        pools = _pools if pools is None else pools
        if starts is None:
            starts = _starts
    five_names = {int(k): str(v) for k, v in (five_names or {}).items()}
    now = int(time.time() if now is None else now)
    end_year = int(game_year.current_year(now, starts) or 0)
    if end_year < PERIOD_START:
        end_year = PERIOD_START
    period_lo = int(game_year.year_start(PERIOD_START, starts))

    # 当前累计获得数：优先 coll_raw，缺失时退回当前/上一年快照或 grid。
    current_total: dict[int, int] = {}
    coll = meta.get("coll_raw") or {}
    if isinstance(coll, dict):
        for k, v in coll.items():
            try:
                sid = int(k)
            except (TypeError, ValueError):
                continue
            if sid not in five_names:
                continue
            n = _total_count(v if isinstance(v, dict) else {})
            if n > 0:
                current_total[sid] = n
    if not current_total:
        snaps = meta.get("snapshots") or {}
        snap = snaps.get(str(end_year)) if isinstance(snaps, dict) else None
        if not isinstance(snap, dict):
            snap = {}
        for k, v in snap.items():
            try:
                sid, n = int(k), int(v or 0)
            except (TypeError, ValueError):
                continue
            if n > 0 and sid in five_names:
                current_total[sid] = n
    if not current_total:
        for g in model.get("grid") or []:
            try:
                sid = int(g.get("svt_id") or 0)
                n = int(g.get("count") or g.get("np") or 0)
            except (TypeError, ValueError):
                continue
            if sid in five_names and n > 0:
                current_total[sid] = max(current_total.get(sid, 0), n)

    # 首次获得时间：使用 userSvt.createdAt；图鉴 createdAt 是首次遭遇时间，不能当获得时间。
    first_ts: dict[int, int] = {}
    for k, v in (meta.get("usv_raw") or {}).items():
        try:
            sid = int(k)
        except (TypeError, ValueError):
            continue
        if sid not in five_names:
            continue
        ts = _int((v or {}).get("createdAt"))
        if ts > 0:
            first_ts[sid] = ts
    for g in model.get("grid") or []:
        try:
            sid, ts = int(g.get("svt_id") or 0), int(g.get("ts") or 0)
        except (TypeError, ValueError):
            continue
        if sid in five_names and ts > 0 and sid not in first_ts:
            first_ts[sid] = ts

    # 已确认的年度获得数；赠送记录单独记下，用于处理赠送 5 宝的宝具数差额。
    known: dict[int, dict[int, int]] = {}
    gift_counts: dict[int, dict[int, int]] = {}

    def add_known(sid: int, year: int, n: int) -> None:
        if sid not in five_names or n <= 0:
            return
        if year < PERIOD_START or year > end_year:
            return
        known.setdefault(sid, {})
        known[sid][year] = known[sid].get(year, 0) + int(n)

    # 同一自然年内同步过的旧档，prev_model 可能和当前 model 同年度（都还是未跨年的
    # 上一年模型）；相同年度的 prev_model 与 model 是同一批记录，只取 model，避免重复计数。
    known_models = []
    prev = meta.get("prev_model")
    if isinstance(prev, dict):
        try:
            if int(prev.get("year") or 0) != int(model.get("year") or 0):
                known_models.append(prev)
        except (TypeError, ValueError):
            known_models.append(prev)
    known_models.append(model)
    gacha_created = {}
    for g in (((meta.get("sync") or {}).get("gacha_raw")) or []):
        if not isinstance(g, dict):
            continue
        try:
            gid = str(int(g.get("gachaId") or 0))
        except (TypeError, ValueError):
            continue
        ts = _int(g.get("createdAt"))
        if gid and ts:
            gacha_created[gid] = ts
    supplement = []
    supplement_seen = set()

    def add_supp(year: int, month: str, count: int, src: str,
                 svt_id: int = 0, name: str = "", ts: int = 0) -> None:
        if count <= 0 or year < PERIOD_START or year > end_year:
            return
        ts = int(ts or 0)
        key = (int(year), str(month or ""), str(src), int(svt_id or 0),
               str(name or ""), int(count), ts)
        if key in supplement_seen:
            return
        supplement_seen.add(key)
        supplement.append({
            "year": int(year), "month": str(month or f"{int(year)}-01"),
            "count": int(count), "src": str(src),
            "svt_id": int(svt_id or 0), "name": str(name or ""),
            "ts": ts,
        })

    # 精确年度模型（year_pools）里的具名卡，用于找出重建额外补入的「已知但不在
    # 年卡抽卡总结内」的副本（如剧情召唤），并记录赠送卡所在月份。
    exact_counts: dict[tuple[int, int], int] = {}
    gift_month: dict[tuple[int, int], str] = {}
    gift_ts: dict[tuple[int, int], int] = {}
    for m in known_models:
        if not isinstance(m, dict):
            continue
        try:
            myy = int(m.get("year") or 0)
        except (TypeError, ValueError):
            myy = 0
        for e in m.get("year_pools") or []:
            if not isinstance(e, dict):
                continue
            for c in e.get("cards") or []:
                if not isinstance(c, dict):
                    continue
                try:
                    sid = int(c.get("svt_id") or 0)
                except (TypeError, ValueError):
                    sid = 0
                n = max(1, _int(c.get("count") or 1))
                if sid:
                    exact_counts[(sid, myy)] = exact_counts.get((sid, myy), 0) + n
                ts = _int(c.get("ts"))
                if ts and (str(c.get("src") or "") == "gift"
                           or str(e.get("kind") or "") == "赠送"):
                    gift_month.setdefault((sid, myy), game_year.month_key(ts, starts))
                    gift_ts.setdefault((sid, myy), ts)
    # 历史福袋卡如果没带回 svt_id（超过逐抽保留期后很常见），它仍是已发生的
    # 5★；单独记在各年度，供展示为“推定（福袋未定位）”，不改写锚点账本。
    bag_unknown: dict[int, int] = {}
    bag_seen = set()
    for m in known_models:
        if not isinstance(m, dict):
            continue
        try:
            my = int(m.get("year") or 0)
        except (TypeError, ValueError):
            my = 0
        if my < PERIOD_START or my > end_year:
            continue
        for e in m.get("year_pools") or []:
            if not isinstance(e, dict) or str(e.get("kind") or "") != "福袋":
                continue
            for c in e.get("cards") or []:
                if not isinstance(c, dict):
                    continue
                try:
                    sid = int(c.get("svt_id") or 0)
                except (TypeError, ValueError):
                    sid = 0
                if sid and not c.get("unknown"):
                    continue
                key = (e.get("gid"), c.get("ts"), c.get("pool_id"), c.get("got"),
                       c.get("name"))
                if key in bag_seen:
                    continue
                bag_seen.add(key)
                _cnt = max(1, _int(c.get("count") or 1))
                bag_unknown[my] = bag_unknown.get(my, 0) + _cnt
                _raw = gacha_created.get(str(e.get("gid") or "")) or _int(c.get("ts") or e.get("ts"))
                _month = game_year.month_key(_raw, starts) if _raw else f"{my}-01"
                add_supp(my, _month, _cnt, "bag", 0, "福袋未定位", _raw or 0)
    for m in known_models:
        if not isinstance(m, dict):
            continue
        for g in m.get("grid_year") or []:
            try:
                sid = int(g.get("svt_id") or 0)
                ts = int(g.get("ts") or 0)
                n = max(1, int(g.get("count") or 1))
            except (TypeError, ValueError):
                continue
            year = int(game_year.year_of(ts, starts) or 0) if ts else 0
            add_known(sid, year, n)
            if str(g.get("src") or "") == "gift":
                gift_counts.setdefault(sid, {})
                gift_counts[sid][year] = gift_counts[sid].get(year, 0) + int(n)
                if ts:
                    gift_month.setdefault((sid, year), game_year.month_key(ts, starts))
                    gift_ts.setdefault((sid, year), ts)

    # 逐抽记录（保留窗口内）：按从者/年度计数，与模型计数取较大值，避免重复。
    hist_counts: dict[tuple[int, int], int] = {}
    hist_month: dict[tuple[int, int], str] = {}
    hist_ts: dict[tuple[int, int], int] = {}
    for rows in (((meta.get("sync") or {}).get("hist") or {}).values()):
        for row in rows or []:
            gift, sid, ts = _row_fields(row)
            if gift != 1 or sid not in five_names or ts <= 0:
                continue
            year = int(game_year.year_of(ts, starts) or 0)
            if PERIOD_START <= year <= end_year:
                hist_counts[(sid, year)] = hist_counts.get((sid, year), 0) + 1
                hist_month.setdefault((sid, year), game_year.month_key(ts, starts))
                hist_ts.setdefault((sid, year), ts)
    for (sid, year), n in hist_counts.items():
        known.setdefault(sid, {})
        known[sid][year] = max(known[sid].get(year, 0), int(n))

    # 当前持有副本的首次获得时间：作为缺少模型/逐抽记录时的一条确认记录。
    for sid, ts in first_ts.items():
        year = int(game_year.year_of(ts, starts) or 0)
        if PERIOD_START <= year <= end_year and not known.get(sid, {}).get(year):
            add_known(sid, year, 1)

    # 该从者作为五星 UP 的普通石抽池，按用户在该池的抽数从多到少排序。
    nums = _gacha_nums(meta)
    raw_times = _raw_pool_times(meta)
    bag_pools: list[tuple[int, int, str, int, int]] = []
    for p in pools or []:
        if not isinstance(p, dict) or str(p.get("gacha_type") or "") != "chargeStone":
            continue
        try:
            gid = int(p.get("id") or 0)
        except (TypeError, ValueError):
            continue
        draws = int(nums.get(gid) or 0)
        t = int(raw_times.get(gid) or 0)
        if not gid or draws <= 0 or not t:
            continue
        bag_pools.append((t, gid, str(p.get("name") or ""), draws, t))
    candidates: dict[int, list[tuple[int, int, int, dict]]] = {}
    for p in pools or []:
        if not isinstance(p, dict):
            continue
        try:
            gid = int(p.get("id") or 0)
        except (TypeError, ValueError):
            continue
        if not gid:
            continue
        name = str(p.get("name") or "")
        gtype = str(p.get("gacha_type") or "")
        feats = set(p.get("featured") or ())
        avail = set(p.get("available") or ())
        kind = classify_pool(gtype, name, feats, avail)
        if kind in (KIND_BAG, KIND_SPECIAL, KIND_FRIEND) or is_story_pool(name):
            continue
        draws = int(nums.get(gid) or 0)
        if draws <= 0:
            continue
        started = int(p.get("started_at") or 0) or int(raw_times.get(gid) or 0)
        year = int(game_year.year_of(started, starts) or 0) if started else 0
        if year < PERIOD_START or year > end_year:
            continue
        for sid in feats:
            try:
                sid = int(sid)
            except (TypeError, ValueError):
                continue
            if sid not in five_names:
                continue
            candidates.setdefault(sid, []).append(
                (-draws, started, gid, {
                    "gacha_id": gid,
                    "name": name,
                    "year": year,
                    "draws": draws,
                    "started_at": started,
                }))

    def _normalize_known_by_snapshots(sid: int, known_sid: dict[int, int]) -> dict[int, int]:
        """用年度末快照纠正模型里的历史年度重复计数。

        旧模型在“首次获得”分支用了生成时的当前累计，跨年后再获得副本时会把
        后续副本写进首次获得年度。只有在现有 known 超过锚点时才会调用；只缩减
        现有年度，不新增年份，也不修改 snapshots。
        """
        snaps = meta.get("snapshots") or {}
        if not isinstance(snaps, dict):
            return {}
        out = {int(y): int(n) for y, n in known_sid.items() if int(n) > 0}
        years = sorted({int(y) for y in out}
                       | {int(y) for y in snaps if str(y).isdigit()})
        cum_known = 0
        prev_snap = 0
        any_snap = False
        for y in years:
            raw = snaps.get(str(y))
            if not isinstance(raw, dict):
                cum_known += int(out.get(y, 0))
                continue
            raw_target = raw.get(str(sid))
            if raw_target is None:
                # 快照缺这只从者时不臆测，保留原年度记录；但仍把已知累计带下去。
                cum_known += int(out.get(y, 0))
                continue
            target = int(raw_target or 0)
            base = max(prev_snap, cum_known)
            gain = max(target - base, 0)
            if y in out:
                out[y] = min(int(out[y]), gain)
            cum_known += int(out.get(y, 0))
            prev_snap = target
            any_snap = True
        if not any_snap:
            return {}
        return {y: n for y, n in out.items() if n > 0}

    account_start_year = _start_year(model)
    account_anchor = account_start_year >= PERIOD_START
    sids = sorted(set(current_total) | set(known) | set(first_ts))
    servants: dict[str, dict] = {}
    years: dict[str, dict] = {
        str(y): {"confirmed": 0, "inferred": 0, "total": 0,
                 "partial": bool(y == end_year)}
        for y in range(PERIOD_START, end_year + 1)
    }
    anchored = unanchored = conflicts = 0
    anchor_total = confirmed_total = inferred_total = unlocated_total = 0
    unlocated_self_select = unlocated_gift = unlocated_other = 0
    unanchored_known = 0
    pick_events = _pick_events()

    def _bag_double_pool(sid: int, first: int, total: int,
                          known_sum: int) -> dict | None:
        """福袋双黄推定：同一 11 连同时给出两副本的严格证据组合。

        仅在 total=2、known=1、首次/更新同秒、且该秒唯一对应已抽的同秒
        chargeStone 福袋时启用；不凭「福袋必有五星」单独推断。
        """
        if total != 2 or known_sum != 1 or not first:
            return None
        usv = (meta.get("usv_raw") or {}).get(str(sid))
        if not isinstance(usv, dict):
            return None
        try:
            created = int(usv.get("createdAt") or 0)
            updated = int(usv.get("updatedAt") or 0)
        except (TypeError, ValueError):
            return None
        if created != first or updated != first:
            return None
        matches = [b for b in bag_pools if abs(b[0] - first) <= 1]
        if len(matches) != 1:
            return None
        t, gid, name, draws, started = matches[0]
        year = int(game_year.year_of(t, starts) or 0)
        if year < PERIOD_START or year > end_year:
            return None
        return {
            "gacha_id": gid,
            "name": name,
            "year": year,
            "draws": draws,
            "started_at": started,
            "kind": "bag_double",
        }

    for sid in sids:
        total = int(current_total.get(sid) or 0)
        first = int(first_ts.get(sid) or 0)
        if account_anchor:
            exact, basis = True, "account_start>=2020"
        elif first and first >= period_lo:
            exact, basis = True, "first_obtained>=2020"
        else:
            exact, basis = False, "unanchored"

        known_sid = {int(y): int(n) for y, n in (known.get(sid) or {}).items()
                     if int(n) > 0}
        known_sum = sum(known_sid.values())
        conflict = False
        if exact and total <= 0:
            exact, basis = False, "no_current_total"
        if exact and known_sum > total:
            normalized = _normalize_known_by_snapshots(sid, known_sid)
            if normalized and sum(normalized.values()) <= total:
                known_sid = normalized
                known_sum = sum(normalized.values())
            else:
                exact, basis = False, "conflict:known>anchor"
                conflict = True
        residual = max(total - known_sum, 0) if exact else 0
        inferred_sid: dict[int, int] = {}
        unlocated = 0
        assigned_pool = None
        if residual > 0:
            cands = sorted(candidates.get(sid) or [], key=lambda x: (x[0], x[1], x[2]))
            if cands:
                pick = cands[0]
                pool = dict(pick[3])
                ry = int(pool.get("year") or 0)
                if PERIOD_START <= ry <= end_year:
                    inferred_sid[ry] = residual
                    assigned_pool = pool
                else:
                    unlocated = residual
            else:
                gift = gift_counts.get(sid) or {}
                if gift and sum(gift.values()) == known_sum:
                    # 赠送的 5 宝从者：模型有时只记 1 条（getNum=1），但宝具等级
                    # /当前累计把 NP5 记为 5；没有其他来源时，差额仍是同一赠送年度。
                    gy = max(gift)
                    inferred_sid[gy] = residual
                    assigned_pool = {"kind": "gift", "name": "赠送", "year": gy}
                else:
                    # 活动固定赠送（如所罗门）：旧档里连 gift 行都没有时，仍可按
                    # year_pick 的 gift_servants 认回赠送年度；不猜普通抽卡池。
                    gift_years = sorted({int(e["year"]) for e in pick_events
                                         if int(sid) in (e.get("gift_servants") or set())})
                    if not gift and gift_years:
                        gy = gift_years[-1]
                        if PERIOD_START <= gy <= end_year:
                            inferred_sid[gy] = residual
                            assigned_pool = {"kind": "gift", "name": "赠送", "year": gy}
                        else:
                            unlocated = residual
                    else:
                        bag_double = _bag_double_pool(sid, first, total, known_sum)
                        if bag_double:
                            by = int(bag_double["year"])
                            inferred_sid[by] = residual
                            assigned_pool = bag_double
                        else:
                            unlocated = residual

        if residual > 0:
            if inferred_sid:
                for iy, inn in inferred_sid.items():
                    kind = str((assigned_pool or {}).get("kind") or "")
                    if kind == "gift":
                        gts = _int(gift_ts.get((sid, int(iy))))
                        month = (gift_month.get((sid, int(iy)))
                                 or (game_year.month_key(gts, starts) if gts
                                     else f"{int(iy)}-01"))
                        add_supp(int(iy), month, int(inn), "gift", sid,
                                 five_names.get(sid, ""), gts)
                    else:
                        started = _int((assigned_pool or {}).get("started_at"))
                        month = (game_year.month_key(started, starts) if started
                                 else f"{int(iy)}-01")
                        add_supp(int(iy), month, int(inn),
                                 "bag" if kind == "bag_double" else "up",
                                 sid, five_names.get(sid, ""), started)
        unlocated_candidates = []
        unlocated_reason = ""
        if unlocated > 0:
            unlocated_candidates = [
                {"year": e["year"], "campaign": e["campaign"]}
                for e in pick_events if int(sid) in (e.get("eligible") or set())
            ]
            if unlocated_candidates:
                unlocated_reason = "self_select_candidate"
                unlocated_self_select += unlocated
            elif any(int(sid) in (e.get("gift_servants") or set()) for e in pick_events):
                unlocated_reason = "gift"
                unlocated_gift += unlocated
            else:
                unlocated_reason = "other"
                unlocated_other += unlocated

        if exact:
            anchored += 1
            anchor_total += total
            confirmed_total += known_sum
            inferred_total += sum(inferred_sid.values())
            unlocated_total += unlocated
        else:
            unanchored += 1
            unanchored_known += known_sum
        if conflict:
            conflicts += 1

        for y, n in known_sid.items():
            if str(y) in years:
                years[str(y)]["confirmed"] += n
        for y, n in inferred_sid.items():
            if str(y) in years:
                years[str(y)]["inferred"] += n
        servants[str(sid)] = {
            "name": five_names.get(sid, ""),
            "current_total": total,
            "first_obtained": first,
            "anchor_total": total if exact else None,
            "anchor_exact": exact,
            "anchor_basis": basis,
            "known": {str(y): n for y, n in sorted(known_sid.items())},
            "inferred": {str(y): n for y, n in sorted(inferred_sid.items())},
            "unlocated": unlocated,
            "unlocated_reason": unlocated_reason,
            "unlocated_candidates": unlocated_candidates,
            "assigned_pool": assigned_pool,
        }

    for sid_s, row_s in servants.items():
        try:
            sid_i = int(sid_s)
        except (TypeError, ValueError):
            continue
        for y_s, n_s in (row_s.get("known") or {}).items():
            try:
                yy, nn = int(y_s), int(n_s)
            except (TypeError, ValueError):
                continue
            diff = nn - exact_counts.get((sid_i, yy), 0)
            if diff <= 0:
                continue
            hts = _int(hist_ts.get((sid_i, yy)))
            month = hist_month.get((sid_i, yy))
            if not month:
                fts = _int(row_s.get("first_obtained"))
                if fts and game_year.year_of(fts, starts) == yy:
                    month = game_year.month_key(fts, starts)
                    hts = hts or fts
            add_supp(yy, month or f"{yy}-01", diff, "normal", sid_i,
                     row_s.get("name") or "", hts)
    for y, n in bag_unknown.items():
        if str(y) in years:
            years[str(y)]["bag_unknown"] = int(n)
    for row in years.values():
        row.setdefault("bag_unknown", 0)
        row["total"] = int(row["confirmed"]) + int(row["inferred"])
    years_sum = sum(int(r["total"]) for r in years.values())
    reconciles = (conflicts == 0 and
                  confirmed_total + inferred_total + unlocated_total == anchor_total)
    _sync = meta.get("sync") or {}
    _hist = _sync.get("hist") or {}
    _hist_rows = sum(len(v or []) for v in _hist.values()) if isinstance(_hist, dict) else 0
    _range_rows = _int((_sync.get("hist_range") or {}).get("rows"))
    detail_available = bool(_hist_rows or _range_rows)
    return {
        "version": REBUILD_VERSION,
        "method": "year-rebuild-v1",
        "status": "done",
        "as_of": now,
        "source_sync_at": _int((meta.get("sync") or {}).get("at")),
        "source_gacha_version": str(gacha_version or ""),
        "source_year_pick_version": str(pick_version if pick_version is not None
                                        else year_pick_version()),
        "detail_available": detail_available,
        "period": {"start": PERIOD_START, "end": end_year, "partial_end": True},
        "account_start": str(model.get("start") or ""),
        "account_start_year": account_start_year,
        "bind_baseline": {
            "as_of": now,
            "year": end_year,
            "partial": True,
            "observed_total": {str(sid): n for sid, n in sorted(current_total.items())},
        },
        "years": years,
        "bag_unknown": {str(y): int(n) for y, n in sorted(bag_unknown.items())},
        "supplement": supplement,
        "servants": servants,
        "totals": {
            "anchored_servants": anchored,
            "unanchored_servants": unanchored,
            "anchor_total": anchor_total,
            "confirmed": confirmed_total,
            "inferred": inferred_total,
            "unlocated": unlocated_total,
            "unlocated_self_select": unlocated_self_select,
            "unlocated_gift": unlocated_gift,
            "unlocated_other": unlocated_other,
            "bag_unknown": sum(int(v) for v in bag_unknown.values()),
            "unanchored_known": unanchored_known,
            "years_sum": years_sum,
            "conflicts": conflicts,
            "reconciles": bool(reconciles),
        },
    }


def build_for_account(account, now: int | None = None) -> dict | None:
    """后台任务入口：读取当前汇总档，生成并保存重建侧车。"""
    meta = userprofile.load_meta(account) or {}
    model = userprofile.load(account) or {}
    if not meta or not model:
        return None
    version = gacha_data_version()
    pick_version = year_pick_version()
    data = build(meta, model, now=now, gacha_version=version,
                 pick_version=pick_version)
    old = load(account)
    if isinstance(old, dict) and old.get("bind_baseline"):
        data["bind_baseline"] = old["bind_baseline"]
    save(account, data)
    return data


def history_model(base_model: dict | None, data: dict | None,
                  year: int, meta: dict | None = None) -> dict:
    """委托给按 FGO 卡池规则构建的闭合历史模型。"""
    from .history_year import history_model as _history_model

    return _history_model(base_model, data, year, meta=meta)
