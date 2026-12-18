# -*- coding: utf-8 -*-
"""年终总结卡：把 :func:`core.summary.build` 的模型渲染成一张 1080 宽的回顾图。

版式与时间轴卡同一套暗金主题；五星墙按 10 列一行手工切行，
不用 ``flex-wrap``（pytakumi 对 wrap 的处理不可靠）。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import card_time, render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "summary_card.html"
WIDTH, BLEED, MARGIN = 1080, 40, 8
BAR_H = 236
COLS = 9


def _bars(model: dict) -> tuple[str, str]:
    esc = _html.escape
    bars, axis = [], []
    for r in model["rows"]:
        hd = max(3, round(BAR_H * r["draws"] / model["max_draws"])) if r["draws"] else 3
        hf = max(3, round(BAR_H * r["five"] / model["max_five"])) if r["five"] else 3
        d_lab = f'{r["draws"]:,}' if r["draws"] else "—"
        f_lab = str(r["five"]) if r["five"] else "—"
        bars.append(
            f'<div class="col"><div class="pair">'
            f'<div class="bcol"><div class="nd{" dim" if not r["draws"] else ""}">{d_lab}</div>'
            f'<div class="bar qz" style="height:{hd}px"></div></div>'
            f'<div class="bcol"><div class="nf{" dim" if not r["five"] else ""}">{f_lab}</div>'
            f'<div class="bar fs" style="height:{hf}px"></div></div>'
            f'</div></div>')
        axis.append(f'<div class="m{" hot" if r["draws"] else ""}">{esc(r["label"])}</div>')
    return "".join(bars), "".join(axis)


def _kpi(model: dict) -> str:
    items = [
        ("总 抽 数", f'{model["draws"]:,}<s>抽</s>', "本年度开池的卡池合计", ""),
        ("五 星 获 得", f'{model["five"]:,}<s>个</s>', f'不重复 {model["unique"]} 位', ""),
        ("出 货 率", f'{model["rate"]:.2f}<s>%</s>', "扣除福袋与自选后同口径",
         model.get("tier_style") or ""),
        ("平 均 出 货", f'{model["avg"]:.1f}<s>抽 / 五星</s>', "与上图同一口径", ""),
    ]
    out = []
    for k, v, d, style in items:
        style_attr = f' style="{style}"' if style else ""
        out.append(f'<div class="b"><div class="k">{k}</div><div class="v"{style_attr}>{v}</div>'
                   f'<div class="d">{d}</div></div>')
    return "".join(out)


def _pool_box(p: dict, title: str, hot: bool) -> str:
    esc = _html.escape
    cls = "p hot" if hot else "p"
    if not p:
        return (f'<div class="{cls}"><div class="k">{title}</div>'
                f'<div class="empty">抽数太少，不参与比较（至少 30 抽）</div></div>')
    return (f'<div class="{cls}"><div class="k">{title}</div>'
            f'<div class="nm">{esc(p["name"])}</div>'
            f'<div class="d"><b>{p["draws"]:,}</b> 抽 · <b>{p["five"]}</b> 个五星 · '
            f'出货率 <b>{p["rate"]:.2f}%</b></div></div>')


def _pools(model: dict) -> str:
    return (_pool_box(model.get("best_pool"), "最 欧 的 池", True)
            + _pool_box(model.get("worst_pool"), "最 非 的 池", False))


def _wall(model: dict) -> tuple[str, str]:
    esc = _html.escape
    wall = model.get("wall") or []
    if not wall:
        return '<div class="empty">今年还没有五星记录</div>', "0 个"
    cells = []
    for g in wall:
        cnt = int(g.get("count") or 1)
        cnt_html = f'<div class="cnt">×{cnt}</div>' if cnt > 1 else ""
        cells.append(
            f'<div class="cell"><img src="../assets/{g["face"]}">{cnt_html}'
            f'<div class="nm">{esc(g.get("name") or "")}</div></div>')
    rows = ["".join(cells[i:i + COLS]) for i in range(0, len(cells), COLS)]
    html = "".join(f'<div class="wrow">{r}</div>' for r in rows)
    shown = len(wall)
    total = int(model.get("wall_total") or shown)
    uniq = int(model.get("unique") or shown)
    note = (f'{total} 个五星 · {uniq} 位'
            + (f' · 显示前 {shown}' if uniq > shown else ""))
    return html, note


def _note(model: dict) -> str:
    esc = _html.escape
    parts = [f'福袋 {model["bag_times"]} 次（命中 {model["bag_five"]} 个五星'
             + (f'，另有 {model["unknown_n"]} 个未定位' if model.get("unknown_n") else "")
             + "）"]
    if model.get("self_n"):
        parts.append(f'自选 / 赠送 {model["self_n"]} 个（不计入出货率）')
    if model.get("year_all"):
        parts.append(f'今年新实装五星 {model["year_mine"]}/{model["year_all"]}')
    if model.get("best_draw_month"):
        parts.append(f'最活跃 {model["best_draw_month"]}（{model["best_draws"]:,} 抽）')
    if model.get("best_five_month"):
        parts.append(f'五星最多 {model["best_five_month"]}（{model["best_five_n"]} 个）')
    parts.append("本年共抽 " + str(model.get("pools") or 0) + " 个卡池")
    return esc("　·　".join(parts))


def summary_html(model: dict) -> str:
    esc = _html.escape
    bars, axis = _bars(model)
    wall, wall_note = _wall(model)
    html = TEMPLATE.read_text(encoding="utf-8")
    if model.get("_saved_at"):
        today, data_at, stale = card_time.labels(model.get("_saved_at"))
    else:
        today, _, stale = card_time.labels(0)
        data_at = "历史存档"
    for key, val in {
        "TITLE": esc(model["title"]),
        "TODAY": today,
        "DATA_AT": data_at,
        "DATA_CLS": "warn" if stale else "",
        "SPAN": esc(model["span"]),
        "TIER": esc(model.get("tier") or ""),
        "TIER_DESC": esc(model.get("tier_desc") or ""),
        "TIER_COLOR": model.get("tier_color") or "#D8E3F0",
        "TIER_STYLE": model.get("tier_style") or f'color:{model.get("tier_color") or "#D8E3F0"}',
        "KPI": _kpi(model),
        "BARS": bars,
        "AXIS": axis,
        "POOLS": _pools(model),
        "WALL": wall,
        "WALL_NOTE": esc(wall_note),
        "NOTE": _note(model),
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"年终总结模板还有未填充占位符：{left[:3]}")
    return html


async def get_summary_png(model: dict, quality: str = "std") -> bytes | None:
    """年度总结模型 → PNG；没数据或渲染器不可用时返回 None。"""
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

    mapping = {g["face"]: g["face_url"] for g in (model.get("wall") or [])
               if g.get("face") and g.get("face_url")}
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
