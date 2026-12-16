# -*- coding: utf-8 -*-
"""年终总结：把「年度记录」模型压成一张回顾卡所需的数据。

口径与「fgo抽卡记录」「fgo抽卡时间轴」保持一致：
  * 五星 = ``grid_year``（本年度获得的五星，含重复；常驻/剧情池不计）
  * 抽数 = ``monthly_draws`` 里属于本年度 12 个月的合计
    （12-30 及之后开池/获得的归到下一年 1 月，和记录卡的一致）
  * 出货率 = (五星 − 福袋五星 − 自选/赠送) ÷ (抽数 − 福袋抽数 + 福袋次数)
    （Chaldea 口径：福袋按 1 次召唤计，不按 11 抽）
  * 最欧 / 最非 = 本年度开过的卡池（含一个五星都没出的），按「五星 ÷ 抽数」比，
    至少 ``MIN_POOL_DRAWS`` 抽才参与，避免 1 抽出金的假欧
"""
from __future__ import annotations

from datetime import datetime

from .rating import rating as _rating, style as _rating_style

# 要比较「最欧 / 最非」的池，至少抽这么多才参与
MIN_POOL_DRAWS = 30

# 年终总结开放日：受 2026 年终章进度影响，从 12-15 推迟到 12-27。
# 如果后续继续延期，只改 OPEN_DAY（以及 release_notice 的文案）即可。
OPEN_MONTH = 12
OPEN_DAY = 27
CLOSE_MONTH = 1
CLOSE_DAY = 15

FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"


def window_year(now: datetime | None = None) -> int:
    """年终总结开放窗口：12-27 ~ 次年 1-15；返回要回顾的年份，未开放返回 0。"""
    now = now or datetime.now()
    if now.month == OPEN_MONTH and now.day >= OPEN_DAY:
        return now.year
    if now.month == CLOSE_MONTH and now.day <= CLOSE_DAY:
        return now.year - 1
    return 0


def release_notice(now: datetime | None = None) -> str:
    """开放前 / 窗口外的统一提示；12 月开放前说明终章进度导致的延期。"""
    now = now or datetime.now()
    if now.month == OPEN_MONTH and now.day < OPEN_DAY:
        return ("年终总结受终章进度影响，预计 12 月 27 日开放。\n"
                "开放后发 fgo年终总结 即可查看今年；往年可发 fgo年终总结 2025。\n"
                "期间可以先看：fgo抽卡记录 / fgo时间轴。")
    return (f"年终总结在 12 月 {OPEN_DAY} 日 ~ 次年 {CLOSE_MONTH} 月 {CLOSE_DAY} 日开放。\n"
            "想看往年可以直接发：fgo年终总结 2025")


def _month_key(ts: int) -> str:
    """时间戳 → 月度键；12-30 及之后归到下一年 1 月（新年卡池跨年）。"""
    if not ts:
        return ""
    dt = datetime.fromtimestamp(ts)
    if dt.month == 12 and dt.day >= 30:
        return f"{dt.year + 1}-01"
    return f"{dt.year}-{dt.month:02d}"


def _pool_rows(model: dict) -> list[dict]:
    """合并同名卡池（复刻会拆成多个 gachaId），算出每个池的抽数与五星数。"""
    five_by_gid: dict[int, int] = {}
    for g in model.get("grid_year") or []:
        try:
            gid = int(g.get("pool_id") or 0)
        except (TypeError, ValueError):
            continue
        if gid:
            five_by_gid[gid] = five_by_gid.get(gid, 0) + int(g.get("count") or 1)

    merged: dict[str, dict] = {}
    for p in model.get("year_pool_draws") or []:
        name = str(p.get("name") or "")
        ent = merged.get(name)
        if ent is None:
            ent = merged[name] = {
                "name": name, "kind": p.get("kind") or "限定",
                "draws": 0, "five": 0, "gids": set(),
            }
        ent["draws"] += int(p.get("draws") or 0)
        ent["five"] += five_by_gid.get(int(p.get("gid") or 0), 0)
        ent["gids"].add(int(p.get("gid") or 0))
    out = []
    for ent in merged.values():
        ent.pop("gids", None)
        if ent["draws"] <= 0:
            continue
        ent["rate"] = ent["five"] / ent["draws"] * 100
        out.append(ent)
    out.sort(key=lambda e: -e["draws"])
    return out


def build(model: dict) -> dict:
    """年度记录模型 → 年终总结模型；数据不够时返回空 dict。"""
    model = model or {}
    year = int(model.get("year") or 0)
    if not year:
        return {}

    gy = model.get("grid_year") or []
    five_total = sum(int(g.get("count") or 1) for g in gy)
    five_unique = len({g.get("svt_id") for g in gy})

    # 月度：抽数按卡池开池时间归月（12-30+ 归到次年 1 月）
    md = model.get("monthly_draws") or {}
    monthly_five: dict[str, int] = {}
    for g in gy:
        key = _month_key(int(g.get("ts") or 0))
        if key.startswith(f"{year}-"):
            monthly_five[key] = monthly_five.get(key, 0) + int(g.get("count") or 1)
    rows = []
    for mo in range(1, 13):
        key = f"{year}-{mo:02d}"
        rows.append({
            "month": key,
            "label": f"{mo}月",
            "draws": int(md.get(key) or 0),
            "five": int(monthly_five.get(key, 0)),
        })
    if not any(r["draws"] for r in rows) and not five_total:
        return {}

    pool_rows = _pool_rows(model)
    if not pool_rows:
        # 老的汇总档没有 year_pool_draws：退化成记录卡里的 year_pools（只有出过五星的池）
        pool_rows = [{"name": p.get("name") or "", "kind": p.get("kind") or "限定",
                      "draws": int(p.get("draws") or 0),
                      "five": sum(int(c.get("count") or 1) for c in (p.get("cards") or [])),
                      "rate": 0.0} for p in (model.get("year_pools") or [])
                     if int(p.get("draws") or 0) > 0]
        for p in pool_rows:
            p["rate"] = p["five"] / p["draws"] * 100
    draws = sum(r["draws"] for r in rows)
    bag_draws = sum(p["draws"] for p in pool_rows if p["kind"] == "福袋")
    st = model.get("year_stat") or {}
    bag_times = int(st.get("bag_times") or 0)
    bag_five = int(st.get("bag") or 0)
    self_n = int(st.get("self") or 0)
    unknown_n = int(st.get("unknown") or 0)

    # Chaldea 口径：分子分母各扣掉福袋次数；自选/赠送不算抽出来的
    pure_draws = max(draws - bag_draws + bag_times, 1)
    pure_five = max(five_total - bag_five - self_n, 1)
    rate = pure_five / pure_draws * 100
    tier, tier_desc, tier_color = _rating(rate)
    tier_style = _rating_style(rate)

    # 最欧 / 最非：不比较福袋（出率机制不同），≥ MIN_POOL_DRAWS 抽才参与
    # 常驻 / 剧情池的五星不计入年度记录（口径同记录卡），抽数也是全历史累计，
    # 放进来会把「最非」算歪；福袋出率机制不同，也不比
    pool_cmp = [p for p in pool_rows
                if p["kind"] not in ("福袋", "常驻") and p["draws"] >= MIN_POOL_DRAWS]
    best = max(pool_cmp, key=lambda p: (p["rate"], p["five"])) if pool_cmp else None
    worst = min(pool_cmp, key=lambda p: (p["rate"], -p["draws"])) if pool_cmp else None
    if best is not None and worst is not None and best is worst:
        worst = None

    # 五星墙：重复多的、早获得的排前面；头像名/地址在这里定死，不依赖记录卡的字段
    wall = []
    for g in sorted(gy, key=lambda g: (-int(g.get("count") or 1),
                                       int(g.get("ts") or 0)))[:30]:
        sid = int(g.get("svt_id") or 0)
        wall.append({
            "svt_id": sid, "name": g.get("name") or "",
            "count": int(g.get("count") or 1),
            "face": f"face_{sid}.png", "face_url": FACE.format(sid),
        })

    draw_rows = [r for r in rows if r["draws"]]
    best_draw = max(draw_rows, key=lambda r: r["draws"]) if draw_rows else None
    best_five = max(rows, key=lambda r: r["five"])
    today = datetime.now()
    if year == today.year:
        span = f"{year}-01-01 ~ {today.month} 月 {today.day} 日（至今）"
    elif year == today.year - 1:
        span = f"{year}-01-01 ~ {today.year - 1}-12-31（按新年卡池跨年）"
    else:
        span = f"{year}-01-01 ~ {year}-12-31（按新年卡池跨年）"
    return {
        "year": year,
        "title": f"{year} 年度总结",
        "span": span,
        "draws": draws,
        "bag_draws": bag_draws,
        "five": five_total,
        "unique": five_unique,
        "rate": rate,
        "avg": (pure_draws / pure_five) if pure_five else 0.0,
        "tier": tier,
        "tier_desc": tier_desc,
        "tier_color": tier_color,
        "tier_style": tier_style,
        "bag_times": bag_times,
        "bag_five": bag_five,
        "self_n": self_n,
        "unknown_n": unknown_n,
        "rows": rows,
        "max_draws": max([r["draws"] for r in rows] + [1]),
        "max_five": max([r["five"] for r in rows] + [1]),
        "draw_months": len(draw_rows),
        "avg_monthly": round(draws / len(draw_rows)) if draw_rows else 0,
        "best_draw_month": best_draw["label"] if best_draw else "",
        "best_draws": best_draw["draws"] if best_draw else 0,
        "best_five_month": best_five["label"] if best_five["five"] else "",
        "best_five_n": best_five["five"],
        "pools": len(pool_rows),
        "best_pool": best,
        "worst_pool": worst,
        "wall": wall,
        "year_mine": int(model.get("year_mine") or 0),
        "year_all": int(model.get("year_all") or 0),
        "wall_total": five_total,
        "wall_shown": len(wall),
    }


def text(model: dict) -> str:
    """不出图时的文字版。"""
    if not model:
        return ""
    lines = [f'{model["title"]}（{model["tier"]}）',
             f'今年抽卡 {model["draws"]:,} 抽，五星 {model["five"]} 个'
             f'（不重复 {model["unique"]} 位），出货率 {model["rate"]:.2f}%']
    for p, label in ((model.get("best_pool"), "最欧"), (model.get("worst_pool"), "最非")):
        if p:
            lines.append(f'{label}：{p["name"]}（{p["draws"]:,} 抽 {p["five"]} 个五星 '
                         f'{p["rate"]:.2f}%）')
    tail = f'福袋 {model["bag_times"]} 次（命中 {model["bag_five"]} 个'
    if model.get("unknown_n"):
        tail += f'，{model["unknown_n"]} 个未定位'
    tail += "）"
    if model.get("self_n"):
        tail += f'　自选 {model["self_n"]} 个'
    lines.append(tail)
    if model.get("year_all"):
        lines.append(f'今年新实装五星 {model["year_mine"]}/{model["year_all"]}')
    if model.get("best_draw_month"):
        lines.append(f'最活跃 {model["best_draw_month"]}（{model["best_draws"]:,} 抽）')
    return "\n".join(lines)
