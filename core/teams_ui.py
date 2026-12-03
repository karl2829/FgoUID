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
CE_ART = "https://static.atlasacademy.io/CN/CharaGraph/{0}/{0}a.png"
_bond_ids: set[int] | None = None


def _is_bond_ce(ce_id: int, svt_id: int = 0) -> bool:
    """是不是羁绊礼装（羁绊礼装在游戏里恒定 80 级）。"""
    global _bond_ids
    if _bond_ids is None:
        try:
            from .db import _conn

            con = _conn()
            try:
                _bond_ids = {int(r[0]) for r in con.execute("SELECT ce_id FROM bond_ce")}
            finally:
                con.close()
        except Exception:
            _bond_ids = set()
    return int(ce_id) in _bond_ids
CE_FACE = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
CE_ART = "https://static.atlasacademy.io/CN/CharaGraph/{0}/{0}a.png"
_bond_ids: set[int] | None = None


def _is_bond_ce(ce_id: int, svt_id: int = 0) -> bool:
    """是不是羁绊礼装（羁绊礼装在游戏里恒定 80 级）。"""
    global _bond_ids
    if _bond_ids is None:
        try:
            from .db import _conn

            con = _conn()
            try:
                _bond_ids = {int(r[0]) for r in con.execute("SELECT ce_id FROM bond_ce")}
            finally:
                con.close()
        except Exception:
            _bond_ids = set()
    return int(ce_id) in _bond_ids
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


def _seat_html(seat: dict, x: int, y: int, ce_top: int, w: int,
               ce_w: int, ce_h: int, ce_src: dict | None = None) -> str:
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
    ces = [c for c in (seat.get("ces") or [])[:3] if int((c or {}).get("id") or 0)]
    for i, ce in enumerate(ces):
        cid = int(ce.get("id") or 0)
        # 羁绊礼装固定 80 级（游戏里就是满级，快照里可能记成 1 级）
        if _is_bond_ce(cid, int(seat.get("svt") or 0)):
            badge = "Lv80"                      # 羁绊礼装恒 80 级
        else:
            badge = f'Lv{int(ce.get("lv") or 0)}' + ("·满" if ce.get("mb") else "")
        cy = ce_top + i * (ce_h + 8)
        src_name = (ce_src or {}).get(cid) or f"ceart_{cid}.png"
        out += (f'<div class="ce" style="left:0;top:{cy}px;width:{ce_w}px;height:{ce_h}px">'
                f'<img src="../assets/{src_name}" style="width:{ce_w}px;height:{ce_h}px">'
                f'<span>{badge}</span></div>')
    return out + "</div>"

GAP = 18
CE_TOP = 186
MC_W = 170


def _layout(team: dict) -> dict:
    """按人数算这一队的头像尺寸 / 位置 / 面板高度。"""
    seats = (team.get("seats") or [])[:6]
    n = max(len(seats), 1)
    mc = team.get("mc") or {}
    avail = 1000 - 76 - (MC_W if mc.get("name") else 0)
    w = int(min(150, max(92, (avail - (n - 1) * GAP) / n)))
    ce_w = w                               # 礼装宽度与头像一致
    ce_h = int(round(w * 0.62))            # 高度再压一档
    xs = [76 + i * (w + GAP) for i in range(n)]     # 靠左排，不居中
    max_ce = max([len([c for c in (s.get("ces") or []) if (c or {}).get("id")])
                  for s in seats] or [0])
    ce_top = w + 80                     # 头像 + 星级/名字/等级/技能 四行
    height = 52 + ce_top + max_ce * (ce_h + 8) + 22
    return {"seats": seats, "n": n, "w": w, "ce_w": ce_w, "ce_h": ce_h, "xs": xs,
            "max_ce": max_ce, "ce_top": ce_top, "height": height, "mc": mc}


def _team_html(team: dict, top: int, ce_src: dict | None = None) -> tuple[str, int]:
    lay = _layout(team)
    seats, xs, w, ce_w = lay["seats"], lay["xs"], lay["w"], lay["ce_w"]
    mc = lay["mc"]
    h = lay["height"]
    parts = [
        f'<div class="panel" style="top:{top}px;height:{h}px"></div>',
        f'<div class="tno" style="top:{top + 16}px"><span>{team.get("idx")}</span></div>',
        f'<div class="theader" style="top:{top + 18}px">'
        f'<img src="../assets/thumb_up.png"><b>{int(team.get("up") or 0)}</b>'
        f'<span class="usr">作者：{_esc(team.get("user") or "匿名")}</span></div>',
    ]
    for i, seat in enumerate(seats):
        parts.append(_seat_html(seat, xs[i], top + 52, lay["ce_top"], w,
                                lay["ce_w"], lay["ce_h"], ce_src))
    if mc.get("name"):
        mx = 1000 - 130
        mid = int(mc.get("id") or 0)
        icon = f"mc_{mid}.png" if mid else ""
        parts.append(
            f'<div class="mc" style="left:{mx}px;top:{top + 56}px">'
            f'<div class="av"><img src="../assets/{icon}"></div>'
            f'<div class="nm">{_esc(mc.get("name"))}</div>'
            f'<div class="sub">Lv{int(team.get("mc_lv") or 0)}</div></div>')
    return "".join(parts), h


def build_html(model: dict, ce_src: dict | None = None) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    teams = model.get("teams") or []
    gap = 18
    parts, y = [], 0
    for t in teams:
        html, h = _team_html(t, y, ce_src)
        parts.append(html)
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


def _crop_ce_images(images: dict) -> dict:
    """礼装图：完整显示整张画，不再裁中间。

    做法：用原画铺满做模糊背景，再把完整原画等比缩进中间 →
    既能看清整张礼装，又不会因为裁切只看到「中间一块」。
    """
    try:
        from io import BytesIO

        from PIL import Image, ImageFilter
    except Exception:
        return images
    W, H = 300, 186
    out = dict(images)
    for key, blob in list(images.items()):
        if "/ceart_" not in key:
            continue
        try:
            im = Image.open(BytesIO(blob)).convert("RGB")
        except Exception:
            continue
        # 背景：等比铺满 + 模糊压暗
        bg = im.copy()
        scale = max(W / bg.width, H / bg.height)
        bg = bg.resize((int(bg.width * scale) + 1, int(bg.height * scale) + 1), Image.LANCZOS)
        left = (bg.width - W) // 2
        top = (bg.height - H) // 2
        bg = bg.crop((left, top, left + W, top + H)).filter(ImageFilter.GaussianBlur(9))
        bg = Image.eval(bg, lambda v: int(v * 0.55))
        # 前景：完整画等比缩进
        fg = im.copy()
        k = min(W / fg.width, H / fg.height)
        fg = fg.resize((max(1, int(fg.width * k)), max(1, int(fg.height * k))), Image.LANCZOS)
        bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
        buf = BytesIO()
        bg.save(buf, format="PNG")
        out[key] = buf.getvalue()
    return out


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
                    out[f"ceart_{cid}.png"] = CE_ART.format(cid)
                    out[f"ceface_{cid}.png"] = CE_FACE.format(cid)
        mc = t.get("mc") or {}
        mid = int(mc.get("id") or 0)
        if mid:
            out[f"mc_{mid}.png"] = mc.get("icon_url") or MC_ICON.format(mid)
    return out


async def get_png(model: dict, quality: str = "std") -> bytes | None:
    if not render.available() or not model.get("teams"):
        return None
    from ..card import fetch as card_fetch

    images = await asyncio.to_thread(card_fetch.remote_images, face_map(model), 6)
    # 礼装原画是竖版：按显示比例居中裁切后再喂给渲染器，避免拉伸变形
    images = await asyncio.to_thread(_crop_ce_images, images)

    # 原画没下下来（个别老礼装 404/超时）就退回方图，避免渲染成文件名文字
    ce_src = {}
    for t0 in model.get("teams") or []:
        for s0 in t0.get("seats") or []:
            for c0 in s0.get("ces") or []:
                cid0 = int((c0 or {}).get("id") or 0)
                if not cid0:
                    continue
                if f"../assets/ceart_{cid0}.png" in images:
                    ce_src[cid0] = f"ceart_{cid0}.png"
                elif f"../assets/ceface_{cid0}.png" in images:
                    ce_src[cid0] = f"ceface_{cid0}.png"
    html = build_html(model, ce_src)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    d = store.file("cards")
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"team_{key}.img"
    if path.is_file():
        return path.read_bytes()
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
