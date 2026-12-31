# -*- coding: utf-8 -*-
"""抽卡时间轴卡：每月五星柱状（全历史）+ 近 6 个月明细（抽数只给准确范围）。

数据模型见 :mod:`core.timeline`——那边已经把「不确定的月份」标成 None，
这里照实渲染，不给就不显示数字。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import card_time, player_identity, render, store
from .timeline import build

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "timeline_card.html"
WIDTH, BLEED, MARGIN = 1080, 40, 8
BAR_H = 320
SOURCE_LABELS = (
    ("up", "UP"), ("off", "歪"), ("bag", "福袋"),
    ("normal", "常驻"), ("unknown", "未定"),
)


def _source_lines(sources: dict | None) -> list[tuple[str, str, int]]:
    out = []
    for key, label in SOURCE_LABELS:
        n = int((sources or {}).get(key) or 0)
        if n > 0:
            out.append((key, label, n))
    return out


def _bars(model: dict) -> tuple[str, str]:
    """柱高 = 当月抽数，柱顶标抽数，上方粉色小字是当月五星数。"""
    esc = _html.escape
    rows = model["rows"]
    max_d = max([r["draws"] for r in rows] + [1])
    max_f = max([r["five"] for r in rows] + [1])
    bars, axis = [], []
    for r in rows:
        hd = max(3, round(BAR_H * r["draws"] / max_d)) if r["draws"] else 3
        hf = max(3, round(BAR_H * r["five"] / max_f)) if r["five"] else 3
        f_lab = str(r["five"])          # 没五星也要显示 0，不显示破折号
        d_lab = f'{r["draws"]:,}' if r["draws"] else "—"
        cls_f = ""                       # 0 也用正常颜色，避免看不清
        cls_d = "" if r["draws"] else " dim"
        src_lines = "".join(
            f'<div class="ns s-{key}">{esc(label)} {n}</div>'
            for key, label, n in _source_lines(r.get("sources")))
        bars.append(
            f'<div class="col">'
            f'<div class="pair">'
            f'<div class="bcol"><div class="nf{cls_f}">{f_lab}</div>{src_lines}'
            f'<div class="bar fs" style="height:{hf}px"></div></div>'
            f'<div class="bcol"><div class="nd{cls_d}">{d_lab}</div>'
            f'<div class="bar qz" style="height:{hd}px"></div></div>'
            f'</div></div>')
        mo = r["month"][2:]
        hot = " hot" if r["draws"] else ""
        axis.append(f'<div class="m{hot}">{esc(mo)}</div>')
    return "".join(bars), "".join(axis)


def _rate_formula(w: dict) -> str:
    """近一年出货率的具体数字算式（和 _pure_rate 同口径，数字带中文描述）。"""
    five = int(w.get("five") or 0)
    draws = int(w.get("draws") or 0)
    times = int(w.get("bag_times") or 0)
    pure = max(five - times, 0)
    bag_draws = max(times, 0) * 11
    stone = max(draws - bag_draws, 1)
    rate = float(w.get("rate") or 0)
    if draws <= 0 or draws <= bag_draws:
        return "抽数不足，暂不计算"
    if times == 0:
        return (f"（五星总数 {five:,}） ÷ （总抽数 {draws:,}）<br>"
                f"= {pure:,} ÷ {stone:,} = {rate:.2f}%")
    return (f"（五星总数 {five:,} − 福袋次数 {times:,}） ÷ "
            f"（总抽数 {draws:,} − 福袋次数 {times:,}×11）<br>"
            f"= {pure:,} ÷ {stone:,} = {rate:.2f}%")


def _draws_formula(w: dict) -> str:
    """总抽数的构成：非福袋抽数 + 福袋次数×11。"""
    draws = int(w.get("draws") or 0)
    times = int(w.get("bag_times") or 0)
    bag_draws = max(times, 0) * 11
    nonbag = max(draws - bag_draws, 0)
    if times <= 0:
        return f"（非福袋抽数 {nonbag:,}）"
    if draws < bag_draws:
        return "（抽数数据不足）"
    return f"（非福袋抽数 {nonbag:,} + 福袋次数 {times}×11）"


def _bag_formula(w: dict) -> str:
    """福袋次数的说明：每袋 11 抽。"""
    times = int(w.get("bag_times") or 0)
    if times <= 0:
        return "（本期未开福袋池）"
    return f"（每袋 11 抽，共 {times * 11:,} 抽）"


def _rebuild_html(model: dict) -> str:
    """年度重建摘要：明确写出 确认 / 推定 / 未定位，不混入逐抽统计。"""
    rb = model.get("rebuild") or {}
    if not rb:
        return ""
    esc = _html.escape
    period = f'{rb.get("period_start", 2020)}-{rb.get("period_end", "?")}'
    rows = []
    for y in rb.get("years") or []:
        name = f'{y.get("year")}{"（partial）" if y.get("partial") else ""}'
        rows.append(
            f'<div class="rbr"><span class="y">{name}</span>'
            f'<span class="c">确认 <b>{int(y.get("confirmed") or 0):,}</b></span>'
            f'<span class="i">推定 <b>{int(y.get("inferred") or 0):,}</b></span>'
            f'<span class="t">合计 <b>{int(y.get("total") or 0):,}</b></span></div>')
    rows.append(
        f'<div class="rbr"><span class="y">{period} 全期</span>'
        f'<span class="c">确认 <b>{int(rb.get("confirmed") or 0):,}</b></span>'
        f'<span class="i">推定 <b>{int(rb.get("inferred") or 0):,}</b></span>'
        f'<span class="u">未定位 <b>{int(rb.get("unlocated") or 0):,}</b></span></div>')
    note = ("重建是独立的历史校准（全来源口径，含常驻/剧情池）：确认来自登录快照/逐抽记录，"
            "推定为 UP 池补足，未定位无法匹配年份与 UP 池；不混入上方逐抽/月度统计与 UP 命中率。")
    if rb.get("unlocated"):
        note += (f" 未定位中：自选候选 {rb.get('unlocated_self_select', 0)}、"
                 f"赠送 {rb.get('unlocated_gift', 0)}、其他 {rb.get('unlocated_other', 0)}。")
    items = rb.get("unlocated_items") or []
    if items:
        rows.append(
            '<div class="rbch">未定位候选（不确认；不参与时间轴统计）</div>')
        for it in items:
            if not isinstance(it, dict):
                continue
            name = esc(str(it.get("name") or ""))
            count = int(it.get("count") or 0)
            cs = it.get("candidates") or []
            if cs:
                ev = " / ".join(
                    f'{esc(str(c.get("year") or ""))} '
                    f'{esc(str(c.get("campaign") or ""))}'
                    for c in cs if isinstance(c, dict))
            else:
                reason = str(it.get("reason") or "")
                ev = "赠送" if reason == "gift" else (
                    "来源不可考" if reason == "other" else "未确认")
            rows.append(
                f'<div class="rbr cand"><span class="y">{name} '
                f'<b>×{count:,}</b></span><span class="c">{ev}</span></div>')
        if rb.get("detail_available"):
            note += " 有逐抽明细；候选副本没有独立时间，不进入月度/UP/福袋/常驻统计。"
        else:
            note += " 无逐抽明细；候选仅按图鉴累计、首次获得与卡池资格列出。"
    if rb.get("partial_end"):
        note += " 当前年度尚未结束。"
    return (
        '<div class="rebuild"><div class="rbh"><span class="rbt">年度重建</span>'
        '<span class="rbn">HISTORY REBUILD</span></div>'
        + "".join(rows) + f'<div class="rbnote">{esc(note)}</div></div>')


def _kpi(model: dict) -> str:
    esc = _html.escape
    w = model["window"]
    m = model.get("master") or {}
    m_face = str(m.get("face") or "")
    m_img = (f'<img src="../assets/{_html.escape(m_face)}">' if m_face
             else '<div class="noimg"></div>')
    who = (f'<div class="who"><div class="mpic">{m_img}</div>'
           f'<div class="mtx"><div class="mname">{player_identity.name_html(m)}</div>'
           f'<div class="muid">UID {_html.escape(str(m.get("uid") or ""))}</div></div></div>')
    chips = "".join(
        f'<span class="srcitem s-{key}">{esc(label)} {n}</span>'
        for key, label, n in _source_lines(w.get("sources")))
    five = (f'<div class="hero-stat five"><div class="k">五 星 出 货</div>'
            f'<div class="five-line"><div class="v">{w["five"]:,}<s>骑</s></div>'
            f'<div class="chips">{chips}</div></div></div>')
    rate_style = f' style="{model.get("tier_style") or ""}"' if model.get("tier_style") else ""
    rate = (f'<div class="hero-stat rate"><div class="k">近一年出货率</div>'
            f'<div class="v"{rate_style}>{w["rate"]:.2f}<s>%</s></div>'
            f'<div class="formula">{_rate_formula(w)}</div></div>')
    strip = (f'<div class="kpi-strip">'
             f'<div class="strip-item"><div class="k">近一年新增图鉴</div>'
             f'<div class="v">{w["unique"]:,}<s>位</s></div>'
             f'<div class="d">首次获得</div></div>'
             f'<div class="strip-item"><div class="k">总 抽 数</div>'
             f'<div class="v">{w["draws"]:,}<s>抽</s></div>'
             f'<div class="d">{_draws_formula(w)}</div></div>'
             f'<div class="strip-item"><div class="k">福 袋</div>'
             f'<div class="v">{w.get("bag_times", w["bag"])}<s>次</s></div>'
             f'<div class="d">{_bag_formula(w)}</div></div>'
             f'</div>')
    return (f'<div class="kpi-panel"><div class="kpi-hero">{who}{five}{rate}</div>'
            f'{strip}</div>')


def _analysis(model: dict) -> str:
    """底部数据分析：最活跃月份 / 月均 / 五星最多 / 时段偏好 / 平均出货 / 出货率评价。"""
    items = []
    if model.get("best_draw_month"):
        items.append(("最活跃的月份", f'{model["best_draw_month"]}',
                      f'{model["best_draws"]:,} 抽'))
    if model.get("avg_monthly"):
        items.append(("月均花费", f'{model["avg_monthly"]:,} 抽',
                      f'按有抽卡的 {model.get("draw_months", 0)} 个月计算'))
    if model.get("five_month_n"):
        items.append(("五星最多的月份", f'{model["five_month"]}',
                      f'{model["five_month_n"]} 个五星'))
    if model.get("hour_pref"):
        items.append(("最常抽卡的时段", f'{model["hour_pref"]}',
                      f'占全部抽卡记录的 {model["hour_pct"]}%'))
    if model.get("avg_per_five"):
        items.append(("平均出货", f'{model["avg_per_five"]:.1f} 抽/五星', "近一年内"))
    if model.get("tier"):
        items.append(("出货率评价", model["tier"], model.get("tier_desc", ""),
                      model.get("tier_style", "")))
    out = []
    odd = len(items) % 2 == 1
    for idx, it in enumerate(items):
        k, v, d = it[0], it[1], it[2]
        style = it[3] if len(it) > 3 else ""
        style_attr = f' style="{style}"' if style else ""
        # 只有奇数项时最后一张才横跨整行；有逐抽明细时有 6 项（含最常抽卡时段），
        # 两两成行，避免「平均出货」孤零零占半行、评价卡又单独占一整行。
        cls = "an wide" if odd and idx == len(items) - 1 else "an"
        out.append(f'<div class="{cls}"><div class="k">{k}</div>'
                   f'<div class="v"{style_attr}>{v}</div>'
                   f'<div class="d">{d}</div></div>')
    return "".join(out)


def _rows(model: dict) -> str:
    esc = _html.escape
    out = []
    for r in list(reversed(model["rows"]))[:6]:
        out.append(f'<div class="tr"><div class="c1">{esc(r["month"])}</div>'
                   f'<div class="c2">{r["five"] or "—"}</div></div>')
    return "".join(out)


def timeline_html(model: dict) -> str:
    esc = _html.escape
    bars, axis = _bars(model)
    note = f'共 {model["active_months"]} 个月有五星记录' if model.get("active_months") else ""
    today, data_at, stale = card_time.labels(model.get("_saved_at"))
    html = TEMPLATE.read_text(encoding="utf-8")
    master = model.get("master") or {}
    m_face = str(master.get("face") or "")
    m_img = (f'<img src="../assets/{_html.escape(m_face)}">' if m_face
             else '<div class="noimg"></div>')
    for key, val in {
        "SPAN": esc(model["span"]),
        "TODAY": today,
        "DATA_AT": data_at,
        "DATA_CLS": "warn" if stale else "",
        "TOTAL_FIVE": f'{model["cumulative"]["five"]:,}',
        "NOTE": esc(note),
        "NOTE2": esc("分月抽数无法统计——游戏只保留约 60 天的逐抽记录，"
                     "所以分月出货率不提供；近一年出货率见上方。"),
        "KPI": _kpi(model),
        "REBUILD": _rebuild_html(model),
        "MASTER_IMG": m_img,
        "MASTER_NAME": player_identity.name_html(master),
        "MASTER_LV": str(int(master.get("lv") or 0)),
        "MASTER_UID": _html.escape(str(master.get("uid") or "")),
        "MASTER_START": _html.escape(str(master.get("start") or "未知")),
        "MASTER_LOGIN": f'{int(master.get("login_days") or 0):,}',
        "MASTER_SEQ": f'{int(master.get("seq_days") or 0):,}',
        "MASTER_PUSH": _html.escape(str(master.get("push_name") or "未设置")),
        "BARS": bars,
        "AXIS": axis,
        "ANALYSIS": _analysis(model),
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"时间轴模板还有未填充占位符：{left[:3]}")
    return html


async def get_timeline_png(model: dict, meta: dict | None = None,
                           quality: str = "hd") -> bytes | None:
    data = build(model, meta)
    if not data:
        return None
    data["_saved_at"] = int(model.get("_saved_at") or 0)
    html = timeline_html(data)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"timeline_{key}.img"
    if path.is_file():
        return path.read_bytes()
    if not render.available():
        return None
    from ..card import fetch as card_fetch

    mapping = {}
    m_face = str((data.get("master") or {}).get("face") or "")
    m_url = str((data.get("master") or {}).get("face_url") or "")
    if m_face and m_url:
        mapping[m_face] = m_url
    images = await asyncio.to_thread(card_fetch.remote_images, mapping, 2)
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  width=WIDTH, bleed=BLEED, margin=MARGIN,
                                  extra_images=images)
    try:
        path.write_bytes(png)
        for stale in folder.glob("timeline_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
