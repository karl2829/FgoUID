# -*- coding: utf-8 -*-
"""年终总结卡（V7）：把 :func:`core.summary.build` 渲染成 1080 宽单张长图。

视觉：暗金编辑式版式 + 御主半身像/日食环 + 全宽身份带 + 年度从者左图右统计块 +
战历左右双栏 + 召唤 KPI/柱状图/放大五星墙 + 玩家类型 XP 画廊（TOP1 大卡 + 2×2 半身像小卡，按抽数高亮）；
V7 移除卡池欧非与复读年度关键词区。
说明精简：只在顶部保留数据截止、页脚保留来源，不再堆三口径标签/图例/DATA NOTES。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
import math
from pathlib import Path

from . import card_time, render, store
from .summary import XP_CLASS_EN

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "summary_card.html"
ASSETS = PKG / "assets"
WIDTH, BLEED, MARGIN = 1080, 40, 8
BAR_H = 128
WALL_SHOW = 12

def _esc(v: object) -> str:
    return _html.escape(str(v or ""))


def _short(text: object, n: int = 14) -> str:
    s = str(text or "").replace("\n", " ").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def _exists_icon(rel: str) -> str:
    rel = str(rel or "")
    if rel and (ASSETS / rel).is_file():
        return rel
    return "cls_unknown.png"


# ---------------- 旅程 / 顶栏 ----------------

def _attendance(model: dict) -> str:
    att = model.get("attendance") or {}
    if not att.get("full"):
        return ""
    days = int(att.get("days") or 0)
    year = int(model.get("year") or 0)
    return (
        f'<div class="attend"><div class="ak">{year}　全勤</div>'
        f'<div class="av"><b>{days}</b>天</div></div>')


# ---------------- 战历 ----------------

def _class_cols(classes: list[dict], *, live: bool) -> str:
    out = []
    counts = [int(c.get("count") or 0) for c in classes]
    mx = max(counts or [0])
    for c in classes:
        n = int(c.get("count") or 0)
        h = max(4, round(80 * n / mx)) if mx > 0 else 4
        peak = " peak" if mx > 0 and n == mx else ""
        icon = _esc(_exists_icon(str(c.get("icon") or "")))
        key = str(c.get("key") or "").strip().lower()
        name = XP_CLASS_EN.get(key) or str(c.get("name") or c.get("short") or "")
        out.append(
            f'<div class="ccol{peak}"><div class="cicon"><img src="../assets/{icon}"></div>'
            f'<div class="cname">{_esc(name)}</div>'
            f'<div class="cbar"><i style="height:{h}px"></i></div>'
            f'<div class="cnum">{n:,}<s>战</s></div></div>')
    return "".join(out)


def _event_block(ev: dict, *, raid: bool) -> str:
    status = str(ev.get("status") or "")
    if raid and "进行中" in status:
        status_html = f'<span class="live"><i></i>{_esc(status)}</span>'
    else:
        status_html = _esc(status)
    label = "FINAL RAID" if raid else "GRAND CROWN"
    clears = int(ev.get("clears") or 0)
    ap = int(ev.get("ap") or 0)
    ap_each = int(ev.get("ap_each") or 0)
    cols = _class_cols(ev.get("classes") or [], live=raid)
    block = (
        f'<div class="bhead{ " raid" if raid else "" }">'
        f'<div><div class="k">{label}　·　{status_html}</div>'
        f'<div class="t">{_esc(ev.get("title") or "")}</div>'
        f'<div class="scope">{_esc(ev.get("scope") or "")}</div></div>'
        f'<div class="r"><div class="tot">{clears:,}<s>战</s></div>'
        f'<div class="ap">{ap:,} AP　·　{ap_each} AP / 次</div></div></div>'
        f'<div class="brule"></div><div class="crow">{cols}</div>')
    return block


def _battle_zone(model: dict) -> str:
    sec = ('<div class="sec"><div class="ghost">05</div><div class="tt">战历</div>'
           '<div class="en">BATTLE REPORT</div><div class="ln"></div><div class="dia"></div>'
           '</div>')
    battles = model.get("battles") or {}
    events = battles.get("events") or []
    if not events:
        return (sec + '<div class="battle-empty">此账号快照尚未记录战历数据。<br>'
                '发 <b>fgo刷新</b> 后重新生成（冠位戴冠战 / 终章击退战逐职阶次数）。</div>')
    blocks = []
    for ev in events:
        raid = ev.get("key") == "raid"
        cls = "bevent raid" if raid else "bevent"
        blocks.append(f'<div class="{cls}">{_event_block(ev, raid=raid)}</div>')
    grid = '<div class="bgrid">' + "".join(blocks) + '</div>' if blocks else ""
    total_clears = int(battles.get("total_clears") or 0)
    total_ap = int(battles.get("total_ap") or 0)
    crown_ap = int(battles.get("crown_ap") or 0)
    raid_ap = int(battles.get("raid_ap") or 0)
    act = int(battles.get("act_max") or 0)
    apples = int(battles.get("apple_equiv") or 0)
    crown_pct = (crown_ap / total_ap * 100) if total_ap else 0.0
    raid_pct = (raid_ap / total_ap * 100) if total_ap else 0.0
    apple_big = f"≈{apples:,}" if act > 0 and total_ap > 0 else "≈—"
    apple_label = f"按上限 {act} 折算" if act > 0 else "AP 上限未知"
    total = (
        f'<div class="aptotal">'
        f'<div class="aphead"><span class="apk">TOTAL AP BURNED</span>'
        f'<span class="apsub">冠位戴冠战 + 终章击退战 · {int(model.get("year") or 0)} 活动期间</span></div>'
        f'<div class="apmain"><div class="apbig">{total_ap:,}</div>'
        f'<div class="aplab">AP　/　{total_clears:,} 战</div>'
        f'<div class="apcircle"><div class="ak">金苹果</div>'
        f'<div class="apc"><div class="av">{apple_big}</div>'
        f'<img class="apple" src="../assets/item_100.png"></div>'
        f'<div class="al">{apple_label}</div></div></div>'
        f'<div class="apsplit"><div class="apbar">'
        f'<i class="gold" style="width:{crown_pct:.1f}%"></i>'
        f'<i class="blue" style="width:{raid_pct:.1f}%"></i></div>'
        f'<div class="aplabs"><span><b>冠位戴冠战</b>　{crown_ap:,} AP　·　{crown_pct:.1f}%</span>'
        f'<span><b>终章击退战</b>　{raid_ap:,} AP　·　{raid_pct:.1f}%</span></div></div>'
        f'<div class="apnote">AP 按 40 / 次计；金苹果按当前 AP 上限折算。</div></div>')
    return sec + grid + total


# ---------------- 召唤 ----------------

def _chart(model: dict) -> tuple[str, str]:
    rows = model.get("rows") or []
    max_d = max(1, int(model.get("max_draws") or 1))
    max_f = max(1, int(model.get("max_five") or 1))
    peak = max(rows, key=lambda r: (int(r.get("draws") or 0), int(r.get("five") or 0))) if rows else None
    peak_month = peak.get("month") if peak else ""
    bars, axis = [], []
    for r in rows:
        d = int(r.get("draws") or 0)
        f = int(r.get("five") or 0)
        hd = max(3, round(BAR_H * d / max_d)) if d else 3
        hf = max(3, round(BAR_H * f / max_f)) if f else 3
        hot = " peak" if r.get("month") == peak_month and d > 0 else ""
        bars.append(
            f'<div class="mcol{hot}"><div class="mtrack"><div class="mpair">'
            f'<div class="mb"><div class="mn">{d if d else "—"}</div>'
            f'<div class="bar qz" style="height:{hd}px"></div></div>'
            f'<div class="mb"><div class="mn f">{f if f else "—"}</div>'
            f'<div class="bar fs" style="height:{hf}px"></div></div>'
            f'</div></div></div>')
        mo = str(r.get("month") or "")[-2:] or str(r.get("label") or "")
        axis.append(f'<div class="ax{" hot" if r.get("month") == peak_month and d > 0 else ""}">{_esc(mo)}</div>')
    return "".join(bars), "".join(axis)


def _chips(model: dict) -> str:
    parts = []
    if model.get("year_all"):
        parts.append(f'今年新实装五星 <b>{int(model.get("year_mine") or 0)} / {int(model.get("year_all") or 0)}</b>')
    else:
        parts.append('今年新实装五星 <b>—</b>')
    row = next((r for r in (model.get("rows") or [])
                if r.get("label") == model.get("best_draw_month")), None)
    if row:
        parts.append(f'最活跃 <b>{int(row.get("draws") or 0):,} 抽 / {int(row.get("five") or 0)} 五星</b>'
                     f' · {str(model.get("best_draw_month") or "")}')
    pools = int(model.get("pools") or 0)
    draws = int(model.get("draws") or 0)
    if pools > 0 and draws > 0:
        parts.append(f'今年抽过 <b>{pools} 个卡池</b> · 池均 <b>{round(draws / pools):d} 抽</b>')
    return "".join(f'<div class="chipx">{p}</div>' for p in parts)


def _wall(model: dict) -> tuple[str, str]:
    wall = list(model.get("wall") or [])[:WALL_SHOW]
    total = int(model.get("wall_total") or 0)
    uniq = int(model.get("unique") or 0)
    if not wall:
        return '<div class="wall-empty">今年还没有五星记录</div>', f'共 {total} 个五星 · 去重 {uniq} 位'
    cells = []
    for i, g in enumerate(wall):
        cls = "wcell up" if i % 2 == 0 else "wcell dn"
        cells.append(
            f'<div class="{cls}"><div class="wring"><img src="../assets/{_esc(g.get("face") or "face_0.png")}" '
            f'data-face="{int(g.get("svt_id") or 0)}"></div>'
            f'<div class="wcnt">×{int(g.get("count") or 1)}</div></div>')
    note = f'共 {total} 个五星 · 去重 {uniq} 位'
    if len(wall) < uniq:
        note += f' · 展示前 {len(wall)} 位'
    return "".join(cells), note


# ---------------- XP ----------------

def _pct_text(value: object) -> str:
    try:
        x = float(value or 0)
    except (TypeError, ValueError):
        x = 0.0
    text = f"{x:.1f}%"
    return text[:-3] + "%" if text.endswith(".0%") else text


def _bond_strip(model: dict) -> str:
    bo = model.get("bond_overview") or {}
    if not bo.get("available"):
        return '<span class="bempty">暂无羁绊记录</span>'
    return (
        f'<span>最高羁绊 <b>Lv.{int(bo.get("max") or 0)}</b></span><i>·</i>'
        f'<span>羁绊 10+ <b>{int(bo.get("ten_plus") or 0)}</b> 位</span><i>·</i>'
        f'<span>羁绊 15 <b>{int(bo.get("fifteen") or 0)}</b> 位</span><i>·</i>'
        f'<span>已结缘 <b>{int(bo.get("total") or 0)}</b> 位</span>')


def _xp_zone(model: dict) -> str:
    xp = model.get("xp") or {}
    personas = list(xp.get("personas") or [])
    tags = [str(p.get("label") or "") for p in personas] or list(xp.get("tags") or [])
    top = list(xp.get("top") or [])
    if tags:
        spans = []
        for i, tg in enumerate(tags):
            cls = "t1" if i == 0 else ("t2" if i == 1 else "t3")
            if i:
                spans.append('<span class="dot"></span>')
            share = ""
            if i < len(personas):
                try:
                    share = f'<em>{float(personas[i].get("share") or 0):.0f}%</em>'
                except (TypeError, ValueError):
                    share = ""
            spans.append(f'<span class="{cls}">{_esc(tg)}{share}</span>')
        tag_html = "".join(spans)
    else:
        tag_html = '<span class="t3">暂无 UP 投入数据</span>'
    quote = str(xp.get("verdict") or "").strip()
    if not quote:
        quote = ('今年最常让你按下召唤键的，是<b>' + _esc("、".join(tags[:2]))
                 + '</b>。石头去向很诚实。') if tags else '今年还没有可解码的 5★ UP 投入。'
    gallery = '<div class="xp-empty">今年没有可归属的 5★ UP 投入记录。</div>'
    if top:
        mx = max([int(x.get("draws") or 0) for x in top] or [1]) or 1
        rows = []
        for i, x in enumerate(top[:5]):
            draws = int(x.get("draws") or 0)
            k = max(0.0, min(1.0, draws / mx))
            op = 0.55 + 0.45 * k
            glow = 0.15 + 0.55 * k
            glow_px = 10 + 26 * k
            meta = f'<b>{draws:,}</b> 抽'
            cls_label = x.get("class_en") or x.get("class_cn")
            if cls_label:
                meta += f' · <em class="xcls">{_esc(cls_label)}</em>'
            art = (f'<div class="xpart" style="opacity:{op:.2f};'
                   f'box-shadow:0 0 {glow_px:.0f}px rgba(255,232,170,{glow:.2f})">'
                   f'<img src="../assets/{_esc(x.get("half") or x.get("face") or "face_0.png")}" alt="">'
                   f'</div>')
            rows.append(
                f'<div class="xpsvt{" top" if i == 0 else ""}">'
                f'<div class="xpsrank">{i + 1:02d}</div>'
                f'<div class="xpsart">{art}</div>'
                f'<div class="xpinfo"><div class="xpsname">{_esc(x.get("name") or "")}</div>'
                f'<div class="xpsmeta">{meta}</div></div></div>')
        gallery = f'<div class="xptop">{"".join(rows)}</div>'
    return (
        f'<div class="xpghost">XP</div>'
        f'<div class="xptopbar">'
        f'<div class="xptypes"><div class="k">你 的 年 度 X P</div>'
        f'<div class="xptags">{tag_html}</div></div>'
        f'<div class="xpdiag"><div class="k">XP 诊 断</div>'
        f'<div class="xpquote">{quote}</div></div></div>'
        f'<div class="xpsub xplist">今年最舍得交石头的 5★ UP　·　按 5★ UP 投入估算</div>'
        f'{gallery}')


# ---------------- 年度从者 / 年度总结 ----------------

def _annual_zone(model: dict) -> str:
    sec = ('<div class="sec"><div class="ghost">02</div><div class="tt">年度从者</div>'
           '<div class="en">SERVANT OF THE YEAR</div><div class="ln"></div>'
           '<div class="dia"></div></div>')
    a = model.get("annual_servant") or {}
    if not a:
        return sec + ('<div class="battle-empty">今年还没有获得的五星从者，'
                      '年度从者待定。</div>')
    year = int(model.get("year") or 0)
    meta_parts = []
    cls_label = a.get("class_en") or a.get("class_cn")
    if cls_label:
        meta_parts.append(f'<span class="acls">{_esc(cls_label)}</span>')
    if a.get("favorite"):
        meta_parts.append('<span class="afav">中意</span>')
    if a.get("first_date"):
        meta_parts.append(f'<span>首次获得 <b>{_esc(a.get("first_date"))}</b></span>')
    meta_html = '<span class="ansep">·</span>'.join(meta_parts)
    lv = int(a.get("lv") or 0)
    bond = int(a.get("bond") or 0)
    rate = a.get("pool_rate")
    stats = [
        ("等级", f"Lv.{lv}" if lv > 0 else "—"),
        ("羁绊等级", f"Lv.{bond}" if bond > 0 else "—"),
        ("今年获得", f"×{int(a.get('count') or 0)}"),
        ("卡池出货率", f"{float(rate):.2f}%" if rate is not None else "—"),
    ]
    stats_html = "".join(
        f'<div class="anstat"><span>{_esc(label)}</span><b>{_esc(value)}</b></div>'
        for label, value in stats)
    art = str(a.get("art") or "")
    img = (f'<img class="anart" src="../assets/{_esc(art)}" alt="">' if art else "")
    return sec + (
        f'<div class="annual">'
        f'<div class="an-art"><div class="anhalo"></div>{img}</div>'
        f'<div class="an-info"><div class="ank">YOUR {year} SERVANT</div>'
        f'<div class="anname">{_esc(a.get("name") or "—")}</div>'
        f'<div class="anmeta">{meta_html}</div>'
        f'<div class="anstats">{stats_html}</div></div>'
        f'</div>')


def _annual_title(model: dict) -> str:
    b = model.get("battles") or {}
    if not b.get("events"):
        return "迦勒底年度御主"
    n = int(b.get("total_clears") or 0)
    if n >= 500:
        return "人理肝帝"
    if n >= 150:
        return "迦勒底常驻"
    if n >= 25:
        return "星之开拓者"
    return "迦勒底新星"


def _owner_title(model: dict) -> str:
    """身份带年度称号：抽卡/卡池行为优先，战历称号兜底；避开与玩法标签重复。"""
    style_tags = [str(x) for x in ((model.get("style") or {}).get("tags") or [])
                  if str(x).strip()]
    pools = int(model.get("pools") or 0)
    draws = int(model.get("draws") or 0)
    top_pool = int(model.get("top_pool_draws") or 0)
    bag_times = int(model.get("bag_times") or 0)
    months = int(model.get("draw_months") or 0)
    att = model.get("attendance") or {}
    cands: list[str] = []
    if 1 <= pools <= 3:
        cands.append("用情专一")
    if pools >= 20:
        cands.append("博爱御主")
    if months >= 12:
        cands.append("月月有召")
    if pools >= 2 and draws > 0 and top_pool / draws >= 0.5:
        cands.append("专池深耕")
    if bag_times >= 5:
        cands.append("福袋常客")
    if att.get("full"):
        cands.append("全勤御主")
    cands.append(_annual_title(model))
    cands.extend(["迦勒底常驻", "星之开拓者", "迦勒底新星", "迦勒底年度御主"])

    def _overlaps(name: str) -> bool:
        for tag in style_tags:
            if tag and (name == tag or tag in name or name in tag):
                return True
        return False

    for name in dict.fromkeys(cands):
        if not _overlaps(name):
            return name
    return "迦勒底年度御主"


def summary_html(model: dict) -> str:
    if not model:
        raise ValueError("空模型不能渲染年终总结")
    esc = _esc
    year = int(model.get("year") or 0)
    saved = int(model.get("saved_at") or model.get("_saved_at") or 0)
    if saved:
        today, data_at, _stale = card_time.labels(saved)
    else:
        today, _, _ = card_time.labels(0)
        data_at = "历史存档"
    owner = model.get("owner") or {}
    battles = model.get("battles") or {}
    events = battles.get("events") or []
    xp = model.get("xp") or {}
    rate = float(model.get("rate") or 0)
    pure_draws = int(model.get("pure_draws") or max(int(model.get("draws") or 0)
                                                   - int(model.get("bag_draws") or 0)
                                                   + int(model.get("bag_times") or 0), 1))
    pure_five = int(model.get("pure_five") or max(int(model.get("five") or 0)
                                                 - int(model.get("bag_five") or 0)
                                                 - int(model.get("self_n") or 0), 1))
    chart_bars, chart_axis = _chart(model)
    wall, wall_note = _wall(model)
    if events:
        total_clears = f'{int(battles.get("total_clears") or 0):,}'
        total_ap = f'{int(battles.get("total_ap") or 0):,}'
        apples = (f'{int(battles.get("apple_equiv") or 0):,}'
                  if int(battles.get("act_max") or 0) > 0 and int(battles.get("total_ap") or 0) > 0 else "—")
    else:
        total_clears = "—"
        total_ap = "—"
        apples = "—"
    try:
        rate_mark = max(3.0, min(97.0, rate / 1.5 * 100))
    except Exception:
        rate_mark = 3.0
    share = model.get("login_share") or {}
    try:
        pct = max(0.0, min(100.0, float(share.get("pct") or 0)))
    except (TypeError, ValueError):
        pct = 0.0
    ring_c = 2 * math.pi * 112
    ring_dash = f"{ring_c * pct / 100:.2f} {ring_c:.2f}"
    login_days_n = int(share.get("login_days") or model.get("login_days") or 0)
    full_days_n = int(share.get("full_days") or 0)
    login_foot = (f"签到 {login_days_n:,} / 满签 {full_days_n:,} 天"
                  if share else f"签到 {login_days_n:,} 天")
    values = {
        "TODAY": esc(today),
        "DATA_AT": esc(data_at),
        "YEAR": year,
        "YEAR_NO": int(model.get("year_no") or 0) or "—",
        "PLAYER_START_YEAR": int(model.get("player_start_year") or
                                 model.get("fgo_start_year") or 0) or "—",
        "PLAYER_YEAR_NO": (int(model["player_year_no"])
                           if model.get("player_year_no") is not None
                           else int(model.get("year_no") or 0)) or "—",
        "PLAYER_START_DATE": esc(model.get("player_start_date") or
                                 share.get("start_date") or "—"),
        "NEXT_YEAR": int(model.get("next_year") or 0) or (int(model.get("year") or 0) + 1),
        "OWNER_NAME": owner.get("name_html") or esc(owner.get("name") or "御主"),
        "OWNER_FACE": esc(owner.get("master_face") or "master_face_equip00001.png"),
        "OWNER_FIGURE": esc(owner.get("master_figure") or "master_figure_equip00001.png"),
        "OWNER_UID": esc(owner.get("uid") or "—"),
        "OWNER_REGION": esc(owner.get("region") or "国服"),
        "OWNER_LV": int(owner.get("lv") or 0),
        "ATTENDANCE": _attendance(model),
        "LOGIN_PCT_TEXT": esc(share.get("pct_text") or "—"),
        "RING_DASH": esc(ring_dash),
        "LOGIN_FOOT": esc(login_foot),
        "BOND_STRIP": _bond_strip(model),
        "ANNUAL_ZONE": _annual_zone(model),
        "BATTLE_ZONE": _battle_zone(model),
        "FIVE": f'{int(model.get("five") or 0):,}',
        "UNIQUE": int(model.get("unique") or 0),
        "RATE": f"{rate:.2f}",
        "RATE_MARK": f"{rate_mark:.2f}",
        "TIER": esc(model.get("tier") or ""),
        "TIER_STYLE": esc(model.get("tier_style") or
                          f'color:{model.get("tier_color") or "#E3C36B"}'),
        "DRAWS": f'{int(model.get("draws") or 0):,}',
        "AVG": f'{float(model.get("avg") or 0):.1f}',
        "PURE_DRAWS": f"{pure_draws:,}",
        "PURE_FIVE": f"{pure_five:,}",
        "BAG_TIMES": int(model.get("bag_times") or 0),
        "BAG_FIVE": int(model.get("bag_five") or 0),
        "SELF_N": int(model.get("self_n") or 0),
        "CHART_BARS": chart_bars,
        "CHART_AXIS": chart_axis,
        "CHIPS": _chips(model),
        "WALL_NOTE": esc(wall_note),
        "WALL": wall,
        "XP_ZONE": _xp_zone(model),
        "ANNUAL_TITLE": esc(_owner_title(model)),
        "STYLE_TAGS": esc(" / ".join(str(x) for x in ((model.get("style") or {}).get("tags") or []) if str(x).strip()) or "—"),
        "TOTAL_CLEARS": total_clears,
        "TOTAL_AP": total_ap,
        "APPLES": apples,
    }
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in values.items():
        html = html.replace("{{%s}}" % key, str(val))
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"年终总结模板还有未填充占位符：{left[:3]}")
    return html


async def get_summary_png(model: dict, quality: str = "std") -> bytes | None:
    """年度总结模型 → PNG/WebP bytes；没数据或渲染器不可用时返回 None。"""
    if not model:
        return None
    html = summary_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"summary_{key}.img"
    if path.is_file():
        return path.read_bytes()
    if not render.available():
        return None

    mapping: dict[str, str] = {}
    for g in (model.get("wall") or [])[:WALL_SHOW]:
        if g.get("face") and g.get("face_url"):
            mapping[g["face"]] = g["face_url"]
    for x in ((model.get("xp") or {}).get("top") or []):
        if x.get("face") and x.get("face_url"):
            mapping.setdefault(x["face"], x["face_url"])
    annual = model.get("annual_servant") or {}
    if annual.get("art") and annual.get("art_url"):
        mapping[annual["art"]] = annual["art_url"]
    for x in ((model.get("xp") or {}).get("top") or []):
        if x.get("half") and x.get("half_url"):
            mapping.setdefault(x["half"], x["half_url"])
    images = await asyncio.to_thread(_fetch, mapping) if mapping else None
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("summary_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png


def _fetch(mapping: dict) -> dict:
    from ..card import fetch

    return fetch.remote_images(mapping, 4)
