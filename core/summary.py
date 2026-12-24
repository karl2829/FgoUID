# -*- coding: utf-8 -*-
"""年终总结：把年度模型压成「2026 年度档案」V5 单张长图所需的数据。

保留与「fgo抽卡记录」「fgo抽卡时间轴」一致的抽卡口径：
  * 五星 = ``grid_year``（本年度获得的五星，含重复；常驻/剧情池不计）
  * 抽数 = ``monthly_draws`` 里属于本年度 12 个月的合计
  * 出货率 = (五星 − 福袋五星 − 自选/赠送) ÷ (抽数 − 福袋抽数 + 福袋次数)
    （Chaldea 口径：福袋按 1 次召唤计，不按 11 抽）
  * 最欧 / 最非 = 本年度开过的卡池，按「五星 ÷ 抽数」比，≥ MIN_POOL_DRAWS 才参与

2026 V5 新增（详见 docs/modules/summary.md §5.5、docs/DATA-RULES.md §2.7）：
  * 旅程年份：2016 开服为第 1 年；全勤登录天数只在本年度全勤时显示，非全勤隐藏
  * 战历：model["battles"] 里同步落盘的冠位戴冠战 9 职阶 + 终章击退战 8 职阶
  * AP ↔ 黄金果实：ceil(合计 AP ÷ 当前 AP 上限)，仅为等效参考
  * XP 画像：按年度非福袋/非常驻池的 5★ UP 投入归因；4★ 全年明细缺口必须标注
"""
from __future__ import annotations

import json
import math
from collections import Counter
from datetime import datetime

from .rating import rating as _rating, style as _rating_style

# 要比较「最欧 / 最非」的池，至少抽这么多才参与
MIN_POOL_DRAWS = 30

# 年终总结开放日：默认 12-27 ~ 次年 1-15。
# 2026 年按维护者安排提前到 12-24 开放用于实机验证（仅该年，其他年份仍 12-27）。
OPEN_MONTH = 12
OPEN_DAY = 27
EARLY_OPEN_DAY = {2026: 24}
CLOSE_MONTH = 1
CLOSE_DAY = 15

FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"

# 国服开服年份；「陪伴第几年」按开服为第 1 年（2026 = 第 11 年）
FGO_START_YEAR = 2016

# XP 画像：职阶中文 + 特质标签（只取对审美画像有辨识度的词，忽略人型/被EA特攻等通用词）
XP_CLASS_CN = {
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗匿者", "berserker": "狂战士",
    "shielder": "盾兵", "ruler": "裁定者", "alterego": "他人格",
    "avenger": "复仇者", "mooncancer": "月之癌", "foreigner": "降临者",
    "pretender": "伪装者", "beast": "兽",
}
XP_TRAITS = ("王", "龙", "阿尔托莉雅脸", "神性", "兽", "妖精", "圆桌骑士", "魔性", "骑乘", "亚瑟")
XP_TRAIT_LABEL = {"王": "王系", "龙": "龙属性"}
XP_TOPIC_ORDER = list(dict.fromkeys(
    [XP_TRAIT_LABEL.get(x, x) for x in XP_TRAITS] + list(XP_CLASS_CN.values())))


def open_day(year: int | None = None) -> int:
    """某年的开放日：2026 实机验证提前到 24 日，其他年份默认 27 日。"""
    try:
        y = int(year if year is not None else datetime.now().year)
    except (TypeError, ValueError):
        y = 0
    return int(EARLY_OPEN_DAY.get(y, OPEN_DAY))


def window_year(now: datetime | None = None) -> int:
    """年终总结开放窗口：默认 12-27 ~ 次年 1-15（2026 为 12-24 起）；未开放返回 0。"""
    now = now or datetime.now()
    if now.month == OPEN_MONTH and now.day >= open_day(now.year):
        return now.year
    if now.month == CLOSE_MONTH and now.day <= CLOSE_DAY:
        return now.year - 1
    return 0


def release_notice(now: datetime | None = None) -> str:
    """开放前 / 窗口外的统一提示；按当年开放日说明。"""
    now = now or datetime.now()
    day = open_day(now.year)
    if now.month == OPEN_MONTH and now.day < day:
        return (f"年终总结预计 12 月 {day} 日开放。\n"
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


# ---------------- 旅程：年份 + 全勤 ----------------

def _calendar_days(year: int) -> int:
    return (datetime(year + 1, 1, 1) - datetime(year, 1, 1)).days


def build_attendance(model: dict, year: int, saved_at: int | None = None) -> dict:
    """全勤登录天数；只在全勤时返回 ``{"full": True, "days": N}``，否则 ``{}``。

    全勤 = ``seqLoginCount >= 当年 1 月 1 日 ~ 数据日期（超过年末按 12-31 截断）的日历天数``。
    无快照时间（旧档）不显示，不拿当前日期猜。
    """
    try:
        ts = int(saved_at if saved_at is not None else model.get("_saved_at") or 0)
        seq = int(model.get("seq_days") or 0)
        yr = int(year)
    except (TypeError, ValueError):
        return {}
    if ts <= 0 or seq <= 0 or yr < FGO_START_YEAR:
        return {}
    try:
        start = datetime(yr, 1, 1)
        end = datetime(yr + 1, 1, 1)
        saved = datetime.fromtimestamp(ts)
    except (OverflowError, OSError, ValueError):
        return {}
    if saved < start:
        return {}
    if saved >= end:
        elapsed = _calendar_days(yr)
    else:
        elapsed = (saved.date() - start.date()).days + 1
    if elapsed <= 0 or seq < elapsed:
        return {}
    return {"full": True, "days": elapsed, "seq_days": seq}


# ---------------- XP 画像（仅 5★ UP 投入；4★ 缺口明确标注） ----------------

def _split_traits(raw: object) -> set[str]:
    text = str(raw or "")
    return {x.strip() for x in text.replace("，", "、").replace("/", "、").split("、") if x.strip()}


def _load_featured(gids: list[int]) -> dict[int, list[int]]:
    if not gids:
        return {}
    try:
        from .db import _conn

        con = _conn()
        try:
            marks = ",".join("?" * len(gids))
            rows = con.execute(
                "SELECT id, featured FROM gacha_names WHERE id IN (%s)" % marks,
                tuple(gids)).fetchall()
        finally:
            con.close()
    except Exception:
        return {}
    out: dict[int, list[int]] = {}
    for r in rows:
        try:
            gid = int(r[0])
            raw = json.loads(r[1] or "[]")
            out[gid] = [int(x) for x in raw if str(x).lstrip("-").isdigit()]
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
    return out


def _load_svt_info(sids: list[int]) -> dict[int, dict]:
    if not sids:
        return {}
    try:
        from .db import _conn

        con = _conn()
        try:
            marks = ",".join("?" * len(sids))
            rows = con.execute(
                "SELECT id, name_cn AS name, rarity, servant_class, traits, gacha, cn_released"
                " FROM servant_entities WHERE id IN (%s)" % marks, tuple(sids)).fetchall()
        finally:
            con.close()
    except Exception:
        return {}
    out = {}
    for r in rows:
        try:
            sid = int(r[0])
        except (TypeError, ValueError):
            continue
        out[sid] = {
            "name": str(r[1] or ""), "rarity": int(r[2] or 0),
            "servant_class": str(r[3] or ""), "traits": str(r[4] or ""),
            "gacha": str(r[5] or ""), "cn_released": int(r[6] or 0),
        }
    return out


def _xp_pool_list(model: dict) -> list[tuple[int, int]]:
    """年度非福袋/非常驻池的 (gid, draws)；老档缺 gid 时跳过。"""
    out: list[tuple[int, int]] = []
    seen: set[int] = set()
    src = model.get("year_pool_draws") or []
    if not src:
        src = model.get("year_pools") or []
    for p in src:
        if not isinstance(p, dict):
            continue
        if str(p.get("kind") or "") in ("福袋", "常驻"):
            continue
        try:
            gid = int(p.get("gid") or 0)
            draws = int(p.get("draws") or 0)
        except (TypeError, ValueError):
            continue
        if not gid or draws <= 0 or gid in seen:
            continue
        seen.add(gid)
        out.append((gid, draws))
    return out


def build_xp(model: dict, *, featured_map: dict | None = None,
             svt_info: dict | None = None) -> dict:
    """按年度 5★ UP 投入做 XP 画像；可注入 featured_map/svt_info 供测试。"""
    pools = _xp_pool_list(model or {})
    if not pools:
        return {"available": False, "top": [], "tags": [], "quote_tags": []}
    if featured_map is None:
        featured_map = _load_featured([gid for gid, _ in pools])
    # 只保留五星、可获得的从者；featured 可能同时含 4★/3★
    if svt_info is None:
        all_ids: set[int] = set()
        for gid, _ in pools:
            for sid in (featured_map or {}).get(gid) or []:
                try:
                    all_ids.add(int(sid))
                except (TypeError, ValueError):
                    continue
        svt_info = _load_svt_info(sorted(all_ids))
    invest: dict[int, int] = {}
    for gid, draws in pools:
        for sid in (featured_map or {}).get(gid) or []:
            try:
                si = int(sid)
            except (TypeError, ValueError):
                continue
            info = (svt_info or {}).get(si)
            if not info or int(info.get("rarity") or 0) != 5:
                continue
            if str(info.get("gacha") or "") == "enemyCollectionDetail":
                continue
            invest[si] = invest.get(si, 0) + draws
    if not invest:
        return {"available": False, "top": [], "tags": [], "quote_tags": []}

    ranked = sorted(invest.items(), key=lambda kv: (-kv[1], kv[0]))[:4]
    top = []
    counts: Counter = Counter()
    for sid, draws in ranked:
        info = (svt_info or {}).get(sid) or {}
        cls = str(info.get("servant_class") or "").strip().lower()
        if cls.startswith("beast"):
            cls = "beast"
        cls_cn = XP_CLASS_CN.get(cls, cls)
        traits = _split_traits(info.get("traits"))
        picked = []
        for t in XP_TRAITS:
            if t in traits:
                label = XP_TRAIT_LABEL.get(t, t)
                counts[label] += 1
                if label not in picked:
                    picked.append(label)
        if cls_cn:
            counts[cls_cn] += 1
        tagline = " / ".join(([cls_cn] if cls_cn else []) + picked[:2])
        top.append({
            "svt_id": sid,
            "name": str(info.get("name") or ""),
            "draws": draws,
            "class_key": cls,
            "class_cn": cls_cn,
            "tagline": tagline,
            "face": f"face_{sid}.png",
            "face_url": FACE.format(sid),
        })

    def order(label: str):
        try:
            pri = XP_TOPIC_ORDER.index(label)
        except ValueError:
            pri = 99
        return (-counts[label], pri, label)

    tags = sorted(counts, key=order)[:5]
    if not tags:
        tags = [x["class_cn"] for x in top if x.get("class_cn")][:5]
    return {
        "available": True,
        "top": top,
        "tags": tags,
        "quote_tags": tags[:3],
        "pools_count": len(pools),
        "draws_considered": sum(d for _, d in pools),
    }


# ---------------- 年度模型 ----------------

def build(model: dict, saved_at: int | None = None,
          region: str = "", uid: str = "") -> dict:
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

    # 数据截至：显式参数 > 模型 _saved_at；用于卡片时间与全勤判断
    try:
        saved = int(saved_at if saved_at is not None else model.get("_saved_at") or 0)
    except (TypeError, ValueError):
        saved = 0
    attendance = build_attendance(model, year, saved) if saved else {}

    # 战历：同步时已写进 model["battles"]；旧模型没有时不猜，卡片显示需刷新
    battles: dict = {}
    raw_b = model.get("battles")
    if isinstance(raw_b, dict) and raw_b.get("available") and raw_b.get("events"):
        battles = dict(raw_b)
        events = [dict(e) for e in (raw_b.get("events") or []) if isinstance(e, dict)]
        # 事件层 totals 一律由逐职阶明细重算，避免旧模型字段不全/不一致
        for ev in events:
            cls = [c for c in (ev.get("classes") or []) if isinstance(c, dict)]
            ev["classes"] = cls
            ev["clears"] = sum(int(c.get("count") or 0) for c in cls)
            ev["ap"] = sum(int(c.get("ap") or 0) for c in cls)
        battles["events"] = events
        battles["total_clears"] = sum(int(e.get("clears") or 0) for e in events)
        battles["total_ap"] = sum(int(e.get("ap") or 0) for e in events)
        battles["crown_clears"] = next((int(e.get("clears") or 0) for e in events
                                        if e.get("key") == "crown"), 0)
        battles["crown_ap"] = next((int(e.get("ap") or 0) for e in events
                                    if e.get("key") == "crown"), 0)
        battles["raid_clears"] = next((int(e.get("clears") or 0) for e in events
                                       if e.get("key") == "raid"), 0)
        battles["raid_ap"] = next((int(e.get("ap") or 0) for e in events
                                   if e.get("key") == "raid"), 0)
        act_max = int((model.get("base") or {}).get("act") or 0)
        battles["act_max"] = act_max
        battles["apple_equiv"] = (math.ceil(battles["total_ap"] / act_max)
                                  if act_max > 0 and battles["total_ap"] > 0 else 0)

    xp = build_xp(model)
    owner = {
        "name": str(model.get("name") or ""),
        "lv": int(model.get("lv") or 0),
        "uid": str(uid or model.get("uid") or model.get("friend_code") or ""),
        "region": str(region or ""),
    }

    year_no = year - FGO_START_YEAR + 1 if year >= FGO_START_YEAR else 0
    data = {
        "year": year,
        "year_no": year_no,
        "fgo_start_year": FGO_START_YEAR,
        "title": f"{year} 年度总结",
        "span": span,
        "saved_at": saved,
        "owner": owner,
        "attendance": attendance,
        "draws": draws,
        "bag_draws": bag_draws,
        "five": five_total,
        "unique": five_unique,
        "rate": rate,
        "pure_draws": pure_draws,
        "pure_five": pure_five,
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
        "battles": battles,
        "xp": xp,
    }
    data["text"] = text(data)
    return data


def text(model: dict) -> str:
    """不出图时的文字版。"""
    if not model:
        return ""
    year = model["year"]
    lines = [f"{year} 迦勒底年度档案（{model['tier']}）"]
    if model.get("year_no"):
        lines.append(f"这是你陪伴 FGO 的第 {model['year_no']} 年")
    att = model.get("attendance") or {}
    if att.get("full"):
        lines.append(f"{year} 全勤：登录 {att['days']} 天")
    b = model.get("battles") or {}
    if b.get("events"):
        for ev in b["events"]:
            lines.append(f"{ev.get('title')}：{ev.get('clears', 0):,} 战 / {ev.get('ap', 0):,} AP")
        lines.append(f"合计 {b.get('total_clears', 0):,} 战 · {b.get('total_ap', 0):,} AP"
                     + (f" ≈ {b.get('apple_equiv', 0)} 个黄金果实" if b.get("apple_equiv") else ""))
    else:
        lines.append("战历数据尚未记录：发 fgo刷新 后更新")
    lines.append(f"今年抽卡 {model['draws']:,} 抽，五星 {model['five']} 个"
                 f"（不重复 {model['unique']} 位），出货率 {model['rate']:.2f}%")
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
    xp = model.get("xp") or {}
    if xp.get("available"):
        lines.append("XP 关键词：" + " / ".join(xp.get("tags") or []))
        for x in xp.get("top") or []:
            lines.append(f'· {x["name"]}（{x["draws"]:,} 抽）')
    if not b.get("events") or not xp.get("available"):
        lines.append("说明：战历需刷新快照；XP 只按 5★ UP 投入，4★ UP 全年明细仍缺口。")
    return "\n".join(lines)
