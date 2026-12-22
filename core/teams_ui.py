# -*- coding: utf-8 -*-
"""阵容卡（HTML 版 v4）。

设计要点（来自实测反馈）：
- 每支队伍一个**带边框的面板**，队与队之间有明显分格；
- 画面明确分两种模式：
  - **普通阵容**（全部队伍都没有冠位从者）：头像 + 礼装（每席最多 1 张）；
  - **支持冠位从者**（任意队伍有 `grandSvt`）：统一改用竖版立绘框（`NarrowFigure`），
    冠位从者用冠位框并固定展示 3 个礼装槽位（1/3 为普通礼装，2 为羁绊礼装；
    空槽显示灰底「无礼装要求」）；普通从者用置灰框、固定 1 个礼装槽位，
    无礼装时该 1 槽显示灰底「无礼装要求」；等级/技能追加技能/礼装同框；
    样式对齐旅程记录卡的冠位编队；
- 每从者一竖列：职阶图标 + 宝具数 + 星级 + 名字 + 等级/技能/追加；
- 面板高度按模式/礼装数量自适应，不留大片空白；
- 点赞用 card/assets/teams/thumb_up.png，作者名带「作者：」前缀；
- 追加技能用 / 分隔（1/0/0/1/1/0），不再粘成一串。
"""
from __future__ import annotations

from .stars import span as _star_span

import asyncio
import hashlib
from datetime import datetime
from pathlib import Path

from . import render, store
from .class_icons import icon_name

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "teams_card2.html"
CARD_ASSETS = PKG / "card" / "assets"
TEAM_ASSETS = CARD_ASSETS / "teams"
CLASS_ASSETS = PKG / "assets"

FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"
CE_FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"
CE_ART = "https://static.atlasacademy.io/JP/CharaGraph/{0}/{0}a.png"
# 旅程记录卡同款：窄立绘 + 最终再临兜底 + EquipFaces 横版礼装
ART_NARROW = "https://static.atlasacademy.io/JP/NarrowFigure/{0}/{0}@0.png"
ART_FALLBACK = "https://static.atlasacademy.io/JP/CharaGraph/{0}/{0}b@2.png"
CE_ROW_ART = "https://static.atlasacademy.io/JP/EquipFaces/f_{}0.png"
GRAND_ICON = "https://static.atlasacademy.io/JP/ClassIcons/class1_{}.png"
MC_ICON = "https://static.atlasacademy.io/JP/MysticCode/{}.png"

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


def is_grand_mode(model: dict) -> bool:
    """整张阵容图是否按「支持冠位从者」模式出图（任一队伍有冠位从者即启用）。"""
    return any(bool(s.get("grand")) for t in (model.get("teams") or [])
               for s in (t.get("seats") or []))


def display_ces(seat: dict, grand_mode: bool) -> list[dict]:
    """本席展示的礼装：支持冠位从者模式下冠位从者 3 张，其余 1 张。"""
    limit = 3 if (grand_mode and seat.get("grand")) else 1
    return [c for c in (seat.get("ces") or [])[:limit]
            if isinstance(c, dict) and int(c.get("id") or 0)]


def slot_ces(seat: dict, grand_mode: bool) -> list[dict | None]:
    """固定礼装槽位数组：冠位席 3 槽（槽 2 为羁绊礼装，空槽 None），普通席 1 槽。"""
    if not grand_mode:
        return [display_ces(seat, False)[0] if display_ces(seat, False) else None]
    if seat.get("grand"):
        sample = display_ces(seat, True)
        by: dict[int, dict] = {}
        for i, c in enumerate(sample):
            slot = int(c.get("slot") or i + 1)
            if 1 <= slot <= 3 and slot not in by:
                by[slot] = c
        return [by.get(1), by.get(2), by.get(3)]
    sample = display_ces(seat, True)
    return [sample[0] if sample else None]


def _is_bond(ce: dict, sid: int) -> bool:
    cid = int(ce.get("id") or 0)
    return bool(ce.get("bond")) or _is_bond_ce(cid, sid)


def _ce_badge(ce: dict, sid: int, bond: bool | None = None) -> str:
    if bond is None:
        bond = _is_bond(ce, sid)
    if bond:
        return "Lv80"                       # 羁绊礼装恒 80 级
    return f'Lv{int(ce.get("lv") or 0)}'


def _seat_head(seat: dict) -> dict:
    sid = int(seat.get("svt") or seat.get("svt_id") or 0)
    rarity = int(seat.get("rarity") or 0)
    tier = _tier(rarity)
    grand = bool(seat.get("grand"))
    icon = (f"grandcls_{int(seat.get('grand_cls') or 0)}.png" if grand
            and seat.get("grand_cls") else icon_name(seat.get("cls_key"), tier=tier))
    return {
        "sid": sid, "rarity": rarity, "tier": tier, "grand": grand, "icon": icon,
        "name": _esc(seat.get("name") or ""),
        "np": int(seat.get("np") or 0),
        "np_cls": "max" if int(seat.get("np") or 0) >= 5 else "plain",
        "lv": int(seat.get("lv") or 0),
        "stars": _star_span(rarity),
        "skills": _num(seat.get("skills"), 3) or "-",
        "append": _num(seat.get("append"), 5),
        "tag": '<span class="bk">后备</span>' if seat.get("backup") else "",
    }


def _seat_text(seat: dict, w: int, h: dict, include_meta: bool = True) -> str:
    """星级 / 名字；普通模式还带 等级 / 技能（冠位模式这些移入立绘框）。"""
    out = (f'<div class="stars {h["tier"]}">{h["stars"]}</div>'
           f'<div class="nm" style="width:{w}px">{h["name"]}</div>')
    if include_meta:
        out += (f'<div class="lvl">{"冠位 " if h["grand"] else ""}Lv{h["lv"]}</div>'
                f'<div class="sk">{h["skills"]}'
                + (f'　追{h["append"]}' if any(seat.get("append") or []) else "") + '</div>')
    return out


def _skill_line(seat: dict, h: dict) -> str:
    parts = []
    skills_txt = _num(seat.get("skills"), 3)
    if skills_txt:
        parts.append(skills_txt)
    if any(seat.get("append") or []):
        parts.append("追" + h["append"])
    return "　".join(parts)


def _info_html(sk_line: str, lv: int, w: int, bottom: int = 0) -> str:
    lv_fs = max(11, min(16, int(round(w * 0.103))))
    sk_fs = max(8, min(10.5, round(w * 0.066, 1)))
    return (f'<div class="ginfo" style="bottom:{bottom}px">'
            f'<div class="glv" style="font-size:{lv_fs}px">Lv{lv}</div>' +
            (f'<div class="gskills" style="font-size:{sk_fs}px">{_esc(sk_line)}</div>'
             if sk_line else "") + '</div>')


def _normal_seat_html(seat: dict, x: int, y: int, w: int, ce_h: int,
                      ce_src: dict | None = None) -> str:
    """普通模式一席：头像（框内下方叠等级/技能）→ 紧接礼装（与头像同宽的长方形）
    → 星级/名字；没有礼装时星级/名字紧接头像。
    """
    h = _seat_head(seat)
    ces = display_ces(seat, False)
    ce_html = ""
    if ces:
        ce = ces[0]
        cid = int(ce.get("id") or 0)
        src_name = (ce_src or {}).get(cid) or f"ceface_{cid}.png"
        bond = _is_bond(ce, h["sid"])
        mb = bool(ce.get("mb")) or bond
        icons = ('<img class="gbond" src="../assets/grand/bond_ce.png">' if bond else "") + \
                ('<img class="gbstar" src="../assets/grand/ce_mb_star.png">' if mb else "")
        ce_html = (
            f'<div class="ce" style="top:{w}px;width:{w}px;height:{ce_h}px">'
            f'<img src="../assets/{src_name}" style="width:{w}px;height:{ce_h}px">'
            f'{icons}<span class="clv">{_ce_badge(ce, h["sid"], bond=bond)}</span></div>')
    stack_h = w + (ce_h if ces else 0)
    sk_line = _skill_line(seat, h)
    out = (f'<div class="seat" style="left:{x}px;top:{y}px;width:{w}px">'
           f'<div class="nwrap" style="width:{w}px;height:{stack_h}px">'
           f'<div class="av" style="width:{w}px;height:{w}px">'
           f'<img class="face" src="../assets/face_{h["sid"]}.png" style="width:{w}px;height:{w}px">'
           f'<div class="cl"><img src="../assets/{h["icon"]}"></div>'
           f'<div class="np {h["np_cls"]}">宝{h["np"]}</div>'
           f'{_info_html(sk_line, h["lv"], w)}</div>'
           f'{ce_html}</div>'
           f'<div class="nend" style="top:{stack_h + 4}px;width:{w}px">'
           f'<div class="stars {h["tier"]}">{h["stars"]}</div>'
           f'<div class="nm" style="width:{w}px">{h["name"]}</div></div>'
           '</div>')
    return out


def _grand_seat_html(seat: dict, x: int, y: int, w: int, frame_h: int,
                     ce_row_h: int, art_src: dict | None = None,
                     ce_src: dict | None = None) -> str:
    """支持冠位从者模式的一席：竖版立绘框 + 框内 等级/技能/固定礼装槽。

    冠位从者：蓝白冠位框 + 固定 3 槽（1/2/3，第 2 槽为羁绊礼装；空槽灰底占位）；
    普通从者：置灰框 + 固定 1 槽；无礼装时该槽显示灰底「无礼装要求」。
    """
    h = _seat_head(seat)
    art_name = (art_src or {}).get(h["sid"]) or f"art_{h['sid']}_n.png"
    art = (f'<img class="art" src="../assets/{_esc(art_name)}" '
           f'style="width:{w}px;height:{frame_h}px">') if art_name else ""
    slots = slot_ces(seat, True)
    items = []
    for slot_no, ce in enumerate(slots, 1):
        if ce is None:
            items.append(
                f'<div class="gce gempty-ce" style="width:{w}px;height:{ce_row_h}px">'
                f'<span>无礼装要求</span></div>')
            continue
        cid = int(ce.get("id") or 0)
        src_name = (ce_src or {}).get(cid) or f"ceface_{cid}.png"
        bond = _is_bond(ce, h["sid"]) or (h["grand"] and slot_no == 2)
        mb = bool(ce.get("mb")) or bond
        if bond and h["grand"] and slot_no == 2 and seat.get("grand_bond_skill_change"):
            bond_icon = '<span class="gbond gnp">NP</span>'
        elif bond:
            bond_icon = '<img class="gbond" src="../assets/grand/bond_ce.png">'
        else:
            bond_icon = ""
        icons = bond_icon + ('<img class="gbstar" src="../assets/grand/ce_mb_star.png">' if mb else "")
        items.append(
            f'<div class="gce" style="width:{w}px;height:{ce_row_h}px">'
            f'<img src="../assets/{src_name}" style="width:{w}px;height:{ce_row_h}px">'
            f'{icons}<span class="clv">{_ce_badge(ce, h["sid"], bond=bond)}</span></div>')
    ce_band_h = len(slots) * ce_row_h + max(0, len(slots) - 1) * 2
    ce_html = f'<div class="ces" style="height:{ce_band_h}px">{"".join(items)}</div>'
    sk_line = _skill_line(seat, h)
    info = _info_html(sk_line, h["lv"], w, ce_band_h)
    out = (f'<div class="seat" style="left:{x}px;top:{y}px;width:{w}px">'
           f'<div class="gw{" gd" if h["grand"] else " plain"}" '
           f'style="width:{w}px;height:{frame_h}px">'
           f'{art}'
           f'<div class="cl"><img src="../assets/{h["icon"]}"></div>'
           f'<div class="np {h["np_cls"]}">宝{h["np"]}</div>{h["tag"]}'
           f'{info}{ce_html}</div>'
           + _seat_text(seat, w, h, include_meta=False) + '</div>')
    return out


def _seat_html(seat: dict, x: int, y: int, ce_top: int, w: int,
               ce_w: int, ce_h: int, ce_src: dict | None = None, *,
               grand_mode: bool = False, art_src: dict | None = None,
               frame_h: int = 0, ce_row_h: int = 0) -> str:
    """一个从者一列；宽高由本队人数算出来的 w 决定。"""
    if grand_mode:
        return _grand_seat_html(seat, x, y, w, frame_h, ce_row_h,
                                art_src=art_src, ce_src=ce_src)
    return _normal_seat_html(seat, x, y, w, ce_h, ce_src)


GAP = 18
CE_TOP = 186
MC_W = 170
TEXT_H = 80                             # 旧常量保留兼容
GRAND_TEXT_H = 46                       # 冠位模式：仅框下 星级/名字 两行
NORMAL_END_H = 42                       # 普通模式：头像/礼装下 星级/名字两行


def _layout(team: dict, grand_mode: bool = False) -> dict:
    """按人数/模式算这一队的图块尺寸、位置、面板高度。"""
    seats = (team.get("seats") or [])[:6]
    n = max(len(seats), 1)
    mc = team.get("mc") or {}
    avail = 1000 - 76 - (MC_W if mc.get("name") else 0)
    w = int(min(150, max(92, (avail - (n - 1) * GAP) / n)))
    xs = [76 + i * (w + GAP) for i in range(n)]     # 靠左排，不居中
    if grand_mode:
        frame_h = int(round(w * 2.8))               # 竖版立绘框
        ce_row_h = int(round(w / 2.2))              # EquipFaces 约 2.2:1
        height = 52 + frame_h + GRAND_TEXT_H + 22
        return {"seats": seats, "n": n, "w": w, "xs": xs, "mc": mc,
                "frame_h": frame_h, "ce_row_h": ce_row_h,
                "height": height, "ce_top": frame_h}
    ce_w = w                                # 普通模式：礼装与头像同宽
    ce_h = int(round(w / 2.2))              # EquipFaces 横图长方形
    max_stack = max((w + (ce_h if display_ces(s, False) else 0)
                     for s in seats), default=w)
    height = 52 + max_stack + 4 + NORMAL_END_H + 22
    return {"seats": seats, "n": n, "w": w, "xs": xs, "mc": mc,
            "ce_w": ce_w, "ce_h": ce_h, "max_ce": 1 if any(display_ces(s, False) for s in seats) else 0,
            "ce_top": w, "height": height, "frame_h": 0, "ce_row_h": 0}


def _team_html(team: dict, top: int, ce_src: dict | None = None, *,
               grand_mode: bool = False, art_src: dict | None = None) -> tuple[str, int]:
    lay = _layout(team, grand_mode)
    seats, xs, w = lay["seats"], lay["xs"], lay["w"]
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
        parts.append(_seat_html(
            seat, xs[i], top + 52, lay["ce_top"], w,
            lay.get("ce_w", 0), lay.get("ce_h", 0), ce_src,
            grand_mode=grand_mode, art_src=art_src,
            frame_h=lay["frame_h"], ce_row_h=lay["ce_row_h"]))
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


def build_html(model: dict, ce_src: dict | None = None,
               art_src: dict | None = None, grand_mode: bool | None = None) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    teams = model.get("teams") or []
    if grand_mode is None:
        grand_mode = is_grand_mode(model)
    gap = 18
    parts, y = [], 0
    for t in teams:
        html, h = _team_html(t, y, ce_src, grand_mode=grand_mode, art_src=art_src)
        parts.append(html)
        y += h + gap
    title = "日服前瞻" if model.get("preview") else ("当前活动" if model.get("auto") else "")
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
        "MODE_CLASS": "grand" if grand_mode else "normal",
        "MODE_LABEL": "支持冠位从者" if grand_mode else "普通阵容",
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
    for fp in (CLASS_ASSETS / name, CARD_ASSETS / name, TEAM_ASSETS / name):
        if fp.is_file():
            try:
                return fp.read_bytes()
            except OSError:
                return None
    return None


def face_map(model: dict) -> dict[str, str]:
    """普通模式所需远程素材：头像、礼装方图、御主礼装、冠位职阶图标。"""
    out: dict[str, str] = {}
    for t in model.get("teams") or []:
        for s in t.get("seats") or []:
            sid = int(s.get("svt") or s.get("svt_id") or 0)
            if sid:
                out[f"face_{sid}.png"] = FACE.format(sid)
            if s.get("grand") and s.get("grand_cls"):
                out[f"grandcls_{int(s['grand_cls'])}.png"] = GRAND_ICON.format(int(s["grand_cls"]))
            for c in display_ces(s, False):
                cid = int(c.get("id") or 0)
                out[f"ceface_{cid}.png"] = CE_ROW_ART.format(cid)
        mc = t.get("mc") or {}
        mid = int(mc.get("id") or 0)
        if mid:
            out[f"mc_{mid}.png"] = mc.get("icon_url") or MC_ICON.format(mid)
    return out


def grand_map(model: dict) -> dict[str, str]:
    """支持冠位从者模式所需远程素材：立绘、EquipFaces 横图礼装、冠位职阶图标、御主礼装。"""
    out: dict[str, str] = {}
    for t in model.get("teams") or []:
        for s in t.get("seats") or []:
            sid = int(s.get("svt") or s.get("svt_id") or 0)
            if sid:
                out[f"art_{sid}_n.png"] = ART_NARROW.format(sid)
            if s.get("grand") and s.get("grand_cls"):
                out[f"grandcls_{int(s['grand_cls'])}.png"] = GRAND_ICON.format(int(s["grand_cls"]))
            for c in display_ces(s, True):
                cid = int(c.get("id") or 0)
                out[f"ceface_{cid}.png"] = CE_ROW_ART.format(cid)
        mc = t.get("mc") or {}
        mid = int(mc.get("id") or 0)
        if mid:
            out[f"mc_{mid}.png"] = mc.get("icon_url") or MC_ICON.format(mid)
    return out


async def _grand_assets(model: dict, card_fetch) -> tuple[dict, dict, dict]:
    """拉取冠位模式素材并处理立绘/礼装满破缺失兜底。"""
    images = await asyncio.to_thread(card_fetch.remote_images, grand_map(model), 6)
    fb: dict[str, str] = {}
    for t in model.get("teams") or []:
        for s in t.get("seats") or []:
            sid = int(s.get("svt") or s.get("svt_id") or 0)
            if sid and f"../assets/art_{sid}_n.png" not in images:
                fb[f"art_{sid}_f.png"] = ART_FALLBACK.format(sid)
            for c in display_ces(s, True):
                cid = int(c.get("id") or 0)
                if f"../assets/ceface_{cid}.png" not in images:
                    fb[f"ce_{cid}.png"] = CE_FACE.format(cid)
    if fb:
        images.update(await asyncio.to_thread(card_fetch.remote_images, fb, 6))
    art_src: dict[int, str] = {}
    ce_src: dict[int, str] = {}
    faces: dict[str, str] = {}
    for t in model.get("teams") or []:
        for s in t.get("seats") or []:
            sid = int(s.get("svt") or s.get("svt_id") or 0)
            if not sid:
                continue
            if f"../assets/art_{sid}_n.png" in images:
                art_src[sid] = f"art_{sid}_n.png"
            elif f"../assets/art_{sid}_f.png" in images:
                art_src[sid] = f"art_{sid}_f.png"
            else:
                art_src[sid] = f"face_{sid}.png"
                if f"../assets/face_{sid}.png" not in images:
                    faces[f"face_{sid}.png"] = FACE.format(sid)
            for c in display_ces(s, True):
                cid = int(c.get("id") or 0)
                if f"../assets/ceface_{cid}.png" in images:
                    ce_src[cid] = f"ceface_{cid}.png"
                else:
                    ce_src[cid] = f"ce_{cid}.png"
    if faces:
        images.update(await asyncio.to_thread(card_fetch.remote_images, faces, 6))
    return images, art_src, ce_src


async def get_png(model: dict, quality: str = "std") -> bytes | None:
    if not render.available() or not model.get("teams"):
        return None
    # 6 队以上 hd PNG 会到 4~5MB（base64 有截断风险），改同分辨率 WebP
    if quality == "hd" and len(model.get("teams") or []) >= 6:
        quality = "std"
    try:
        from ..card import fetch as card_fetch
    except ImportError:
        from card import fetch as card_fetch

    grand_mode = is_grand_mode(model)
    art_src: dict | None = None
    if grand_mode:
        images, art_src, ce_src = await _grand_assets(model, card_fetch)
    else:
        images = await asyncio.to_thread(card_fetch.remote_images, face_map(model), 6)
        ce_src = {}
        fb = {}
        for t0 in model.get("teams") or []:
            for s0 in t0.get("seats") or []:
                for c0 in display_ces(s0, False):
                    cid0 = int(c0.get("id") or 0)
                    if not cid0:
                        continue
                    if f"../assets/ceface_{cid0}.png" in images:
                        ce_src[cid0] = f"ceface_{cid0}.png"
                    else:
                        ce_src[cid0] = f"ce_{cid0}.png"
                        fb[f"ce_{cid0}.png"] = CE_FACE.format(cid0)
        if fb:
            images.update(await asyncio.to_thread(card_fetch.remote_images, fb, 6))
    html = build_html(model, ce_src, art_src=art_src, grand_mode=grand_mode)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    d = store.file("cards")
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"team_{key}.img"
    if path.is_file():
        return path.read_bytes()
    # 职阶图标是随包本地素材，要显式喂给渲染器（否则画成空圆）
    cls_names = {"thumb_up.png"}
    for t in model.get("teams") or []:
        for s0 in t.get("seats") or []:
            if not grand_mode and s0.get("grand") and s0.get("grand_cls"):
                continue                     # 冠位图标走远程
            if grand_mode and s0.get("grand") and s0.get("grand_cls"):
                continue                     # 冠位图标走远程；普通席位仍用本地
            cls_names.add(icon_name(s0.get("cls_key"), tier=_tier(int(s0.get("rarity") or 0))))
    for nm in cls_names:
        blob = _local(nm)
        if blob:
            images[f"../assets/{nm}"] = blob
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, bleed=40, margin=8)
    try:
        path.write_bytes(png)
        for stale in d.glob("team_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
