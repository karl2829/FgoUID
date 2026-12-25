# -*- coding: utf-8 -*-
"""我的通关卡：按通关次数从高到低展示前 20 个副本。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import card_time, player_identity, render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "quest_clear_card.html"
WIDTH, BLEED, MARGIN = 1080, 40, 8


def _esc(value) -> str:
    return _html.escape(str(value or ""))


def _chips(model: dict) -> str:
    if model.get("missing"):
        return ""
    return (
        f'<div class="chip hot">通关副本 <b>{int(model.get("total") or 0):,}</b> 个</div>'
        f'<div class="chip">本次展示 <b>{int(model.get("shown") or 0)}</b> 个</div>'
        f'<div class="chip">最高 <b>{int(model.get("max_n") or 0):,}</b> 次</div>'
    )


def _body(model: dict) -> str:
    if model.get("missing"):
        return '<div class="empty">通关数据还没同步</div>'
    rows = model.get("rows") or []
    if not rows:
        return '<div class="empty">还没有通关记录</div>'
    out = []
    for r in rows:
        rank = int(r.get("rank") or 0)
        if 1 <= rank <= 3:
            rk = f'<div class="rk"><img src="../assets/rank_{rank}.png"></div>'
        else:
            rk = f'<div class="rk">{rank}</div>'
        war = str(r.get("war") or "").strip()
        war_html = f'<div class="l2">{_esc(war)}</div>' if war else ""
        out.append(
            '<div class="q">'
            f'{rk}'
            '<div class="mid">'
            '<div class="l1">'
            f'<span class="ty">{_esc(r.get("type_label") or "副本")}</span>'
            f'<span class="nm">{_esc(r.get("name"))}</span>'
            '</div>'
            f'{war_html}'
            '</div>'
            f'<div class="n">{int(r.get("n") or 0):,}<s> 次</s></div>'
            '</div>'
        )
    return "".join(out)


def _events_html(model: dict) -> str:
    events = model.get("events") or []
    if not events:
        return ""
    out = []
    for ev in events:
        cells = []
        for c in ev.get("classes") or []:
            label = str(c.get("short") or c.get("name") or c.get("key") or "")
            cells.append(
                '<div class="ec">'
                f'<div class="ec-n">{_esc(label)}</div>'
                f'<div class="ec-v">{int(c.get("count") or 0):,}</div>'
                '</div>')
        out.append(
            '<div class="ev">'
            '<div class="ev-h">'
            f'<div class="ev-t">{_esc(ev.get("title") or ev.get("key") or "特殊战历")}</div>'
            f'<div class="ev-total">合计 {int(ev.get("clears") or 0):,} 次</div>'
            '</div>'
            f'<div class="ev-cls">{"".join(cells)}</div>'
            '</div>')
    return '<div class="events">' + "".join(out) + '</div>'


def card_html(model: dict) -> str:
    today, data_at, stale = card_time.labels((model or {}).get("saved_at"))
    owner = (model or {}).get("owner") or {}
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {
        "TODAY": today,
        "DATA_AT": data_at,
        "DATA_CLS": "warn" if stale else "",
        "OWNER": player_identity.block(owner, show_push=False),
        "CHIPS": _chips(model or {}),
        "BODY": _body(model or {}),
        "EVENTS": _events_html(model or {}),
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"我的通关卡模板还有未填充占位符：{left[:3]}")
    return html


async def get_png(model: dict, quality: str = "std") -> bytes | None:
    if not model or model.get("missing") or not model.get("rows"):
        return None
    html = card_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"quests_{key}.img"
    if path.is_file():
        return path.read_bytes()
    if not render.available():
        return None
    from ..card import fetch as card_fetch

    mapping = {}
    owner = model.get("owner") or {}
    if owner.get("face") and owner.get("face_url"):
        mapping[owner["face"]] = owner["face_url"]
    images = await asyncio.to_thread(card_fetch.remote_images, mapping, 4) if mapping else None
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("quests_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
