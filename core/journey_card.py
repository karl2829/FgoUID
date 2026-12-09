# -*- coding: utf-8 -*-
"""旅程记录卡：把 ``model["journey"]`` 渲染成一张 1080 宽的纵向图。

版式是「起点 / 从者 / 主线 / 冠位」四段，暗蓝星空 + 金色标题；
不照搬官方小程序页的分享/跳转按钮。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from datetime import datetime
from pathlib import Path

from . import render, store
from .db import CLASS_CN

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "journey_card.html"
WIDTH, BLEED, MARGIN = 1080, 30, 8


def _esc(v) -> str:
    return _html.escape("" if v is None else str(v))


def _num(v, dash: str = "—") -> str:
    if v is None:
        return dash
    try:
        return f"{int(v):,}"
    except (TypeError, ValueError):
        return dash


def _name(v, n: int = 7) -> str:
    s = str(v or "").strip()
    return s if len(s) <= n else s[:n] + "…"


def _push_block(p: dict) -> str:
    if not p:
        return ('<div class="push"><div class="k">推 荐 从 者</div>'
                '<div class="empty">未设置中意从者<br>在游戏内设置后，这里会显示 TA</div></div>')
    face = _esc(p.get("face") or "")
    pic = (f'<div class="pic"><img src="../assets/{face}"></div>'
           if face else '<div class="pic"><div class="noimg"></div></div>')
    bond = p.get("bond")
    np = p.get("np")
    chips = f'<div class="chip">Lv.{_esc(p.get("lv") or "?")}</div>'
    chips += f'<div class="chip">羁绊 {_esc(bond if bond is not None else "—")}</div>'
    chips += f'<div class="chip">宝具 {_esc(np if np else "—")}</div>'
    return (f'<div class="push"><div class="k">推 荐 从 者</div>'
            f'<div class="body">{pic}<div class="info">'
            f'<div class="nm">{_esc(p.get("name") or "未知")}</div>'
            f'<div class="meta">游戏内「中意从者」</div>'
            f'</div></div>'
            f'<div class="chips">{chips}</div></div>')


def _grand_block(grand: list[dict]) -> str:
    if not grand:
        return '<div class="gempty">未设置冠位编队（在游戏内编队后会显示）</div>'
    cards = []
    for g in grand:
        face = _esc(g.get("face") or "")
        icon = _esc(g.get("icon") or "")
        pic = (f'<div class="face"><img src="../assets/{face}"></div>'
               if face else '<div class="face"><div class="noimg"></div></div>')
        ico = (f'<div class="ico"><img src="../assets/{icon}"></div>'
               if icon else '<div class="ico"></div>')
        ce_n = len(g.get("ces") or [])
        raw_cls = str(g.get("cls") or "")
        cls = CLASS_CN.get(raw_cls.lower(), raw_cls)
        cards.append(
            f'<div class="gcard">{pic}<div class="row">{ico}'
            f'<div class="cls">{_esc(cls)}</div></div>'
            f'<div class="nm">{_esc(_name(g.get("name"), 8))}</div>'
            f'<div class="meta">Lv.{_esc(g.get("lv") or "?")} · 宝具 {_esc(g.get("np") or "?")}'
            + (f'<br>礼装 {ce_n}' if ce_n else '') + '</div></div>')
    rows = ["".join(cards[i:i + 5]) for i in range(0, len(cards), 5)]
    return "".join(f'<div class="grow">{r}</div>' for r in rows)


def journey_html(model: dict, fallback: dict | None = None) -> str:
    model = model or {}
    j = model.get("journey") or {}
    fallback = fallback or {}
    base = model.get("base") or {}
    as_of = ""
    try:
        ts = int(model.get("_saved_at") or 0)
        if ts:
            dt = datetime.fromtimestamp(ts)
            as_of = (dt.strftime("%H:%M") if dt.date() == datetime.now().date()
                     else dt.strftime("%Y-%m-%d %H:%M"))
    except (TypeError, ValueError):
        pass

    today = datetime.now().strftime("%Y-%m-%d")
    stale = ""
    if not j:
        stale = ('<div class="stale">旅程数据是旧版快照：发 fgo刷新 后可查看'
                 '持有总数 / 百级 / 主线进度。</div>')
    elif j.get("owned") is None:
        stale = '<div class="stale">部分数据未能计算（本地从者库不可用），发 fgo刷新 重试。</div>'

    main = j.get("main") or {}
    if main.get("war"):
        main_war = _esc(main["war"])
        main_note = f'主线任务 #{main.get("quest_id")}'
    else:
        main_war = "未知"
        main_note = ("发 fgo刷新 后更新（旧快照没有主线进度）" if not j
                     else "还没有通关主线任务")

    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {
        "NAME": _esc(model.get("name") or "未知御主"),
        "LV": _esc(model.get("lv") or "?"),
        "FRIEND_CODE": _esc(model.get("friend_code") or "未知"),
        "STONE": _num(base.get("stone")),
        "FREE_STONE": _num(base.get("free_stone")),
        "CHARGE_STONE": _num(base.get("charge_stone")),
        "START": _esc(model.get("start") or "未知"),
        "LOGIN_DAYS": _num(model.get("login_days")),
        "SEQ_DAYS": _num(model.get("seq_days")),
        "FIVE": _num(j.get("five_owned", model.get("five_owned"))),
        "LV100": _num(j.get("lv100")),
        "OWNED": _num(j.get("owned")),
        "BOND10": _num(j.get("bond10", fallback.get("bond10"))),
        "PUSH": _push_block(j.get("push") or model.get("push") or {}),
        "MAIN_WAR": main_war,
        "MAIN_NOTE": _esc(main_note),
        "GRAND": _grand_block(model.get("grand") or []),
        "STALE": stale,
        "TODAY": _esc(today),
        "AS_OF": _esc(as_of or "上次同步"),
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"旅程记录模板还有未填充占位符：{left[:3]}")
    return html


async def get_journey_png(model: dict, quality: str = "std",
                         fallback: dict | None = None) -> bytes | None:
    if not model:
        return None
    html = journey_html(model, fallback)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"journey_{key}.img"
    if path.is_file():
        return path.read_bytes()
    if not render.available():
        return None

    j = model.get("journey") or {}
    mapping: dict[str, str] = {}
    p = j.get("push") or model.get("push") or {}
    if p.get("face") and p.get("face_url"):
        mapping[p["face"]] = p["face_url"]
    for g in (model.get("grand") or []):
        if g.get("face") and g.get("face_url"):
            mapping[g["face"]] = g["face_url"]
        if g.get("icon") and g.get("icon_url"):
            mapping[g["icon"]] = g["icon_url"]
    from ..card import fetch

    images = await asyncio.to_thread(fetch.remote_images, mapping, 4) if mapping else None
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("journey_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
