# -*- coding: utf-8 -*-
"""旅程记录卡：把 ``model["journey"]`` 渲染成一张 1080 宽的纵向图。

版式是「起点 / 从者 / 主线 / 冠位」四段，暗蓝星空 + 金色标题；
不照搬官方小程序页的分享/跳转按钮。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import card_time, grand_view, player_identity, render, store
from . import player_identity

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "journey_card.html"
WIDTH, BLEED, MARGIN = 1080, 40, 8


JOURNEY_SOURCE_ORDER = ("游戏登录快照", "fgo-wiki", "Atlas Academy API")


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


def _push_block(p: dict, gender: object = None) -> str:
    p = p or {}
    face = str(p.get("face") or "") or player_identity.master_face_for(gender)
    pic = (f'<div class="fav-pic"><img src="../assets/{_esc(face)}"></div>'
           if face else '<div class="fav-pic"><div class="noimg"></div></div>')
    if not p:
        return (f'<div class="fav">{pic}<div class="fav-nm">未设置中意从者</div>'
                '<div class="fav-meta">在游戏内设置后显示</div></div>')
    bond = p.get("bond")
    np = p.get("np")
    meta = (f'Lv.{_esc(p.get("lv") or "—")}　·　羁绊 {_esc(bond if bond is not None else "—")}'
            f'　·　宝具 {_esc(np if np else "—")}')
    return (f'<div class="fav">{pic}'
            f'<div class="fav-nm">{_esc(p.get("name") or "未知")}</div>'
            f'<div class="fav-meta">{meta}</div></div>')


def _grand_block(grand: list[dict], art_override: dict | None = None) -> str:
    # 旅程卡用竖卡版：9 席一排（7 常规 + EX1/EX2），卡框来自解包素材
    return grand_view.cards_html_board(grand, art_override)
def journey_html(model: dict, fallback: dict | None = None, art_override: dict | None = None) -> str:
    model = model or {}
    j = model.get("journey") or {}
    fallback = fallback or {}
    base = model.get("base") or {}
    today, as_of, old = card_time.labels(model.get("_saved_at"))
    stale = ""
    if not j:
        stale = ('<div class="stale">旅程数据是旧版快照：发 fgo刷新 后可查看'
                 '持有总数 / 百级 / 主线进度。</div>')
    elif j.get("owned") is None:
        stale = '<div class="stale">部分数据未能计算（本地从者库不可用），发 fgo刷新 重试。</div>'

    main = j.get("main") or {}
    push = j.get("push") or model.get("push") or {}
    grand = model.get("grand") or []
    sources = [JOURNEY_SOURCE_ORDER[0]]
    if main or push or grand:
        sources.append(JOURNEY_SOURCE_ORDER[1])
    if (push.get("face_url") or any(g.get("face_url") or g.get("icon_url") for g in grand)):
        sources.append(JOURNEY_SOURCE_ORDER[2])
    main_title = "未知"
    if main.get("war"):
        war = str(main["war"])
        parts = war.split()
        main_title = " ".join(parts[:2]) if len(parts) >= 3 else war

    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {
        "NAME": player_identity.name_html(model),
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
        "PUSH": _push_block(j.get("push") or model.get("push") or {}, model.get("gender")),
        "MAIN_TITLE": _esc(main_title),
        "GRAND": _grand_block(grand, art_override),
        "GRAND_CSS": grand_view.BOARD_CSS,
        "SOURCES": _esc("・".join(sources)),
        "STALE": stale,
        "TODAY": _esc(today),
        "AS_OF": _esc(as_of or "上次同步"),
        "DATA_CLS": "warn" if old else "",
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
        gname, gurl = grand_view.art_for(g)
        if gname and gurl:
            mapping[gname] = gurl
        gname, gurl = grand_view.icon_for(g)
        if gname and gurl:
            mapping[gname] = gurl
        for c in (g.get("ces") or []):
            if isinstance(c, dict):
                if c.get("face"):
                    mapping[c["face"]] = c.get("face_url") or ""
                cname, curl = grand_view.ce_art_for(c)
                if cname and curl:
                    mapping[cname] = curl
    from ..card import fetch

    images = await asyncio.to_thread(fetch.remote_images, mapping, 4) if mapping else {}
    # 最终再临（b@2）素材缺失 → 该席回退一破（a@1）后重渲染
    grand_list = [g for g in (model.get("grand") or []) if isinstance(g, dict)]
    missing = {}
    for i, g in enumerate(grand_list):
        name = grand_view.art_for(g)[0]
        if name and f"../assets/{name}" not in (images or {}):
            fname, furl = grand_view.art_fallback(g)
            if fname and furl:
                missing[i] = fname
                mapping[fname] = furl
    if missing:
        images = await asyncio.to_thread(fetch.remote_images, mapping, 4)
        html = journey_html(model, fallback, art_override=missing)
        key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
        path = folder / f"journey_{key}.img"
        if path.is_file():
            return path.read_bytes()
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
