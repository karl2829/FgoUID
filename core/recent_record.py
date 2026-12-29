# -*- coding: utf-8 -*-
"""我的最近抽卡记录：只统计有逐抽记录的卡池（精确数据）。

数据来自 ``meta.sync.hist``（每个卡池的逐抽行，见 ``hist_store``）：
- 抽数只数卡行（``giftType=1``），道具行（``giftType=2``，魔力棱镜等）不算；
- 五星从者的「花费抽数」= 距同池上一只五星从者的卡行数；
- 四星从者 / 五星礼装 / 四星礼装只统计、不计算花费；
- 最近明细 = 最近 9 个限定池 + 1 条合并的常驻/剧情池；
- 记录断档 / 池级缺口都显式标记，不把不完整数据当精确结果。
"""
from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

from . import db as _db
from . import player_identity
from . import gacha_featured as _gacha_featured
from . import game_year, hist_infer, hist_store
from .gacha_types import (KIND_BAG, KIND_FRIEND, KIND_LIMITED, KIND_SPECIAL,
                          classify_pool, source_for)
from .poolname import short as _short

DETAIL_SLOTS = 9
NORMAL_SLOTS = 1
FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"



GACHA_NAME_OVERRIDES = (Path(__file__).resolve().parent.parent
                         / "overrides" / "gacha_names_manual.json")
GACHA_FEATURED_OVERRIDES = (Path(__file__).resolve().parent.parent
                            / "overrides" / "gacha_featured.json")


def _apply_featured_overrides(gacha: dict[int, dict]) -> dict[int, dict]:
    """手工补录 UP 名单：与年度记录共用 ``overrides/gacha_featured.json``。"""
    for gid, feats in _gacha_featured.load(GACHA_FEATURED_OVERRIDES).items():
        info = gacha.get(gid)
        if info is not None:
            info["featured"] = set(feats)
    return gacha


def _gacha_overrides() -> dict[int, dict]:
    """卡池表未收录的 gachaId 人工补名（overrides/gacha_names_manual.json）。"""
    out: dict[int, dict] = {}
    try:
        data = json.loads(GACHA_NAME_OVERRIDES.read_text(encoding="utf-8"))
        for gid, info in (data or {}).items():
            if not isinstance(info, dict):
                continue
            out[int(gid)] = {
                "name": str(info.get("name") or "").strip(),
                "gtype": str(info.get("gtype") or "stone"),
                "started_at": int(info.get("started_at") or 0),
                "ended_at": int(info.get("ended_at") or 0),
                "featured": {int(x) for x in (info.get("featured") or [])
                             if str(x).isdigit()},
                "available": {int(x) for x in (info.get("available") or [])
                              if str(x).isdigit()},
            }
    except (OSError, ValueError, TypeError):
        pass
    return out


def _gacha_table() -> dict[int, dict]:
    out: dict[int, dict] = {}
    try:
        con = _db._conn()
        try:
            try:
                cursor = con.execute(
                    "SELECT id, name, gacha_type, started_at, ended_at, featured, available"
                    " FROM gacha_names WHERE COALESCE(region, 'CN') = 'CN'")
            except Exception:
                cursor = con.execute(
                    "SELECT id, name, gacha_type, started_at, ended_at, featured, '[]'"
                    " FROM gacha_names WHERE COALESCE(region, 'CN') = 'CN'")
            for r in cursor:
                try:
                    featured = {int(x) for x in (json.loads(r[5] or "[]") or [])}
                except (TypeError, ValueError):
                    featured = set()
                try:
                    available = {int(x) for x in (json.loads(r[6] or "[]") or [])}
                except (TypeError, ValueError):
                    available = set()
                out[int(r[0])] = {"name": str(r[1] or "").replace("\n", " ").strip(),
                                  "gtype": str(r[2] or ""),
                                  "started_at": int(r[3] or 0),
                                  "ended_at": int(r[4] or 0),
                                  "featured": featured,
                                  "available": available}
        finally:
            con.close()
    except Exception:
        return _apply_featured_overrides(_gacha_overrides())
    # 清掉占位日期（如 2030-07-30 的常驻/剧情池），避免被当成未来卡池排到最前
    now = int(time.time())
    for info in out.values():
        st, en = int(info.get("started_at") or 0), int(info.get("ended_at") or 0)
        if st > now + 30 * 86400 and abs(st - en) <= 86400:
            info["started_at"] = info["ended_at"] = 0
    out = _merge_gacha(out, _gacha_overrides())
    return _apply_featured_overrides(out)


def user_gacha_times(meta: dict) -> dict[int, int]:
    """从登录快照的 userGacha 取卡池时间（createdAt ≈ 卡池开放/记录建立时间）。"""
    out: dict[int, int] = {}
    sync = (meta or {}).get("sync") or {}
    for r in sync.get("gacha_raw") or []:
        try:
            gid = int(r.get("gachaId") or 0)
            ts = int(r.get("createdAt") or r.get("updatedAt") or 0)
        except (TypeError, ValueError):
            continue
        if gid and ts:
            out[gid] = ts
    return out


def _merge_gacha(base: dict, overrides: dict) -> dict:
    """字段级合并补录表：没写的字段（尤其 featured）保留 DB 值。"""
    for gid, info in overrides.items():
        cur = base.get(gid)
        if cur is None:
            base[gid] = info
            continue
        for key, val in info.items():
            if key in ("featured", "available") and not val:
                continue
            cur[key] = val
    return base


def gacha_table_for(meta: dict) -> dict[int, dict]:
    """卡池表 + 未收录 ID 用 userGacha.createdAt 兜底开池时间。"""
    gacha = _gacha_table()
    for gid, ts in user_gacha_times(meta).items():
        info = gacha.get(gid)
        if info is None:
            gacha[gid] = {"name": f"未收录卡池 #{gid}", "gtype": "stone",
                          "started_at": ts, "ended_at": 0, "featured": set(),
                          "available": set()}
        elif not int(info.get("started_at") or 0):
            info["started_at"] = ts
    return _apply_featured_overrides(gacha)


def _card_tables() -> tuple[dict[int, dict], dict[int, dict]]:
    svt: dict[int, dict] = {}
    ce: dict[int, dict] = {}
    try:
        con = _db._conn()
        try:
            for r in con.execute(
                    "SELECT id, name_cn, name_jp, rarity FROM servant_entities"):
                svt[int(r[0])] = {"name": str(r[1] or r[2] or ""),
                                  "rarity": int(r[3] or 0)}
            for r in con.execute(
                    "SELECT id, name, name_jp, rarity FROM craft_essences"):
                ce[int(r[0])] = {"name": str(r[1] or r[2] or ""),
                                 "rarity": int(r[3] or 0)}
        finally:
            con.close()
    except Exception:
        return {}, {}
    return svt, ce


def _kind(gtype: str, name: str, featured=None, available=None) -> str:
    return classify_pool(gtype, name, featured, available)


def _cards(rows: list) -> list[dict]:
    """按时间正序取卡行（giftType=1），保留同秒内的原始先后。"""
    out = []
    for idx, r in enumerate(rows or []):
        g, o, t = hist_store._row_key(r)
        if g != 1:
            continue
        out.append({"id": o, "ts": t, "idx": idx})
    out.sort(key=lambda x: (x["ts"], x["idx"]))
    return out


def _resolve(card: dict, svt: dict[int, dict], ce: dict[int, dict]) -> dict | None:
    oid = card["id"]
    if oid in svt:
        info = svt[oid]
        return {"kind": "servant", "id": oid, "name": info["name"],
                "rarity": info["rarity"]}
    if oid in ce:
        info = ce[oid]
        return {"kind": "ce", "id": oid, "name": info["name"],
                "rarity": info["rarity"]}
    return None


def _pool_stats(pid: str, rows: list, num: int, base: dict | None,
                ginfo: dict, svt: dict[int, dict], ce: dict[int, dict],
                coverage_start: int = 0) -> dict:
    """单个卡池的精确统计。"""
    cards = _cards(rows)
    cap = hist_store.pool_cap_state(rows, num, base)
    health = hist_store.pool_health(rows, num, base)
    partial = bool(base.get("partial")) if base else bool(health.get("partial"))
    incomplete = not health["complete"]
    if not health["has_base"]:
        # 池子开在记录起点之后却拿不满卡行 → 真缺口；否则只是记录起点晚于开池
        started = int(ginfo.get("started_at") or 0)
        if started and coverage_start and started >= coverage_start - 86400 \
                and num and len(cards) < num:
            incomplete = True
        else:
            incomplete = False
    five: list[dict] = []
    four: list[dict] = []
    four_rows: list[dict] = []
    face_items: list[dict] = []
    ce5: list[dict] = []
    ce4: list[dict] = []
    last_five = -1
    unresolved = 0
    for i, c in enumerate(cards):
        info = _resolve(c, svt, ce)
        if not info:
            unresolved += 1
            continue
        rarity = int(info.get("rarity") or 0)
        if info["kind"] == "servant" and rarity == 5:
            cost = i - last_five
            last_five = i
            item = {"name": info["name"], "id": info["id"], "type": "servant",
                    "ts": c["ts"], "idx": i,
                    "face": f"face_{info['id']}.png",
                    "face_url": FACE.format(info["id"]),
                    "cost": cost, "rarity": 5}
            five.append(item)
            face_items.append(item)
        elif info["kind"] == "servant" and rarity == 4:
            item = {"name": info["name"], "id": info["id"], "type": "servant",
                    "face": f"face_{info['id']}.png",
                    "face_url": FACE.format(info["id"]),
                    "cost": 0, "rarity": 4, "idx": i}
            four.append({"name": info["name"]})
            four_rows.append(item)
            face_items.append(item)
        elif info["kind"] == "ce" and rarity == 5:
            ce5.append({"name": info["name"], "id": info["id"], "type": "ce",
                        "face": f"face_{info['id']}.png",
                        "face_url": FACE.format(info["id"]),
                        "cost": 0, "rarity": 5, "idx": i})
            face_items.append({"name": info["name"], "id": info["id"], "type": "ce",
                               "face": f"face_{info['id']}.png",
                               "face_url": FACE.format(info["id"]),
                               "cost": 0, "rarity": 5})
        elif info["kind"] == "ce" and rarity == 4:
            ce4.append({"name": info["name"]})
            face_items.append({"name": info["name"], "id": info["id"], "type": "ce",
                               "face": f"face_{info['id']}.png",
                               "face_url": FACE.format(info["id"]),
                               "cost": 0, "rarity": 4})

    if cap["cap_hit"]:
        for f in five:
            f["cost_verified"] = True
        if five:
            five[0]["cost_verified"] = False

    # 明细分面：五星从者 / 五星礼装 / 四星从者，全部展示；
    # 每个都标「距上一个已展示获取」的抽数（第一只从池首算）。
    shown = [dict(x) for x in five]
    shown += [dict(x) for x in four_rows]
    shown += [dict(x) for x in ce5]
    shown.sort(key=lambda x: int(x.get("idx") or 0))
    prev = -1
    for x in shown:
        x["gap"] = int(x.get("idx") or 0) - prev
        prev = int(x.get("idx") or 0)
    if cap["cap_hit"] and shown:
        shown[0]["gap"] = 0
    drops = sorted(shown, key=lambda x: -int(x.get("idx") or 0))

    kind = _kind(ginfo.get("gtype", ""), ginfo.get("name", ""),
                 ginfo.get("featured"), ginfo.get("available"))
    draws = len(cards)
    last_ts = max((c["ts"] for c in cards), default=0)
    first_ts = min((c["ts"] for c in cards), default=0)
    return {
        "gid": pid,
        "num": num,
        "name": ginfo.get("name") or f"卡池 {pid}",
        "kind": kind,
        "started_at": int(ginfo.get("started_at") or 0),
        "last_ts": last_ts,
        "first_ts": first_ts,
        "draws": draws,
        "five": five,
        "four": _tally(four),
        "four_rows": four_rows,
        "drops": drops,
        # 掉落头像按获得时间倒序（最新的在前）；所有五星必须保留，
        # 不能被 12 个上限截掉（否则汇总 2 只、明细只看到 1 只）。
        "face_items": _face_cap(face_items, 12),
        "time": (time.strftime("%m-%d", time.localtime(last_ts)) if last_ts else ""),
        "ce5": _tally(ce5),
        "ce4": _tally(ce4),
        "incomplete": incomplete,
        "missing": int(health["missing"]),
        "partial": partial,
        "cap_hit": bool(cap["cap_hit"]),
        "near_cap": bool(cap["near_cap"]),
        "cap_missing": int(cap["missing"]) if cap["cap_hit"] else 0,
        "inferred_five": [],
        "unresolved": unresolved,
    }


def _face_cap(items: list[dict], cap: int) -> list[dict]:
    rev = items[::-1]
    fives = [f for f in rev if f.get("type") == "servant"
             and int(f.get("rarity") or 0) == 5]
    others = [f for f in rev if f not in fives]
    return (fives + others)[:max(cap, len(fives))]


def _tally(items: list[dict]) -> list[dict]:
    """按名称合并计数，出现多的排前面。"""
    cnt = Counter(x["name"] for x in items)
    order = {}
    for x in items:
        order.setdefault(x["name"], x["name"])
    return [{"name": n, "count": c} for n, c in
            sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))]


def _day_key(ts: int) -> tuple:
    try:
        lt = time.localtime(int(ts))
        return lt.tm_year, lt.tm_mon, lt.tm_mday
    except (TypeError, ValueError, OSError):
        return (0, 0, 0)


def _verify(stats: dict, cards: int, num: int, coverage_start: int) -> tuple[bool, str]:
    """是否「明确记录」：覆盖开池第一天 + 该池每一抽都能核实。

    - 开池时间未知 → 无法核实；
    - 开池日期早于记录起点 → 没覆盖开池第一天；
    - 卡行数 != userGacha.num → 有抽缺记录（含道具行已剔除）；
    - 池级基线对不上 → 有缺口。
    """
    started = int(stats.get("started_at") or 0)
    if not started:
        return False, "开池时间未知"
    if coverage_start and _day_key(started) < _day_key(coverage_start):
        return False, "未覆盖开池首日"
    if not num or cards != num:
        if stats.get("cap_hit"):
            return False, "官方单池履历约500条，已删除更早记录"
        return False, "记录有缺口"
    if stats.get("incomplete"):
        return False, "记录有缺口"
    return True, "已核实"


def cap_warnings(meta: dict) -> list[dict]:
    """当前档案中接近 / 已超过官方单池 500 条上限的卡池提醒。"""
    sync = (meta or {}).get("sync") or {}
    hist = sync.get("hist") or {}
    nums = sync.get("nums") or {}
    bases = sync.get("hist_base") or {}
    gacha = gacha_table_for(meta)
    out: list[dict] = []
    for pid, rows in hist.items():
        ginfo = gacha.get(int(pid)) or {}
        if str(ginfo.get("gtype") or "") == "friendPoint":
            continue
        try:
            num = int(nums.get(pid) or nums.get(int(pid)) or 0)
        except (TypeError, ValueError):
            num = 0
        last_ts = max((hist_store._row_ts(r) for r in rows or []), default=0)
        # 同步提醒只提示最近 30 天还有抽数的池，避免历史卡池长期刷屏
        if last_ts and last_ts < int(time.time()) - 30 * 86400:
            continue
        st = hist_store.pool_cap_state(rows, num, (bases or {}).get(pid))
        if not (st["cap_hit"] or st["near_cap"]):
            continue
        out.append({
            "gid": str(pid), "name": ginfo.get("name") or f"卡池 {pid}",
            "kind": "hit" if st["cap_hit"] else "near",
            "cards": st["cards"], "num": st["num"],
            "missing": st["missing"],
        })
    out.sort(key=lambda x: (0 if x["kind"] == "hit" else 1,
                            -int(x.get("missing") or 0),
                            -int(x.get("num") or 0)))
    return out


def cap_warning_text(meta: dict, limit: int = 3) -> str:
    """同步完成消息 / 卡片顶部使用的提醒文本。"""
    alerts = cap_warnings(meta)
    if not alerts:
        return ""
    lines: list[str] = []
    for a in alerts[:limit]:
        if a["kind"] == "hit":
            lines.append(
                f"⚠ {a['name']}：官方已删除最早 {a['missing']} 抽"
                f"（现存 {a['cards']}/{a['num']}），已保存部分保留，无法补回。")
        else:
            lines.append(
                f"⚠ {a['name']}：已 {a['num']} 抽，官方单池履历约 "
                f"{hist_store.OFFICIAL_CAP} 条上限；继续抽前先发 fgo刷新。")
    if len(alerts) > limit:
        lines.append(f"另有 {len(alerts) - limit} 个卡池接近/超过上限。")
    return "\n".join(lines)


def build(meta: dict, model: dict | None = None, uid: int | str | None = None,
          now: int | None = None) -> dict:
    """构造最近抽卡记录数据（只统计每一抽都能核实的卡池）。"""
    sync = (meta or {}).get("sync") or {}
    hist = sync.get("hist") or {}
    nums = sync.get("nums") or {}
    bases = sync.get("hist_base") or {}
    gaps = hist_store.visible_gaps(sync)
    incomplete = hist_store.is_incomplete(sync)
    gacha = gacha_table_for(meta)
    svt, ce = _card_tables()

    # 记录窗口（所有池）：先算，供「是否覆盖开池第一天」判断
    starts, ends = [], []
    for rows in hist.values():
        cards = _cards(rows)
        if cards:
            starts.append(cards[0]["ts"])
            ends.append(cards[-1]["ts"])
    coverage_start = min(starts) if starts else 0
    coverage_end = max(ends) if ends else 0

    all_stats: list[dict] = []
    for pid, rows in hist.items():
        ginfo = gacha.get(int(pid)) or {}
        num = int(nums.get(pid) or 0)
        stats = _pool_stats(pid, rows, num, bases.get(pid), ginfo, svt, ce,
                            coverage_start)
        if stats["kind"] == KIND_FRIEND:
            continue
        cards = stats["draws"]
        ok, reason = _verify(stats, cards, num, coverage_start)
        stats["verified"] = ok
        stats["reason"] = reason
        featured = ginfo.get("featured") or set()
        up_name = next((f["name"] for f in stats.get("five") or []
                        if int(f.get("id") or 0) in featured), "")
        stats["short"] = _short(stats["name"], up_name, int(pid))
        all_stats.append(stats)

    hist_infer.annotate(meta, all_stats, svt, model)
    verified = [p for p in all_stats if p["verified"]]
    # 有效统计起点 = 最早一个「覆盖开池首日且卡行==num」的卡池开池日。
    # 起点之前的卡池整体不计入（不算总抽、不算断档）。
    eff_start = min((int(p["started_at"] or 0) for p in verified), default=0)
    excluded: list[dict] = []
    before: list[dict] = []
    for st in all_stats:
        if st["verified"]:
            continue
        started = int(st.get("started_at") or 0)
        item = {"gid": st["gid"], "name": st["name"], "kind": st["kind"],
                "draws": st["draws"], "num": st["num"],
                "missing": max(0, int(st["num"] or 0) - int(st["draws"] or 0))}
        if not eff_start:
            item["reason"] = "暂无有效统计起点"
            before.append(item)
        elif not started or _day_key(started) < _day_key(eff_start):
            item["reason"] = "早于有效统计起点"
            before.append(item)
        else:
            item["reason"] = st["reason"]
            excluded.append(item)

    # 官方上限截断池：不并入精确统计，但单独保留展示（已知部分 + 缺失五星（图鉴/快照逆推））
    partial_pools: list[dict] = []
    for st in all_stats:
        if not st.get("cap_hit") or st["verified"]:
            continue
        partial_pools.append({
            "gid": st["gid"], "name": st["name"], "kind": st["kind"],
            "draws": int(st["draws"] or 0), "num": int(st["num"] or 0),
            "missing": max(0, int(st["num"] or 0) - int(st["draws"] or 0)),
            "started_at": int(st.get("started_at") or 0),
            "first_ts": int(st.get("first_ts") or 0),
            "last_ts": int(st.get("last_ts") or 0),
            "five": st.get("five") or [],
            "four": st.get("four") or [],
            "drops": st.get("drops") or [],
            "face_items": st.get("face_items") or [],
            "inferred_five": list(st.get("inferred_five") or []),
            "time": st.get("time") or "",
            "short": st.get("short") or "",
            "reason": st.get("reason") or "",
            "cap_hit": True,
            "partial": True,
        })
    partial_pools.sort(key=lambda p: -int(p.get("last_ts") or 0))

    # 统计周期：有效起点 ~ 统计范围内最后一条记录
    start = eff_start
    scope_ids = [p["gid"] for p in verified] + [x["gid"] for x in excluded]
    ends = [max((c["ts"] for c in _cards(hist.get(gid) or [])), default=0)
            for gid in scope_ids]
    ends = [t for t in ends if t]
    end = max(ends) if ends else 0

    draws = sum(p["draws"] for p in verified)
    five_n = sum(len(p["five"]) for p in verified)
    four_n = sum(x["count"] for p in verified for x in p["four"])
    ce5_n = sum(x["count"] for p in verified for x in p["ce5"])
    ce4_n = sum(x["count"] for p in verified for x in p["ce4"])
    bag_draws = sum(p["draws"] for p in verified if p["kind"] == KIND_BAG)
    bag_five = sum(len(p["five"]) for p in verified if p["kind"] == KIND_BAG)
    stone_draws = draws - bag_draws
    stone_five = five_n - bag_five
    rate = (stone_five / stone_draws * 100) if stone_draws else 0.0
    avg = (stone_draws / stone_five) if stone_five else 0.0

    # 最近明细：按最近抽卡时间，取前 9 个「有有效输出」的已核实卡池。
    # 有效输出 = 明细实际展示的 五星从者/五星礼装/四星从者；
    # 只有四星礼装、3★ 或道具的池不占名额（四星礼装已从明细移除）。
    def _has_output(p: dict) -> bool:
        return bool(p.get("drops"))

    output_pools = [p for p in verified if _has_output(p)]
    output_pools.sort(key=lambda p: -int(p["last_ts"] or 0))
    detail = output_pools[:DETAIL_SLOTS]
    more = len(output_pools) - len(detail)
    quiet = [p for p in verified if not _has_output(p)]

    # 对账口径：这些卡池在游戏端的累计抽数 = 核实 + 未核实记录 + 断档
    missing_gap = sum(max(0, int(x.get("num") or 0) - int(x.get("draws") or 0))
                      for x in excluded)
    unverified_draws = sum(int(x["draws"] or 0) for x in excluded)
    total_draws = draws + unverified_draws + missing_gap
    # 页面上不再单列「未核实」：断档 = 总抽 − 核实（含未核实记录 + 真缺口）
    gap_draws = total_draws - draws

    # 五星记录：按从者合并，数量 + 每次花费抽数（福袋只标福袋）
    five_map: dict[int, dict] = {}
    for p in verified:
        for f in p.get("five") or []:
            key = int(f.get("id") or 0)
            g = five_map.setdefault(key, {"name": f["name"], "face": f["face"],
                                          "face_url": f["face_url"],
                                          "count": 0, "costs": [], "bag": True,
                                          "last_ts": 0})
            g["count"] += 1
            g["costs"].append(int(f.get("cost") or 0))
            g["bag"] = g["bag"] and p["kind"] == KIND_BAG
            g["last_ts"] = max(int(g["last_ts"]), int(f.get("ts") or 0))
    five_grid = sorted(five_map.values(), key=lambda x: -x["last_ts"])
    for g in five_grid:
        g["cost_text"] = "福袋" if g["bag"] else "/".join(str(c) for c in g["costs"])
        g.pop("costs", None)
        g.pop("bag", None)

    # 抽卡总结：核实池的五星按卡池分组（短名 + UP/歪/福袋/常驻 + 抽数 + 日期）
    def _src(kind: str, ginfo: dict, sid: int) -> str:
        return source_for(kind, ginfo.get("featured") or set(),
                          ginfo.get("available") or set(), sid)

    sum_pools = []
    sum_stat = Counter()
    bag_times = 0
    bag_four = 0
    for p in verified:
        ginfo = gacha.get(int(p["gid"])) or {}
        if p["kind"] == KIND_BAG:
            bag_times += max(1, int(p["draws"] or 0) // 11)
            bag_four += sum(int(x.get("count") or 0) for x in p.get("four") or [])
        if not p.get("five"):
            continue
        cards: list[dict] = []
        for f in p["five"]:
            sid = int(f["id"])
            src = _src(p["kind"], ginfo, sid)
            sum_stat[src] += 1
            # 每抽到一只就一个头像，不做同角色合并
            cards.append({"svt_id": sid, "name": f["name"], "face": f["face"],
                          "face_url": f["face_url"], "src": src,
                          "cost": int(f.get("cost") or 0),
                          "ts": int(f.get("ts") or 0)})
        cards.sort(key=lambda c: -int(c["ts"] or 0))
        sum_pools.append({
            "gid": p["gid"], "kind": p["kind"],
            "name": p.get("short") or _short(p["name"], "", int(p["gid"]) or None),
            "full_name": p["name"],
            "draws": int(p["draws"] or 0),
            "ts": max((int(c["ts"] or 0) for c in cards), default=0),
            "cards": cards,
        })
    # 部分记录池也进入抽卡总结：已知五星只保留可核实的抽数，缺失五星标「记录缺失」且不显示抽数
    for p in partial_pools:
        ginfo = gacha.get(int(p["gid"])) or {}
        cards: list[dict] = []
        for f in p.get("five") or []:
            sid = int(f.get("id") or 0)
            src = _src(p["kind"], ginfo, sid)
            sum_stat[src] += 1
            cost_ok = bool(f.get("cost_verified", True))
            cards.append({"svt_id": sid, "name": f["name"], "face": f["face"],
                          "face_url": f["face_url"], "src": src,
                          "cost": int(f.get("cost") or 0) if cost_ok else 0,
                          "cost_verified": cost_ok, "inferred": False,
                          "record_missing": not cost_ok,
                          "ts": int(f.get("ts") or 0)})
        for x in p.get("inferred_five") or []:
            sid = int(x.get("id") or 0)
            if not sid:
                continue
            src = _src(p["kind"], ginfo, sid)
            sum_stat[src] += 1
            cards.append({"svt_id": sid, "name": x.get("name") or f"从者 {sid}",
                          "face": f"face_{sid}.png", "face_url": FACE.format(sid),
                          "src": src, "cost": 0, "cost_verified": False,
                          "inferred": True, "record_missing": True,
                          "ts": int(x.get("ts") or 0)})
        if not cards:
            continue
        cards.sort(key=lambda c: -int(c["ts"] or 0))
        sum_pools.append({
            "gid": p["gid"], "kind": p["kind"],
            "name": p.get("short") or _short(p["name"], "", int(p["gid"]) or None),
            "full_name": p["name"], "draws": int(p.get("num") or p.get("draws") or 0),
            "ts": max((int(c["ts"] or 0) for c in cards), default=0),
            "cards": cards, "partial": True,
        })
    sum_pools.sort(key=lambda e: -int(e["ts"] or 0))
    sum_stat["total"] = sum(len(e["cards"]) for e in sum_pools)
    _den = sum_stat["up"] + sum_stat["off"]
    sum_stat["up_rate"] = (sum_stat["up"] / _den * 100) if _den else 0.0

    from . import rating as _rating

    if draws == 0:
        tier, desc, color = ("暂无记录",
                             "统计范围内还没有可核实的抽卡。",
                             _rating.SPECIAL_COLORS["暂无记录"])
    elif stone_five == 0:
        tier, desc, color = ("人理待续",
                             "圣晶石池还没有五星从者，等下一次出金。",
                             _rating.SPECIAL_COLORS["人理待续"])
    else:
        tier, desc, color = _rating.rating(rate)
    rating_style = (f"color:{color}" if tier in _rating.SPECIAL_COLORS
                    else _rating.style(rate))
    m = model or {}
    push = m.get("push") or {}
    display_uid = str(uid or "").split(":")[-1]
    master_face, master_face_url = player_identity.push_face(m)
    master = {
        "name": str(m.get("name") or "未知御主"),
        "lv": int(m.get("lv") or 0),
        "uid": str(m.get("friend_code") or display_uid or ""),
        "push_name": str(push.get("name") or ""),
        "face": master_face,
        "face_url": master_face_url,
        "start": str(m.get("start") or "未知"),
        "login_days": int(m.get("login_days") or 0),
        "seq_days": int(m.get("seq_days") or 0),
    }
    missing_draws = sum(int(x["draws"] or 0) for x in excluded)
    excluded.sort(key=lambda x: -int(x["draws"] or 0))
    return {
        "uid": display_uid,
        "master": master,
        "has_hist": bool(hist),
        "incomplete": incomplete,
        "gaps": gaps,
        "coverage": {"start": start, "end": end,
                     "days": max(0, (end - start) // 86400) if start and end else 0,
                     "record_start": start, "record_end": end,
                     "hist_start": coverage_start, "hist_end": coverage_end},
        "summary": {"pools": len(verified), "draws": draws, "five": five_n,
                    "four": four_n, "ce5": ce5_n, "ce4": ce4_n,
                    "bag_draws": bag_draws, "bag_five": bag_five,
                    "stone_draws": stone_draws, "stone_five": stone_five,
                    "rate": rate, "avg": avg,
                    "total_draws": total_draws, "gap_draws": gap_draws,
                    "unverified_draws": unverified_draws,
                    "record_start": start, "record_end": end,
                    "verified_pools": len(verified),
                    "excluded_pools": len(excluded),
                    "before_pools": len(before),
                    "bag_times": bag_times, "bag_four": bag_four,
                    "excluded_draws": missing_draws},
        "rating": {"tier": tier, "desc": desc, "color": color, "style": rating_style},
        "five_grid": five_grid,
        "sum_pools": sum_pools,
        "sum_stat": {"total": int(sum_stat["total"]), "up": int(sum_stat["up"]),
                     "off": int(sum_stat["off"]), "bag": int(sum_stat["bag"]),
                     "normal": int(sum_stat["normal"]),
                     "unknown": int(sum_stat["unknown"]),
                     "up_rate": sum_stat["up_rate"]},
        "bag_times": bag_times, "bag_four": bag_four,
        "before": before,
        "partial_pools": partial_pools,
        "cap_note": cap_warning_text(meta),
        "pools": sorted(detail + [p for p in partial_pools
                                  if p.get("drops") or p.get("inferred_five")],
                        key=lambda p: -int(p.get("last_ts") or 0)),
        "more_limited": max(0, more),
        "quiet": {"pools": len(quiet),
                  "draws": sum(int(p["draws"] or 0) for p in quiet)},
        "excluded": excluded,
    }


def text(data: dict) -> str:
    """无图时的文字版。"""
    if not data.get("has_hist"):
        return ("最近抽卡记录\n"
                "暂无逐抽记录：游戏端只保留约 60 天，登录后会开始累积。")
    s = data["summary"]
    cov = data["coverage"]
    head = (f"最近抽卡记录（只统计可核实数据）\n"
            f"统计范围 {_day(cov['start'])} ~ {_day(cov['end'])}\n"
            f"核实 {s['pools']} 个卡池 / {s['draws']:,} 抽；"
            f"未纳入 {s['excluded_pools']} 个 / {s['excluded_draws']:,} 抽\n"
            f"五星从者 {s['five']} · 四星从者 {s['four']} · "
            f"五星礼装 {s['ce5']} · 四星礼装 {s['ce4']}\n"
            f"出货率 {s['rate']:.2f}% · 平均 {s['avg']:.1f} 抽/五星")
    if data.get("incomplete"):
        head += "\n⚠ 抽卡记录不完整，统计仅供参考"
    lines = [head]
    partial_ids = set()
    for p in data["pools"]:
        if p.get("cap_hit"):
            partial_ids.add(str(p.get("gid")))
            cnt = Counter(f.get("name") or "未知" for f in (p.get("five") or []))
            names = "、".join(f"{name}×{n}" for name, n in cnt.items()) or "无"
            inferred = p.get("inferred_five") or []
            five_total = len(p.get("five") or []) + sum(
                int(x.get("count") or 0) for x in inferred)
            lines.append(
                f"◐ {p['name']}　{p['num']} 抽　"
                f"五星 {five_total} · 四星 {sum(int(x.get('count') or 0) for x in p.get('four') or [])}"
                f"　已知五星 {names}")
            lines.append(
                f"　总记录{p['num']}条，因超过官方记录上限被删除"
                f"{p['missing']}条，当前记录{p['draws']}条。")
            lines.append("　因记录缺失，此卡池不参与当前卡片出货率统计。")
            if inferred:
                items = "、".join(
                    f"{x['name']}×{int(x.get('count') or 0)}"
                    for x in inferred)
                lines.append(f"　记录缺失五星：{items}")
            continue
        names = "、".join(
            f"{f['name']}" + (f"（花费 {f['cost']} 抽）"
                             if p["kind"] in (KIND_LIMITED, KIND_SPECIAL) else "")
            for f in p["five"][:3]) or "无五星"
        lines.append(f"· {p['name']}　{p['draws']} 抽（已核实）　{names}")
    for x in data.get("excluded") or []:
        if str(x.get("gid")) in partial_ids:
            continue
        lines.append(f"✗ {x['name']}　{x['draws']} 抽　{x['reason']}（未纳入）")
    return "\n".join(lines)


def _day(ts: int) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(int(ts))) if ts else "未知"


# ---------------------------------------------------------------- 年度聚合（落盘）
def year_of(ts: int, starts: dict[int, int] | None = None) -> int:
    """时间戳所属游戏年度；新年池开池后算下一年。"""
    return game_year.year_of(ts, starts)


def year_summary(meta: dict, year: int, now: int | None = None,
                 starts: dict[int, int] | None = None) -> dict:
    """把某一年窗口内的逐抽数据聚合成快照（供年记录/来年展示用）。

    窗口 = [新年{year} 开池, 新年{year+1} 开池)；无新年池记录回退 12-29 00:00。
    """
    sync = (meta or {}).get("sync") or {}
    hist = sync.get("hist") or {}
    gaps = hist_store.visible_gaps(sync)
    start, end = game_year.year_bounds(year, starts)
    gacha = _gacha_table()
    svt, ce = _card_tables()

    pools = []
    for pid, rows in hist.items():
        cards = [c for c in _cards(rows) if start <= c["ts"] < end]
        if not cards:
            continue
        yr_rows = [[1, c["id"], c["ts"]] for c in cards]
        ginfo = gacha.get(int(pid)) or {}
        stats = _pool_stats(pid, yr_rows, len(yr_rows), None, ginfo, svt, ce)
        if stats["kind"] == KIND_FRIEND:
            continue
        pools.append(stats)
    pools.sort(key=lambda p: -int(p["last_ts"] or 0))

    five_n = sum(len(p["five"]) for p in pools)
    four_n = sum(x["count"] for p in pools for x in p["four"])
    ce5_n = sum(x["count"] for p in pools for x in p["ce5"])
    ce4_n = sum(x["count"] for p in pools for x in p["ce4"])
    up_costs: dict[str, int] = {}
    for p in pools:
        if p["kind"] not in (KIND_LIMITED, KIND_SPECIAL):
            continue
        for f in p["five"]:
            up_costs.setdefault(f["name"], int(f.get("cost") or 0))
    complete = not any(g.get("from", 0) < end and g.get("to", 0) > start for g in gaps)
    return {
        "year": int(year),
        "complete": complete,
        "start": start,
        "end": end,
        "draws": sum(p["draws"] for p in pools),
        "five": five_n,
        "four": four_n,
        "ce5": ce5_n,
        "ce4": ce4_n,
        "pools": pools,
        "up_costs": up_costs,
        "at": int(now or time.time()),
    }
