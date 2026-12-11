# -*- coding: utf-8 -*-
"""从者等级卡：百级从者按 120 / 101–119 / 100 分节的头像墙。

版式沿用 ``bond_list_card.html``：9 个一行手工切行，不用 flex-wrap；
头像左上职阶图标、右上 Lv 徽章、底部名字。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import card_time, player_identity, render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "servant_levels_card.html"
WIDTH, BLEED, MARGIN = 1080, 30, 8
COLS = 9


def _tier(rarity: int) -> str:
    r = int(rarity or 0)
    return "gold" if r >= 4 else ("silver" if r == 3 else "bronze")


def _cells(items: list) -> str:
    esc = _html.escape
    out = []
    for it in items:
        cls = str(it.get("cls") or "").lower()
        tier = _tier(it.get("rarity"))
        suffix = "" if tier == "gold" else f"_{tier}"
        icon = (f'<div class="cic"><img src="../assets/cls_{cls}{suffix}.png"></div>'
                if cls else "")
        out.append(
            f'<div class="cell"><img src="../assets/{it["face"]}">{icon}'
            f'<div class="lv">Lv.{int(it["lv"])}</div>'
            f'<div class="nm">{esc(it["name"])}</div></div>')
    rows = ["".join(out[i:i + COLS]) for i in range(0, len(out), COLS)]
    return "".join(f'<div class="wrow">{r}</div>' for r in rows)


def _body(model: dict) -> str:
    if not model or model.get("missing"):
        return '<div class="grid"><div class="empty">从者数据还没同步</div></div>'
    if not model.get("groups"):
        return '<div class="grid"><div class="empty">还没有 100 级及以上的从者</div></div>'
    out = []
    for g in model["groups"]:
        out.append(
            f'<div class="sec"><div class="bar"></div>'
            f'<div class="t">{_html.escape(g["label"])}</div><div class="line"></div>'
            f'<div class="n">{len(g["items"])} 位</div></div>'
            f'<div class="grid">{_cells(g["items"])}</div>')
    return "".join(out)


def _chips(model: dict) -> str:
    if not model or model.get("missing"):
        return ""
    esc = _html.escape
    items = [
        (f'百级 <b>{model["total"]}</b> 位', "hot"),
        (f'120 <b>{model["count_120"]}</b> 位', ""),
        (f'101–119 <b>{model["count_101_119"]}</b> 位', ""),
        (f'100 <b>{model["count_100"]}</b> 位', ""),
        (f'最高 <b>Lv.{model["max_level"]}</b>', ""),
    ]
    if model.get("capped"):
        items.append((f'本次展示 <b>{model["shown"]}</b> 位', "hot"))
    return "".join(f'<div class="chip {c}">{t}</div>' for t, c in items)


def _span(model: dict) -> str:
    return "百级及以上　·　120 / 101–119 / 100 分节　·　同等级按职阶排序"


def _note(model: dict) -> str:
    parts = ["默认只显示 100 级及以上；fgo我的从者 与 fgo我的百级从者 同输出"]
    if model.get("capped"):
        parts.append(f"只展示前 {model['limit']} 位")
    if model.get("unmatched"):
        parts.append(f"{model['unmatched']} 位未匹配图鉴（NPC/未同步），已跳过")
    return "　·　".join(parts)


def card_html(model: dict) -> str:
    esc = _html.escape
    note_top = ""
    if model and not model.get("missing"):
        note_top = "100–120 级"
    today, data_at, stale = card_time.labels((model or {}).get("saved_at"))
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {
        "SPAN": esc(_span(model or {})),
        "TODAY": today,
        "DATA_AT": data_at,
        "DATA_CLS": "warn" if stale else "",
        "NOTE_TOP": esc(note_top),
        "CHIPS": _chips(model or {}),
        "BODY": _body(model),
        "OWNER": player_identity.block((model or {}).get("owner")),
        "NOTE": esc(_note(model or {})),
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"从者等级卡模板还有未填充占位符：{left[:3]}")
    return html


async def get_servant_levels_png(model: dict, quality: str = "std") -> bytes | None:
    if not model or model.get("missing") or not model.get("groups"):
        return None
    html = card_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"svtlv_{key}.img"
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
        for stale in folder.glob("svtlv_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
