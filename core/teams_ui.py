# -*- coding: utf-8 -*-
"""阵容卡（HTML 版 v3）。

设计要点（来自实测反馈）：
- 每支队伍一个**带边框的面板**，4 队之间有明显分格
- 每个从者一**竖列**：职阶图标（按星级金/银/铜）+ 宝具数 + 星级 + 名字 + 等级/技能/追加 + 礼装小图
- 面板高度按该队礼装数量**自适应**，不留大片空白
- 点赞用 card/assets/teams/thumb_up.png，作者名带「作者：」前缀
- 冠位从者用官方冠位职阶图标 + 金框
- 追加技能用 / 分隔（1/0/0/1/1/0），不再粘成一串
"""
from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

from datetime import datetime

from . import render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "teams_card2.html"
CARD_ASSETS = PKG / "card" / "assets"
TEAM_ASSETS = CARD_ASSETS / "teams"

FACE = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
CE_FACE = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
GRAND_ICON = "https://static.atlasacademy.io/CN/ClassIcons/class1_{}.png"
MC_ICON = "https://static.atlasacademy.io/CN/MysticCode/{}.png"

SEAT_W = 126
AVATAR = 112
CE_W, CE_H = 112, 112


def _esc(s) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _tier(rarity: int) -> str:
    """职阶图标/星星配色：5-4★ 金，3★ 银，2★ 以下铜。"""
    if rarity >= 4:
        return "gold"
    return "silver" if rarity == 3 else "bronze"


def _num(values, limit: int = 5) -> str:
    out = [str(int(v or 0)) for v in (values or [])][:limit]
    return "/".join(out)


def _seat_html(seat: dict, x: int, y: int, ce_top: int, w: int, ce_w: int) -> str:
    """一个从者一列；宽高由本队人数算出来的 w 决定（缝隙不再忽大忽小）。"""
    name = _esc(seat.get("name") or "")
    np_ = int(seat.get("np") or 0)
    lv = int(seat.get("lv") or 0)
    sid = int(seat.get("svt") or seat.get("svt_id") or 0)
    cls = _esc(seat.get("cls_key") or "saber")
    rarity = int(seat.get("rarity") or 0)
    tier = _tier(rarity)
    stars = "".join("★" for _ in range(max(0, min(rarity, 5))))
    skills = _num(seat.get("skills"), 3) or "-"
    append = _num(seat.get("append"), 5)
    grand = bool(seat.get("grand"))
    icon = (f"grandcls_{int(seat.get('grand_cls') or 0)}.png" if grand
            and seat.get("grand_cls") else f"{cls}_{tier}.png")
    tag = '<span class="bk">后备</span>' if seat.get("backup") else ""
    out = (f'<div class="seat" style="left:{x}px;top:{y}px;width:{w}px">'
           f'<div class="av{"" if not grand else " gd"}" style="width:{w}px;height:{w}px">'
           f'<img src="../assets/face_{sid}.png" style="width:{w}px;height:{w}px">'
           f'<div class="cl"><img src="../assets/{icon}"></div>'
           f'<div class="np {tier}">宝{np_}</div>{tag}</div>'
           f'<div class="stars {tier}">{stars}</div>'
           f'<div class="nm" style="width:{w}px">{name}</div>'
           f'<div class="lvl">{"冠位 " if grand else ""}Lv{lv}</div>'
           f'<div class="sk">{skills}'
           + (f'　追{append}' if any(seat.get("append") or []) else "") + '</div>')
    for i, ce in enumerate((seat.get("ces") or [])[:3]):
        cid = int((ce or {}).get("id") or 0)
        if not cid:
            continue
        badge = "满破" if ce.get("mb") else f'Lv{int(ce.get("lv") or 0)}'
        cx = max(0, (w - ce_w) // 2)
        cy = ce_top + i * (ce_w + 8)
        out += (f'<div class="ce" style="left:{cx}px;top:{cy}px;width:{ce_w}px;height:{ce_w}px">'
                f'<img src="../assets/ceface_{cid}.png" style="width:{ce_w}px;height:{ce_w}px">'
                f'<span>{badge}</span></div>')
    return out + "</div>"

def _team_html(team: dict, top: int, height: int) -> str:
    seats = (team.get("seats") or [])[:6]
    mc = team.get("mc") or {}
    max_ce = max([len([c for c in (s.get("ces") or []) if (c or {}).get("id")])
                  for s in seats] or [0])
    ce_top = 214
    body_h = 52 + ce_top + max_ce * (ce_w + 8) + 26
    parts = [
        f'<div class="panel" style="top:{top}px;height:{max(height, body_h)}px"></div>',
        f'<div class="tno" style="top:{top + 16}px"><span>{team.get("idx")}</span></div>',
        f'<div class="theader" style="top:{top + 18}px">'
        f'<img src="../assets/thumb_up.png"><b>{int(team.get("up") or 0)}</b>'
        f'<span class="usr">作者：{_esc(team.get("user") or "匿名")}</span></div>',
    ]
    x0 = 76
    mc_w = 170 if mc.get("name") else 0
    avail = 1000 - x0 - mc_w
    n = max(len(seats), 1)
    gap = 18
    # 头像随人数放大/缩小：人少就大、人多就小，行内居中，避免中间空隙过大
    w = int(min(150, max(92, (avail - (n - 1) * gap) / n)))
    ce_w = int(round(w * 0.56))
    total = n * w + (n - 1) * gap
    left = x0 + max(0, (avail - total) // 2)
    xs = [left + i * (w + gap) for i in range(n)]
    for i, s in enumerate(seats):
        parts.append(_seat_html(s, xs[i], top + 52, ce_top, w, ce_w))
    if mc.get("name"):
        mx = xs[-1] + AVATAR + 24
        mid = int(mc.get("id") or 0)
        icon = f"mc_{mid}.png" if mid else ""
        parts.append(
            f'<div class="mc" style="left:{mx}px;top:{top + 56}px">'
            f'<div class="av"><img src="../assets/{icon}"></div>'
            f'<div class="nm">{_esc(mc.get("name"))[:10]}</div>'
            f'<div class="sub">Lv{int(team.get("mc_lv") or 0)}</div></div>')
    return "".join(parts)


def build_html(model: dict) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    teams = model.get("teams") or []
    gap = 18
    parts, y = [], 0
    for t in teams:
        seats = (t.get("seats") or [])[:6]
        max_ce = max([len([c for c in (s.get("ces") or []) if (c or {}).get("id")])
                      for s in seats] or [0])
        seats_n = max(len((t.get("seats") or [])[:6]), 1)
        cw = int(round(min(150, max(92, ((1000 - 76 - (170 if (t.get("mc") or {}).get("name") else 0))
                                        - (seats_n - 1) * 18) / seats_n)) * 0.56))
        h = 52 + 186 + max_ce * (cw + 8) + 26
        parts.append(_team_html(t, y, h))
        y += h + gap
    title = "日服前瞻" if model.get("preview") else ("当前活动" if model.get("auto") else "")
    max_seats = max([len((t.get("seats") or [])[:6]) for t in teams] or [1])
    has_mc = any((t.get("mc") or {}).get("name") for t in teams)
    width = 1080
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    filter_note = ""
    if model.get("svt_name"):
        filter_note = f'只看 {model.get("svt_name")} · 共 {model.get("total") or len(teams)} 队'
    repl = {
        "TITLE": _esc(model.get("name") or ""),
        "SUB": _esc(model.get("war") or ""),
        "AP": str(int(model.get("ap") or 0)),
        "COUNT": str(len(teams)),
        "TAG": _esc(title),
        "TEAMS": "".join(parts),
        "HEIGHT": str(max(y, 10)),
        "HINT": _esc(f'查操作：fgo阵容 1操作 ~ {len(teams)}操作'),
        "WIDTH": str(width),
        "NOW": _esc(now),
        "FILTER": _esc(filter_note),
    }
    for k, v in repl.items():
        tpl = tpl.replace("{{%s}}" % k, v)
    return tpl


def _local(name: str) -> bytes | None:
    for fp in (CARD_ASSETS / name, TEAM_ASSETS / name):
        if fp.is_file():
            try:
                return fp.read_bytes()
            except OSError:
                return None
    return None


def face_map(model: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    for t in model.get("teams") or []:
        for s in t.get("seats") or []:
            sid = int(s.get("svt") or s.get("svt_id") or 0)
            if sid:
                out[f"face_{sid}.png"] = FACE.format(sid)
            if s.get("grand") and s.get("grand_cls"):
                out[f"grandcls_{int(s['grand_cls'])}.png"] = GRAND_ICON.format(int(s["grand_cls"]))
            for c in s.get("ces") or []:
                cid = int((c or {}).get("id") or 0)
                if cid:
                    out[f"ceface_{cid}.png"] = CE_FACE.format(cid)
        mc = t.get("mc") or {}
        mid = int(mc.get("id") or 0)
        if mid:
            out[f"mc_{mid}.png"] = mc.get("icon_url") or MC_ICON.format(mid)
    return out


async def get_png(model: dict, quality: str = "std") -> bytes | None:
    if not render.available() or not model.get("teams"):
        return None
    html = build_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    d = store.file("cards")
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"team_{key}.img"
    if path.is_file():
        return path.read_bytes()

    from ..card import fetch as card_fetch

    images = await asyncio.to_thread(card_fetch.remote_images, face_map(model), 6)
    # 职阶图标是随包本地素材，要显式喂给渲染器（否则画成空圆）
    cls_names = {"thumb_up.png", "star_single.png"}
    for t in model.get("teams") or []:
        for s0 in t.get("seats") or []:
            if s0.get("grand") and s0.get("grand_cls"):
                continue                     # 冠位图标走远程
            cls_names.add(f"{s0.get('cls_key') or 'saber'}_"
                          f"{_tier(int(s0.get('rarity') or 0))}.png")
    for nm in cls_names:
        blob = _local(nm)
        if blob:
            images[f"../assets/{nm}"] = blob
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, bleed=26, margin=8)
    try:
        path.write_bytes(png)
        for stale in d.glob("team_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
