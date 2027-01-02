"""历史概率重建的固定事实适配层。

只做「读取固定输入 → 事件表」，不负责分配，也不依赖年度配额。
真实数据库字段由调用方传入或由上层加载，本模块保持可单测。
"""
from __future__ import annotations

from collections import Counter

from .gacha_types import (KIND_BAG, KIND_LIMITED, KIND_NORMAL, KIND_SPECIAL,
                          classify_pool, is_story_pool)


def _normal_cat(value: object) -> str:
    text = str(value or "")
    return "常驻" if text in ("圣晶石常驻", "常驻") else text


def fixed_copies(meta: dict, five_names: dict[int, str]) -> dict[int, dict]:
    """当前五星仓库副本数与首次获得时间（最早 createdAt）。"""
    out: dict[int, dict] = {}
    meta = meta or {}
    coll = meta.get("coll_raw") or {}
    if not isinstance(coll, dict) or not coll:
        snaps = meta.get("snapshots") or {}
        if isinstance(snaps, dict) and snaps:
            if isinstance(snaps.get("2026"), dict) and snaps.get("2026"):
                coll = snaps["2026"]
            else:
                numeric = sorted((k for k in snaps if str(k).isdigit()),
                                 key=lambda k: int(k))
                if numeric:
                    coll = snaps.get(numeric[-1]) or {}
    usv = meta.get("usv_raw") or {}
    for sid_s, row in coll.items():
        try:
            sid = int(sid_s)
        except (TypeError, ValueError):
            continue
        if sid not in five_names:
            continue
        try:
            count = int(row.get("totalGetNum") or 0) if isinstance(row, dict) else int(row or 0)
        except (TypeError, ValueError):
            count = 0
        if count <= 0:
            continue
        first_ts = 0
        row_usv = usv.get(str(sid))
        if isinstance(row_usv, dict):
            try:
                first_ts = int(row_usv.get("createdAt") or 0)
            except (TypeError, ValueError):
                first_ts = 0
            # 活动赠送/临时加入可能只把 totalGetNum 记 1，但宝具等级已经是 NP5。
            # 最低副本数不得小于当前宝具等级，否则 NP5 赠送会被拆成未分配副本。
            try:
                count = max(count, int(row_usv.get("treasureDeviceLv1") or 0))
            except (TypeError, ValueError):
                pass
        out[sid] = {"count": count, "first_ts": first_ts}
    return out


def _normal_rates(pool: dict, five_names, categories) -> dict[int, float]:
    raw_feats = {int(s) for s in (pool.get("featured") or ())}
    raw_avail = {int(s) for s in (pool.get("available") or ())}
    feats = raw_feats & set(five_names)
    avail = raw_avail & set(five_names)
    # 池型用完整 featured/available（含 4★/3★）判断，再按五星名单计算概率。
    kind = classify_pool(str(pool.get("gacha_type") or ""),
                         str(pool.get("name") or ""), raw_feats, raw_avail)
    name = str(pool.get("name") or "")
    # FGO 5★总出货率为 1.0%：有 5★UP 时 UP(合计)0.8% + 歪0.2%；
    # 没有 5★UP 时全部 1.0% 按歪/可获得名单分摊。UP 每名按 0.8%/人数，
    # 双 UP 每人 0.4%，不是每人 0.8%。
    std5 = {s for s in five_names
            if _normal_cat(categories.get(s, "")) == "常驻"}
    story5 = {s for s in five_names
              if _normal_cat(categories.get(s, "")) in ("常驻", "剧情限定")}
    nfeat = len(feats)
    rates: dict[int, float] = {}
    if kind == KIND_LIMITED:
        if nfeat:
            for sid in feats:
                rates[sid] = 0.008 / nfeat
        off = (avail - feats) if avail else (std5 - feats)
        off_total = 0.002 if nfeat else 0.01
        if off:
            for sid in off:
                rates[sid] = off_total / len(off)
    elif kind == KIND_SPECIAL:
        # 特殊池没有独立 UP 名单；available 就是可获得的 5★ 集合。
        # 这些卡在展示口径上计 UP，但总概率仍是 1.0%。
        eligible = avail if avail else story5
        if eligible:
            for sid in eligible:
                rates[sid] = 0.01 / len(eligible)
    elif kind == KIND_NORMAL or is_story_pool(name):
        eligible = avail if avail else story5
        if eligible:
            for sid in eligible:
                rates[sid] = 0.01 / len(eligible)
    return rates


def _bag_rates(pool: dict, draws: int, five_names,
               copies: dict[int, dict] | None = None) -> dict[int, float]:
    eligible = {int(s) for s in (pool.get("featured") or ()) if int(s) in five_names}
    eligible |= {int(s) for s in (pool.get("available") or ()) if int(s) in five_names}
    if not eligible and copies:
        end = int(pool.get("closed_at") or pool.get("ended_at") or 0)
        eligible = {int(sid) for sid, row in copies.items()
                    if sid in five_names
                    and (not int((row or {}).get("first_ts") or 0)
                         or not end or int((row or {}).get("first_ts") or 0) <= end)}
    if not eligible or draws <= 0:
        return {}
    bags = max(1, int(draws) // 11)
    # 福袋每袋 1 个保底五星；按每抽折算到 eligible 上，供全局期望分配。
    per_pull = float(bags) / (float(draws) * len(eligible))
    return {sid: per_pull for sid in eligible}


def event_source(event: dict, sid: int, categories: dict[int, str]) -> str:
    """返回该池该从者的展示来源标签（up/off/normal/bag/unknown）。

    普通推荐池没有 5★ UP 时（例如 4★ 日替池）仍是已知名单，不能借
    ``unobserved_up`` 先验把抽到的 5★ 标成 UP；缺 UP 名单的旧池也一样，
    未确认来源保持 unknown，只有真正命中的 featured / 特殊池 available 才是 up。
    """
    sid = int(sid)
    kind = str(event.get("kind") or "")
    name = str(event.get("name") or "")
    feats = {int(x) for x in (event.get("featured") or ())}
    avail = {int(x) for x in (event.get("available") or ())}
    cat = _normal_cat(categories.get(sid, ""))
    if kind == KIND_BAG or "福袋" in name:
        return "bag"
    if kind == KIND_NORMAL or is_story_pool(name):
        return "normal"
    if kind == KIND_SPECIAL:
        # 特殊池仅 available 内算 UP，池外按歪；不是整池都 up。
        return "up" if sid in avail else "off"
    if kind == KIND_LIMITED and sid in feats:
        return "up"
    if kind == KIND_LIMITED:
        # 限定池可歪的只有常驻；限定/剧情 UP 外不冒充 UP，也尽量不标歪。
        if sid in avail:
            return "off"
        if cat == "常驻":
            return "off"
        return "unknown"
    if sid in feats or sid in avail:
        return "up"
    return "normal" if cat in ("常驻", "剧情限定") else "unknown"


def build_fact_events(pools: list[dict], draws: dict[int, int],
                      five_names: dict[int, str],
                      categories: dict[int, str], *,
                      copies: dict[int, dict] | None = None,
                      allow_unobserved_up: bool = False) -> dict:
    """把卡池元数据 + 抽数固定成事件表，并返回审计计数。"""
    events: list[dict] = []
    audit = Counter()
    for pool in pools or []:
        try:
            gid = int(pool.get("id") or 0)
        except (TypeError, ValueError):
            continue
        try:
            n = int((draws or {}).get(gid) or 0)
        except (TypeError, ValueError):
            n = 0
        if gid <= 0 or n <= 0:
            continue
        ptype = str(pool.get("gacha_type") or "")
        name = str(pool.get("name") or "")
        if gid == 101 or "新手教程" in name:
            # 新手教程池不是正式抽卡来源，且常驻开放；不能参与首获时间匹配。
            audit["tutorial_draws_excluded"] += n
            continue
        raw_feats = {int(s) for s in (pool.get("featured") or ())}
        raw_avail = {int(s) for s in (pool.get("available") or ())}
        feats = raw_feats & set(five_names)
        avail = raw_avail & set(five_names)
        kind = classify_pool(ptype, name, raw_feats, raw_avail)
        if kind == "友情":
            audit["friend_draws_excluded"] += n
            continue
        # 有 4★/3★ featured（如只有四星日替）也说明该池名单已拿到，不能当缺 5★ 名单。
        # 全部每日替换池已由 fgo-wiki 批量逐日表覆盖，空名单也是已知（如礼装池）。
        daily_covered = "每日替换" in name
        missing_up = (kind not in (KIND_NORMAL, "常驻")
                      and not is_story_pool(name)
                      and not raw_feats and not raw_avail and not daily_covered)
        if missing_up:
            audit["pools_missing_up_lists"] += 1
            audit["draws_missing_up_lists"] += n
        rate_pool = dict(pool)
        rate_pool["featured"] = set(feats)
        is_bag = "福袋" in name or kind == KIND_BAG
        if is_bag:
            rates = _bag_rates(rate_pool, n, five_names, copies)
            audit["bag_pools"] += 1
            audit["bag_draws"] += n
        else:
            rates = _normal_rates(rate_pool, five_names, categories)
            if missing_up and allow_unobserved_up and copies:
                end = int(pool.get("closed_at") or pool.get("ended_at") or 0)
                eligible = {int(sid) for sid, row in copies.items()
                            if sid in five_names
                            and (not int((row or {}).get("first_ts") or 0)
                                 or not end
                                 or int((row or {}).get("first_ts") or 0) <= end)}
                if eligible:
                    # 缺 UP 名单时的先验：不虚构官方 UP，按 1% 总五星在已有时点上
                    # 已可获得的持有从者上均匀铺开；审计会保留缺失标记。
                    rates = {sid: 0.01 / len(eligible) for sid in eligible}
                    audit["pools_unobserved_up_fallback"] += 1
                    audit["draws_unobserved_up_fallback"] += n
        if not rates:
            audit["pools_without_rates"] += 1
            continue
        start = int(pool.get("started_at") or 0)
        end = int(pool.get("ended_at") or 0)
        events.append({
            "gid": gid, "draws": n, "start": start, "end": end,
            "rates": rates, "kind": kind, "name": name,
            "featured": feats, "available": avail,
            "unobserved_up": bool(
                allow_unobserved_up and missing_up
                and bool(copies) and kind not in (KIND_NORMAL, "常驻")
                and not is_story_pool(name)),
            "max_cards": max(1, n // 11) if is_bag else n,
        })
        audit["events"] += 1
    return {"events": events, "audit": dict(audit)}
