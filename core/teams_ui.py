# -*- coding: utf-8 -*-
"""阵容卡（HTML 版）：每支队伍按实际人数排，不再固定 5 格。

旧版是 PIL 手绘，固定槽位导致「5 人阵容和 3 人阵容排版一样僵」，
而且缺头像时会画成整块蓝色。这里改成 HTML + pytakumi：
- 每队一行，从者按实际数量横向排（3~6 人）
- 头像走和从者卡同一套素材，缺图就是空槽，不会整块蓝
- 最多 8 队，一页到底，没有分页
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "teams_card2.html"

FACE = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
CE_ART = "https://static.atlasacademy.io/CN/CharaGraph/{0}/{0}a.png"
MC_ICON = "https://static.atlasacademy.io/CN/MysticCode/{}.png"


def _esc(s) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _seat_html(seat: dict, x: int, y: int) -> str:
    """一个从者 = 一列：职阶图标 + 宝具数 + 星级 + 名字 + 等级/技能 + 礼装。"""
    name = _esc(seat.get("name") or "")
    np_ = int(seat.get("np") or 0)
    lv = int(seat.get("lv") or 0)
    sid = int(seat.get("svt") or seat.get("svt_id") or 0)
    face = _esc(seat.get("face") or f"face_{sid}.png")
    cls = _esc(seat.get("cls_key") or "saber")
    rarity = int(seat.get("rarity") or 0)
    stars = "".join("★" for _ in range(max(0, min(rarity, 5))))
    skills = "/".join(str(int(x)) for x in (seat.get("skills") or [])[:3])
    append = [int(x or 0) for x in (seat.get("append") or [])][:5]
    app = ("　追" + "".join(str(a) for a in append)) if any(append) else ""
    tag = '<span class="bk">后备</span>' if seat.get("backup") else ""
    grand = '<span class="grand">冠位</span>' if seat.get("grand") else ""
    out = (f'<div class="seat" style="left:{x}px;top:{y}px">'
           f'<div class="av"><img src="../assets/{face}">'
           f'<div class="cl"><img src="../assets/cls_{cls}.png"></div>'
           f'<div class="np">宝{np_}</div>{tag}</div>'
           f'<div class="stars">{stars}</div>'
           f'<div class="nm">{name}</div>'
           f'<div class="lvl">{grand}Lv{lv}</div>'
           f'<div class="sk">{skills}{app}</div>')
    ce_top = 216
    for i, ce in enumerate((seat.get("ces") or [])[:3]):
        cid = int((ce or {}).get("id") or 0)
        if not cid:
            continue
        badge = "满破" if ce.get("mb") else f'Lv{int(ce.get("lv") or 0)}'
        out += (f'<div class="ce" style="top:{ce_top + i * 92}px">'
                f'<img src="../assets/ceart_{cid}.png"><span>{badge}</span></div>')
    return out + "</div>"

def _team_html(team: dict, row_top: int) -> str:
    seats = team.get("seats") or []
    mc = team.get("mc") or {}
    parts = [
        f'<div class="tno" style="top:{row_top + 8}px">'
        f'<span class="n">{team.get("idx")}</span></div>',
        f'<div class="tmeta" style="top:{row_top + 8}px">'
        f'<span class="up">👍 {int(team.get("up") or 0)}</span>'
        + (f'<span class="usr">{_esc(team.get("user"))}</span>' if team.get("user") else "")
        + f'</div>',
    ]
    seat_w = 152
    x = 60
    for i, s in enumerate(seats[:6]):
        parts.append(_seat_html(s, x + i * seat_w, row_top + 30))
    # 御主礼装放最后
    if mc.get("name"):
        mx = x + len(seats[:6]) * seat_w + 10
        icon = mc.get("icon") or (f"mc_{int(mc.get('id') or 0)}.png" if mc.get("id") else "")
        mc_name = _esc(mc.get("name"))[:9]
        parts.append(
            f'<div class="mc" style="left:{mx}px;top:{row_top + 34}px">'
            f'<div class="av"><img src="../assets/{_esc(icon)}"></div>'
            f'<div class="nm">{mc_name}</div>'
            f'<div class="sub">Lv{int(team.get("mc_lv") or 0)}</div></div>')
    return "".join(parts)


def build_html(model: dict) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    teams = model.get("teams") or []
    row_h = 524
    body = "".join(_team_html(t, i * row_h) for i, t in enumerate(teams))
    height = len(teams) * row_h + 8
    title = "日服前瞻" if model.get("preview") else ("当前活动" if model.get("auto") else "")
    repl = {
        "TITLE": _esc(model.get("name") or ""),
        "SUB": _esc(model.get("war") or ""),
        "AP": str(int(model.get("ap") or 0)),
        "COUNT": str(len(teams)),
        "TAG": _esc(title),
        "TEAMS": body,
        "HEIGHT": str(height),
        "HINT": _esc(f'查操作：fgo阵容 1操作 ~ {len(teams)}操作'),
    }
    for k, v in repl.items():
        tpl = tpl.replace("{{%s}}" % k, v)
    return tpl


def face_map(model: dict) -> dict[str, str]:
    """头像/礼装/礼装图标的 URL 映射（交给渲染器下载）。"""
    out: dict[str, str] = {}
    for t in model.get("teams") or []:
        for s in t.get("seats") or []:
            sid = int(s.get("svt") or s.get("svt_id") or 0)
            if sid:
                out[f"face_{sid}.png"] = FACE.format(sid)
            for c in s.get("ces") or []:
                cid = int((c or {}).get("id") or 0)
                if cid:
                    out[f"ceart_{cid}.png"] = CE_ART.format(cid)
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

    import asyncio

    images = await asyncio.to_thread(card_fetch.remote_images, face_map(model), 6)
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
