# -*- coding: utf-8 -*-
"""冠位助战卡片的公共 HTML：7 席一行，头像 + 冠位图标 + 宝具/等级/昵称 + 携带礼装。"""
from __future__ import annotations

import html as _html

PER_ROW = 7

# 冠位职阶图标：与阵容卡同一套 Atlas ClassIcons（class1_{id}.png）
GRAND_CLASS_ID = {
    "saber": 10001, "archer": 10002, "lancer": 10003, "rider": 10004,
    "caster": 10005, "assassin": 10006, "berserker": 10007, "shielder": 10008,
    "ruler": 10009, "alterego": 10010, "avenger": 10011, "mooncancer": 10023,
    "foreigner": 10025, "pretender": 10028,
}
GRAND_ICON = "https://static.atlasacademy.io/JP/ClassIcons/class1_{}.png"


def _esc(v) -> str:
    return _html.escape("" if v is None else str(v))


def _name(name, limit: int = 8) -> str:
    s = str(name or "").strip()
    return s if len(s) <= limit else s[:limit] + "…"


def icon_for(g: dict) -> tuple[str, str]:
    """冠位职阶图标（名称, URL）；没有冠位 id 时退回普通职阶图标。"""
    cls = str(g.get("cls") or "").lower()
    gid = GRAND_CLASS_ID.get(cls)
    if gid:
        return f"grandcls_{gid}.png", GRAND_ICON.format(gid)
    return str(g.get("icon") or ""), str(g.get("icon_url") or "")


def _ce_icons(ces) -> str:
    icons = []
    for c in (ces or [])[:3]:
        face = _esc(c.get("face") or "")
        if face:
            icons.append(f'<img src="../assets/{face}">')
        else:
            icons.append('<i class="noimg"></i>')
    return "".join(icons) if icons else '<span class="gnone">无礼装</span>'


def _card(g: dict) -> str:
    face = _esc(g.get("face") or "")
    icon, _ = icon_for(g)
    icon = _esc(icon)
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
        f'<div class="gces">{_ce_icons(g.get("ces"))}</div>'
        f'</div>'
    )


def cards_html(grand) -> str:
    cards = [_card(g) for g in (grand or []) if isinstance(g, dict)]
    if not cards:
        return '<div class="gempty">未设置冠位编队</div>'
    rows = ["".join(cards[i:i + PER_ROW]) for i in range(0, len(cards), PER_ROW)]
    return "".join(f'<div class="grow">{r}</div>' for r in rows)
