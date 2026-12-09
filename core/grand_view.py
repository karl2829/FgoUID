# -*- coding: utf-8 -*-
"""冠位助战卡片的公共 HTML：7 席一行，头像 + 冠位图标 + 宝具/等级/昵称 + 携带礼装。"""
from __future__ import annotations

import html as _html

PER_ROW = 7


def _esc(v) -> str:
    return _html.escape("" if v is None else str(v))


def _name(name, limit: int = 8) -> str:
    s = str(name or "").strip()
    return s if len(s) <= limit else s[:limit] + "…"


def _ce_icons(ces) -> str:
    icons = []
    for c in (ces or [])[:3]:
        face = _esc(c.get("face") or "")
        if face:
            icons.append(f'<img src="../assets/{face}">')
        else:
            icons.append('<i class="noimg"></i>')
    if not icons:
        return '<span class="gnone">无</span>'
    return "".join(icons)


def _card(g: dict) -> str:
    face = _esc(g.get("face") or "")
    icon = _esc(g.get("icon") or "")
    np_ = int(g.get("np") or 0)
    lv = g.get("lv")
    pic = (f'<img src="../assets/{face}">' if face else '<i class="noimg"></i>')
    ico = (f'<img src="../assets/{icon}">' if icon else "")
    np_html = f'<div class="gnp">宝具{np_}</div>' if np_ else ""
    return (
        f'<div class="gcard"><div class="gface">{pic}'
        f'<div class="gic">{ico}</div>{np_html}</div>'
        f'<div class="glv">Lv.{_esc(lv if lv is not None else "—")}</div>'
        f'<div class="gnm">{_esc(_name(g.get("name")))}</div>'
        f'<div class="gces"><span class="glab">礼装</span>{_ce_icons(g.get("ces"))}</div>'
        f'</div>'
    )


def cards_html(grand) -> str:
    cards = [_card(g) for g in (grand or []) if isinstance(g, dict)]
    if not cards:
        return '<div class="gempty">未设置冠位编队</div>'
    rows = ["".join(cards[i:i + PER_ROW]) for i in range(0, len(cards), PER_ROW)]
    return "".join(f'<div class="grow">{r}</div>' for r in rows)
