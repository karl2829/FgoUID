# -*- coding: utf-8 -*-
"""抽卡时间轴卡：按月柱状图（抽数）+ 圆点（五星）+ 近 6 个月明细。

数据模型在 :mod:`core.timeline`，这里只负责排版。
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
BAR_H = 220          # 柱子的最大高度（和模板里的 .bars 高度一致）


def _bars(model: dict) -> tuple[str, str]:
    esc = _html.escape
    rows = model["rows"]
    max_d = model["max_draws"]
    bars, axis = [], []
    for r in rows:
        h = max(2, round(BAR_H * r["draws"] / max_d)) if r["draws"] else 2
        dot = ""
        if r["five"]:
            # 五星数用圆点堆叠，最多画 6 个（再多意义不大）
            n = min(r["five"], 6)
            dot = "".join('<div class="dot"></div>' for _ in range(n))
        label = str(r["five"]) if r["five"] else ""
        bars.append(f'<div class="col">{dot}'
                    f'<div class="bar" style="height:{h}px"></div>'
                    f'<div class="n">{label}</div></div>')
        mo = r["month"][5:]
        hot = " hot" if r["draws"] else ""
        axis.append(f'<div class="m{hot}">{esc(mo)}</div>')
    return "".join(bars), "".join(axis)


def _kpi(model: dict) -> str:
    items = [
        ("总 抽 数", f'{model["total_draws"]:,}', ""),
        ("五 星", f'{model["total_five"]:,}', ""),
        ("出 货 率", f'{model["rate"]:.2f}<s>%</s>', ""),
        ("月 均 抽 数", f'{model["total_draws"] // max(len([r for r in model["rows"] if r["draws"]]), 1):,}',
         ""),
    ]
    return "".join(f'<div class="b"><div class="k">{k}</div><div class="v">{v}</div></div>'
                   for k, v, _ in items)


def _rows(model: dict) -> str:
    esc = _html.escape
    out = []
    for r in list(reversed(model["rows"]))[:6]:
        cls = "high" if r["rate"] >= 1.5 else ("low" if 0 < r["rate"] < 0.8 else "")
        rate = f'{r["rate"]:.2f}%' if r["draws"] else "—"
        out.append(f'<div class="tr"><div class="c1">{esc(r["month"])}</div>'
                   f'<div class="c2">{r["draws"]:,}</div>'
                   f'<div class="c3">{r["five"] or "—"}</div>'
                   f'<div class="c4 {cls}">{rate}</div></div>')
    return "".join(out)


def timeline_html(model: dict) -> str:
    esc = _html.escape
    bars, axis = _bars(model)
    note = "逐抽精确到天" if model["exact"] else "按卡池开卡时间归月（近似）"
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {
        "SPAN": esc(model["span"]),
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
    if not data:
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
