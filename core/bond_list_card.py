# -*- coding: utf-8 -*-
"""从者羁绊卡：按羁绊等级分行的从者头像墙（默认只看羁绊 10 及以上）。

布局：每档羁绊一节（15 → 1），节内 9 个头像一行手工切行，
不用 ``flex-wrap``（pytakumi 对 wrap 的处理不可靠）。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import card_time, player_identity, render, store
from .class_icons import icon_name

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "bond_list_card.html"
WIDTH, BLEED, MARGIN = 1080, 40, 8


def _layout(n: int) -> tuple[int, int]:
    """按展示人数决定头像边长与每行个数。"""
    n = int(n or 0)
    if n < 50:
        return 100, 9
    if n < 100:
        return 86, 10
    if n < 200:
        return 74, 12
    return 64, 13


def _cells(items: list, size: int, cols: int) -> str:
    esc = _html.escape
    icon_size = max(18, round(size * 0.24))
    font = 10.5 if size >= 86 else 9.5
    badge_font = 11.5 if size >= 86 else 10.5
    out = []
    for it in items:
        cls = str(it.get("cls") or "").lower()
        icon = (f'<div class="cic" style="width:{icon_size}px;height:{icon_size}px">'
                f'<img src="../assets/{icon_name(cls, it.get("rarity"))}"></div>') if cls else ""
        rank = it.get("rank") or 0
        rank_max = it.get("rank_max")
        badge = f"{rank}/{rank_max}" if rank_max else (str(rank) if rank else "")
        badge_html = (f'<div class="bd" style="font-size:{badge_font}px">{esc(badge)}</div>'
                      if badge else "")
        out.append(
            f'<div class="cell" style="width:{size}px;height:{size}px">'
            f'<img style="width:{size}px;height:{size}px" src="../assets/{it["face"]}">{icon}'
            f'{badge_html}'
            f'<div class="nm" style="font-size:{font}px">{esc(it["name"])}</div></div>')
    rows = ["".join(out[i:i + cols]) for i in range(0, len(out), cols)]
    return "".join(f'<div class="wrow">{r}</div>' for r in rows)


def _body(model: dict) -> str:
    esc = _html.escape
    if not model or model.get("missing"):
        return '<div class="grid"><div class="empty">还没有羁绊数据</div></div>'
    if not model["groups"]:
        return ('<div class="grid"><div class="empty">'
                '还没有羁绊 10 及以上的从者</div></div>')
    size, cols = _layout(model.get("shown") or 0)
    out = []
    for g in model["groups"]:
        out.append(
            f'<div class="sec"><div class="bar"></div>'
            f'<div class="t">羁绊 {g["rank"]}</div><div class="line"></div>'
            f'<div class="n">{len(g["items"])} 位</div></div>'
            f'<div class="grid">{_cells(g["items"], size, cols)}</div>')
    return "".join(out)


def _chips(model: dict) -> str:
    esc = _html.escape
    items = [
        (f'持有 <b>{model["owned"]}</b> 位', ""),
        (f'羁绊 10+ <b>{model["ten_plus"]}</b> 位', "hot"),
        (f'羁绊未满 <b>{int(model.get("ten_plus_unfull") or 0)}</b> 位', ""),
        (f'最高 <b>羁绊 {model["max_rank"]}</b>', ""),
        (f'本次展示 <b>{model["shown"]}</b> 位', "hot" if model.get("capped") else ""),
    ]
    if model.get("cls_cn"):
        items.append((f'职阶 <b>{esc(model["cls_cn"])}</b>', "hot"))
    return "".join(f'<div class="chip {c}">{t}</div>' for t, c in items)


def _span(model: dict) -> str:
    base = "全部有羁绊记录的从者" if model.get("show_all") else "只显示羁绊 10 及以上"
    if model.get("cls_cn"):
        base = f"{model['cls_cn']} · " + base
    return base + "　·　按羁绊等级分行，同档内稀有度高在前"


def _note(model: dict) -> str:
    """只保留「超过上限被省略」的提示；不再输出操作说明。"""
    if not model or model.get("missing") or not model.get("capped"):
        return ""
    omitted = max(0, int(model.get("total") or 0) - int(model.get("shown") or 0))
    return f"另有 {omitted} 骑未展示（仅展示前 {model['limit']} 骑）"


def bond_list_html(model: dict) -> str:
    esc = _html.escape
    html = TEMPLATE.read_text(encoding="utf-8")
    scope = esc(model.get("cls_cn") or "") if model else ""
    today, data_at, stale = card_time.labels((model or {}).get("saved_at"))
    for key, val in {
        "SCOPE": f" · {scope}" if scope else "",
        "SPAN": esc(_span(model or {})),
        "TODAY": today,
        "DATA_AT": data_at,
        "DATA_CLS": "warn" if stale else "",
        "CHIPS": _chips(model or {}),
        "BODY": _body(model),
        "OWNER": player_identity.block((model or {}).get("owner"), show_push=False),
        "NOTE_BLOCK": (f'<div class="note">{esc(_note(model))}</div>'
                       if _note(model) else ""),
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"羁绊卡模板还有未填充占位符：{left[:3]}")
    return html


async def get_bond_list_png(model: dict, quality: str = "std") -> bytes | None:
    if not model or model.get("missing") or not model.get("groups"):
        return None
    html = bond_list_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"bondlist_{key}.img"
    if path.is_file():
        return path.read_bytes()
    if not render.available():
        return None

    from ..card import fetch

    mapping = {}
    owner = model.get("owner") or {}
    if owner.get("face") and owner.get("face_url"):
        mapping[owner["face"]] = owner["face_url"]
    for g in model["groups"]:
        for it in g["items"]:
            mapping[it["face"]] = it["face_url"]
    images = await asyncio.to_thread(fetch.remote_images, mapping, 4) if mapping else None
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("bondlist_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
