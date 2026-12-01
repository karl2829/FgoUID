# -*- coding: utf-8 -*-
"""抽卡时间轴卡：每月五星柱状（全历史）+ 近 6 个月明细（抽数只给准确范围）。

数据模型见 :mod:`core.timeline`——那边已经把「不确定的月份」标成 None，
这里照实渲染，不给就不显示数字。
"""
from __future__ import annotations

import hashlib
import html as _html
from pathlib import Path

from . import render, store
from .timeline import build

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "timeline_card.html"
WIDTH, BLEED, MARGIN = 1080, 30, 8
BAR_H = 220


def _bars(model: dict) -> tuple[str, str]:
    esc = _html.escape
    rows = model["rows"]
    max_f = model["max_five"]
    bars, axis = [], []
    for r in rows:
        h = max(2, round(BAR_H * r["five"] / max_f)) if r["five"] else 2
        label = str(r["five"]) if r["five"] else ""
        bars.append(f'<div class="col">'
                    f'<div class="n">{label}</div>'
                    f'<div class="bar" style="height:{h}px"></div></div>')
        mo = r["month"][2:]                     # 25-06 这种短标签
        hot = " hot" if r["five"] else ""
        axis.append(f'<div class="m{hot}">{esc(mo)}</div>')
    return "".join(bars), "".join(axis)


def _kpi(model: dict) -> str:
    c = model["cumulative"]
    rate = (c["five"] / c["draws"] * 100) if c["draws"] else 0
    items = [
        ("五 星 总 数", f'{c["five"]:,}', ""),
        ("总 抽 数", f'{c["draws"]:,}', ""),
        ("累 计 出 货 率", f"{rate:.2f}<s>%</s>", ""),
        ("统 计 月 数", f'{len([r for r in model["rows"] if r["five"]])}', ""),
    ]
    return "".join(f'<div class="b"><div class="k">{k}</div><div class="v">{v}</div></div>'
                   for k, v, _ in items)


def _rows(model: dict) -> str:
    esc = _html.escape
    out = []
    for r in list(reversed(model["rows"]))[:6]:
        has_draw = r["draws"] is not None
        draws = f'{r["draws"]:,}' if has_draw else "—"
        if has_draw and r["draws"]:
            rate = f'{r["rate"]:.2f}%'
            cls = "high" if r["rate"] >= 1.5 else ("low" if r["rate"] < 0.8 else "")
        else:
            rate, cls = "—", ""
        out.append(f'<div class="tr"><div class="c1">{esc(r["month"])}</div>'
                   f'<div class="c2">{r["five"] or "—"}</div>'
                   f'<div class="c3">{draws}</div>'
                   f'<div class="c4 {cls}">{rate}</div></div>')
    return "".join(out)


def timeline_html(model: dict) -> str:
    esc = _html.escape
    bars, axis = _bars(model)
    note = f'抽数仅 {model["draw_span"]}（游戏只留 60 天）' if model["draw_span"] else "抽数暂无逐抽记录"
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {
        "SPAN": esc(model["five_span"]),
        "TOTAL_FIVE": f'{model["cumulative"]["five"]:,}',
        "NOTE": esc(note),
        "KPI": _kpi(model),
        "BARS": bars,
        "AXIS": axis,
        "ROWS": _rows(model),
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"时间轴模板还有未填充占位符：{left[:3]}")
    return html


async def get_timeline_png(model: dict, meta: dict | None = None,
                           quality: str = "hd") -> bytes | None:
    data = build(model, meta)
    if not data or not data.get("five_known"):
        return None
    html = timeline_html(data)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"timeline_{key}.img"
    if path.is_file():
        return path.read_bytes()
    if not render.available():
        return None
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  width=WIDTH, bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("timeline_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
