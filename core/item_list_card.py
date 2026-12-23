# -*- coding: utf-8 -*-
"""我的道具卡：按 item_names.type 分组的持有道具网格。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import card_time, player_identity, render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "item_list_card.html"
WIDTH, BLEED, MARGIN = 1080, 40, 8
COLS = 4


def _esc(value) -> str:
    return _html.escape(str(value or ""))


def _cell(it: dict, available_icons: set[str] | None = None) -> str:
    icon = str(it.get("icon") or "")
    if icon and (available_icons is None or icon in available_icons):
        pic = f'<img src="../assets/{_esc(icon)}">'
    else:
        pic = '<div class="no">?</div>'
    return (
        '<div class="item">'
        f'<div class="ipic">{pic}</div>'
        '<div class="itx">'
        f'<div class="inm">{_esc(it.get("name"))}</div>'
        f'<div class="inum">{int(it.get("num") or 0):,}</div>'
        '</div></div>'
    )


def _grid(items: list[dict], available_icons: set[str] | None = None) -> str:
    cells = [_cell(it, available_icons) for it in items]
    rows = ["".join(cells[i:i + COLS]) for i in range(0, len(cells), COLS)]
    return "".join(f'<div class="irow">{row}</div>' for row in rows)


def _chips(model: dict) -> str:
    if model.get("missing"):
        return ""
    return (
        f'<div class="chip hot"><b>{int(model.get("categories") or 0)}</b> 类</div>'
        f'<div class="chip"><b>{int(model.get("count") or 0)}</b> 种道具</div>'
        '<div class="chip">仅数量 &gt; 0</div>'
    )


def _owner(model: dict, available_icons: set[str] | None = None) -> str:
    owner = dict(model.get("owner") or {})
    if available_icons is not None:
        face = str(owner.get("face") or "")
        if face and face not in available_icons:
            owner["face"] = ""
    return player_identity.block(owner, show_push=False)


def _body(model: dict, available_icons: set[str] | None = None) -> str:
    if model.get("missing"):
        return '<div class="grid"><div class="empty">道具数据还没同步</div></div>'
    if not model.get("groups"):
        return '<div class="grid"><div class="empty">当前没有数量大于 0 的道具</div></div>'
    out = []
    for group in model.get("groups") or []:
        items = group.get("items") or []
        out.append(
            '<div class="sec"><div class="bar"></div>'
            f'<div class="t">{_esc(group.get("label"))}</div><div class="line"></div>'
            f'<div class="n">{len(items)} 种</div></div>'
            f'<div class="grid">{_grid(items, available_icons)}</div>'
        )
    return "".join(out)


def card_html(model: dict, available_icons: set[str] | None = None) -> str:
    today, data_at, stale = card_time.labels((model or {}).get("saved_at"))
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {
        "TODAY": today,
        "DATA_AT": data_at,
        "DATA_CLS": "warn" if stale else "",
        "CHIPS": _chips(model or {}),
        "OWNER": _owner(model or {}, available_icons),
        "SPAN": "按道具类型分组　·　全量展示数量大于 0 的道具",
        "BODY": _body(model or {}, available_icons),
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"我的道具卡模板还有未填充占位符：{left[:3]}")
    return html


async def _prepare_images(model: dict) -> tuple[dict[str, str], dict[str, bytes]]:
    from ..card import fetch

    mapping: dict[str, str] = {}
    owner = model.get("owner") or {}
    face, face_url = str(owner.get("face") or ""), str(owner.get("face_url") or "")
    if face and face_url:
        mapping[face] = face_url
    for group in model.get("groups") or []:
        for it in group.get("items") or []:
            icon, url = str(it.get("icon") or ""), str(it.get("icon_url") or "")
            if icon and url:
                mapping[icon] = url
    images = await asyncio.to_thread(fetch.remote_images, mapping, 4) if mapping else {}
    available = {name for name in mapping if f"../assets/{name}" in images}
    return available, images


async def get_item_list_png(model: dict, quality: str = "std") -> bytes | None:
    if not model or model.get("missing") or not model.get("groups"):
        return None
    available, images = await _prepare_images(model)
    html = card_html(model, available_icons=available)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"items_{key}.img"
    if path.is_file():
        return path.read_bytes()
    if not render.available():
        return None
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images or None, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("items_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
