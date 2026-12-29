# -*- coding: utf-8 -*-
"""冠位助战卡片的公共 HTML：7 席一行，头像 + 冠位图标 + 宝具/等级/昵称 + 携带礼装。"""
from __future__ import annotations

import html as _html
import re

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
        f'<div class="gic">{ico}</div>{np_html}'
        f'<div class="glv">Lv.{_esc(lv if lv is not None else "—")}</div></div>'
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


# ---------------------------------------------------------------------------
# 竖卡版（游戏内冠位编队同款卡框）：9 席一排，108×354
# 卡框来自解包素材 assets/grand/grand_<class>_select.png；
# 额外职阶（EX1/EX2）用 grand_extra_class_select / _b 区分。
# ---------------------------------------------------------------------------
PER_ROW_TALL = 9
FRAME_DIR = "../assets/grand"
# 冠位卡片用「窄立绘」NarrowFigure（148×375，头到胯），和游戏内卡片同款；
# 个别从者没有窄立绘时回退全身立绘（CharaGraph 最终再临）
ART_URL = "https://static.atlasacademy.io/JP/NarrowFigure/{0}/{0}@0.png"
ART_URL_FALLBACK = "https://static.atlasacademy.io/JP/CharaGraph/{0}/{0}b@2.png"
ART_URL_FALLBACK2 = "https://static.atlasacademy.io/JP/CharaGraph/{0}/{0}a@1.png"

# 空席卡背用职阶纹章（assets/grand/emblems/）
# 冠位编队固定 9 席：常规七骑各 1 席 + EX 特殊职阶共 2 席。
# EX 池包含 EX1 与 EX2 的所有额外职阶（盾/尺/仇/月癌 + 丑/伪/外/兽），
# 两席不再按职阶组固定为「EX1 一席、EX2 一席」；玩家放两骑 EX2 也都能进这两席。
GRAND_SLOTS = ("saber", "archer", "lancer", "rider", "caster", "assassin",
               "berserker", "ex1", "ex2")
REGULAR_CLASSES = GRAND_SLOTS[:7]
EX_SLOTS = ("ex1", "ex2")
EX1_CLASSES = ("shielder", "shield", "ruler", "avenger", "moonCancer")
EX2_CLASSES = ("alterEgo", "pretender", "foreigner", "beast")


def _is_ex_class(cls: str) -> bool:
    c = str(cls or "")
    return c in EX1_CLASSES or c in EX2_CLASSES or c.lower().startswith("beast")


def grand_slot_of(cls: str) -> str:
    """职阶 → 冠位席组：常规七骑各自一席；所有 EX 特殊职阶统一归 ``ex`` 池（共享两席）。"""
    c = str(cls or "")
    if c in REGULAR_CLASSES:
        return c
    if _is_ex_class(c):
        return "ex"
    return c


def _empty_seat(slot: str) -> dict:
    return {"cls": "", "slot": slot, "empty": True, "np": 0, "icon": "",
            "icon_url": "", "name": "", "lv": 0, "face": "", "face_url": "",
            "art": "", "art_url": "", "skills": [], "ces": []}


def _temp_slot(used: set[str]) -> str:
    i = len(used)
    while f"x{i}" in used:
        i += 1
    return f"x{i}"


def normalize_slots(seats: list) -> list:
    """归一成固定 9 席。

    - 丢弃 ``empty=True`` 的旧模型空占位，再重新分配：占位不能占用 EX 席位；
    - 常规七骑按职阶各一席；
    - 所有 EX 职阶共用一个池，按快照顺序依次占 ex1/ex2 两席（不看旧 slot 的 ex1/ex2）；
    - 多余的畸形席位才放临时槽，正常数据始终 9 席；空席最后补卡背。
    返回新 dict，不修改入参，且重复调用幂等。
    """
    pending = []
    for raw in seats or []:
        if not isinstance(raw, dict) or raw.get("empty"):
            continue
        # 旧模型/撤下冠位后的空壳：无职阶且无名字，不能占临时席（会多出第 10 张卡）
        if not str(raw.get("cls") or "").strip() and not str(raw.get("name") or "").strip():
            continue
        d = dict(raw)
        c = str(d.get("cls") or "")
        slot = grand_slot_of(c) if c else str(d.get("slot") or "")
        if slot in EX_SLOTS or slot == "ex":
            slot = "ex"
        d["slot"] = slot
        pending.append(d)

    used: set[str] = set()
    out: list[dict] = []
    for d in pending:
        slot = d["slot"]
        if slot in REGULAR_CLASSES:
            if slot not in used:
                used.add(slot)
                out.append(d)
                continue
        elif slot == "ex":
            free = next((s for s in EX_SLOTS if s not in used), None)
            if free:
                used.add(free)
                d["slot"] = free
                out.append(d)
                continue
        elif slot and slot not in used and slot not in EX_SLOTS:
            used.add(slot)
            out.append(d)
            continue
        # 重复常规 / 第三骑 EX / 未知冲突：临时槽保证不重叠（正常数据不会走到）
        tmp = _temp_slot(used)
        used.add(tmp)
        d["slot"] = tmp
        out.append(d)

    for slot in GRAND_SLOTS:
        if slot not in used:
            out.append(_empty_seat(slot))
            used.add(slot)
    return out


CLASS_MOTIF = {
    "saber": "class_motif_saber_gold.png", "archer": "class_motif_archer_gold.png",
    "lancer": "class_motif_lancer_gold.png", "rider": "class_motif_rider_gold.png",
    "caster": "class_motif_caster_gold.png", "assassin": "class_motif_assassin_gold.png",
    "berserker": "class_motif_berserker_gold.png", "moonCancer": "class_motif_extra1_gold.png",
    "pretender": "class_motif_extra2_gold.png",
}

# 礼装用「横向小图标」EquipFaces：素材本身 150×68≈2.2:1，与礼装行 94×44 同比，
# cover 后几乎完整显示（卡面是 512×875 竖图，裁成 2:1 只能截一条）
CE_ART_URL = "https://static.atlasacademy.io/JP/EquipFaces/f_{0}0.png"


def _sid_of(g: dict) -> str:
    m = re.match(r"face_(\d+)\.png$", str(g.get("face") or ""))
    if m:
        return m.group(1)
    m = re.match(r"art_(\d+)\.png$", str(g.get("art") or ""))
    return m.group(1) if m else ""


def art_for(g: dict) -> tuple[str, str]:
    """全身立绘（文件名, URL）：优先最终再临（b@2），旧快照没有 art 字段时从 face 反推 svtId。"""
    sid = _sid_of(g)
    if not sid:
        return str(g.get("art") or ""), str(g.get("art_url") or "")
    return f"art_{sid}_n.png", ART_URL.format(sid)


def art_fallback(g: dict) -> tuple[str, str]:
    """窄立绘不存在时的兜底：全身立绘最终再临。"""
    sid = _sid_of(g)
    if not sid:
        return "", ""
    return f"art_{sid}_f.png", ART_URL_FALLBACK.format(sid)


def ce_art_for(c: dict) -> tuple[str, str]:
    """礼装横向小图标（文件名, URL）。

    统一走 ``EquipFaces``（150×68，与 94×44 的礼装行同比，基本完整显示）。
    不再优先用快照里的 ``art``/``art_url``——那是卡面竖图（512×875），
    裁成 2:1 会放大成「脸部特写」，导致新老快照显示不一致。
    """
    m = re.match(r"ce_(\d+)\.png$", str(c.get("face") or ""))
    if m:
        cid = m.group(1)
        return f"ceface_{cid}.png", CE_ART_URL.format(cid)
    return "", ""

_TALL_CLASSES = ("saber", "archer", "lancer", "rider", "caster", "assassin", "berserker")


def frame_for(g: dict, idx: int) -> str:
    cls = str(g.get("cls") or "").lower()
    if cls in _TALL_CLASSES:
        return f"grand_{cls}_select.png"
    return "grand_extra_class_select.png" if idx % 2 == 0 else "grand_extra_class_select_b.png"


def _card_tall(g: dict, idx: int) -> str:
    face = _esc(g.get("face") or "")
    icon, _ = icon_for(g)
    icon = _esc(icon)
    np_ = int(g.get("np") or 0)
    lv = g.get("lv")
    pic = (f'<img class="gf" src="../assets/{face}">' if face else '<i class="gf noimg"></i>')
    ico = f'<img src="../assets/{icon}">' if icon else ""
    np_cls = "gnp2 max" if int(np_ or 0) >= 5 else "gnp2"
    np_html = f'<div class="{np_cls}">宝具{np_}</div>' if np_ else ""
    return (
        f'<div class="gseat"><div class="gfr">'
        f'<img class="gfrbg" src="{FRAME_DIR}/{frame_for(g, idx)}">'
        f'{pic}<div class="gic">{ico}</div>{np_html}'
        f'<div class="glv2">Lv.{_esc(lv if lv is not None else "—")}</div></div>'
        f'<div class="gnm2">{_esc(_name(g.get("name")))}</div>'
        f'<div class="gces2">{_ce_icons(g.get("ces"))}</div>'
        f'</div>'
    )


def cards_html_tall(grand) -> str:
    """9 席一排的竖卡版；超过 9 席自动换行并居中。"""
    items = [(g, i) for i, g in enumerate(grand or []) if isinstance(g, dict)]
    if not items:
        return '<div class="gempty">未设置冠位编队</div>'
    cards = [_card_tall(g, i) for g, i in items]
    rows = ["".join(cards[i:i + PER_ROW_TALL]) for i in range(0, len(cards), PER_ROW_TALL)]
    return "".join(f'<div class="grow tall">{r}</div>' for r in rows)


# ---------------------------------------------------------------------------
# 棋盘版（1:1 复刻游戏内「冠位编队」）：职阶大徽记 + 全身立绘 + 技能 + 3 礼装 + Lv
# ---------------------------------------------------------------------------
_BOARD_BACKS = {c: f"grand_{c}_select.png" for c in REGULAR_CLASSES}
_EXTRA_BACKS = {"ex1": "grand_extra_class_select.png",
                "ex2": "grand_extra_class_select_b.png"}
BOARD_CARD_H = 338
BOARD_CE_H = 44
BOARD_CE_ROWS = 3

BOARD_CSS = """
/* 冠位棋盘版（档案 / 旅程共用；此样式由 core/grand_view.py::BOARD_CSS 注入） */
.grow.board{display:flex;justify-content:center;gap:14px;padding:8px 6px}
.gbs{width:98px;flex:0 0 98px}
.gbc{position:relative;width:98px;height:342px;border-radius:8px;overflow:hidden;
  background:linear-gradient(180deg,#eaf4ff,#cfe2f7 40%,#b9d3f0);
  border:2px solid #7fb2e8;
  box-shadow:0 3px 10px rgba(20,40,80,.35),inset 0 0 0 1px rgba(255,255,255,.65)}
.gbc .gbback{position:absolute;left:0;top:0;width:94px;height:338px;max-width:none;
  object-fit:cover;object-position:center;z-index:0}
.gbart{position:absolute;left:0;top:0;width:94px;height:338px;object-fit:cover;object-position:center;z-index:1}
.gic2{position:absolute;left:4px;top:4px;width:22px;height:22px;border-radius:50%;overflow:hidden;
  background:rgba(8,13,21,.80);box-shadow:inset 0 0 0 1px rgba(227,195,107,.65);z-index:3}
.gic2 img{display:block;width:22px;height:22px}
.gnp2{position:absolute;right:4px;top:4px;font-size:10px;color:#E9EFF8;
  background:rgba(8,13,21,.78);padding:0 4px;border-radius:4px;
  box-shadow:inset 0 0 0 1px rgba(255,255,255,.28);line-height:1.55;z-index:3}
.gnp2.max{color:#1d2330;background:linear-gradient(180deg,#F8EDCB,#C9A227);
  box-shadow:none;font-weight:700}
.gblv2{position:absolute;left:0;right:0;bottom:132px;height:19px;line-height:19px;text-align:center;
  font-size:12px;color:#FFE9AE;letter-spacing:.04em;z-index:3;
  background:radial-gradient(ellipse 62% 100% at 50% 50%,rgba(6,12,22,.6),rgba(6,12,22,0) 78%);
  text-shadow:0 1px 2px rgba(0,0,0,.85)}
.gbces{position:absolute;left:0;right:0;bottom:0;display:flex;flex-direction:column;gap:0;
  padding:0;z-index:2}
.gbce{position:relative;width:94px;height:44px;overflow:hidden}
.gbce.gbempty{background:linear-gradient(160deg,#13203A,#0B1322)}
.gbvac{background:linear-gradient(170deg,#16233C,#0A1120)}
.gbce img{display:block;width:100%;height:100%;object-fit:cover;object-position:center}
.gbce .gbond{position:absolute;left:2px;top:2px;width:14px;height:14px;border-radius:50%;z-index:3;
  filter:drop-shadow(0 1px 1px rgba(0,0,0,.7))}
.gbce .gbstar{position:absolute;right:2px;bottom:2px;width:14px;height:14px;z-index:2;
  filter:drop-shadow(0 1px 1px rgba(0,0,0,.7))}
"""


def card_back_for(g: dict, idx: int = 0) -> str:
    """该席位的冠位卡背文件名：常规七骑按席位，EX1/EX2 用两张额外职阶卡背。"""
    slot = str(g.get("slot") or "")
    cls = str(g.get("cls") or "").lower()
    if slot in _BOARD_BACKS:
        return _BOARD_BACKS[slot]
    if cls in _BOARD_BACKS:
        return _BOARD_BACKS[cls]
    if slot in _EXTRA_BACKS:
        return _EXTRA_BACKS[slot]
    return "grand_extra_class_select.png" if idx % 2 == 0 else "grand_extra_class_select_b.png"


def _back_img(back: str, slot_no: int | None = None) -> str:
    if not back:
        return ""
    style = ""
    if slot_no is not None:
        top = BOARD_CARD_H - (BOARD_CE_ROWS - int(slot_no) + 1) * BOARD_CE_H
        style = f' style="top:-{top}px"'
    return f'<img class="gbback" src="{FRAME_DIR}/{_esc(back)}"{style}>'


def ce_is_mb(c: dict) -> bool:
    """满破判定（渲染期统一计算）。

    1. 快照里带 `meta.limitCount`（新同步）→ 以它为准；
    2. 旧快照只有 `mb` → 用它；
    3. 羁绊礼装（`bond`）游戏里必为满破 → 直接算满破。
    """
    if c.get("bond"):
        return True
    meta = c.get("meta") or {}
    if "limitCount" in meta:
        try:
            return int(meta.get("limitCount") or 0) >= 4
        except (TypeError, ValueError):
            return False
    return bool(c.get("mb"))


def _ce_rows(g: dict, back: str = "") -> str:
    """固定三行，按槽位号排；空槽留空行并显示卡背对应区域（不能把第 3 张顶到第 2 行）。"""
    back = back or card_back_for(g)
    slots: dict[int, dict] = {}
    for i, c in enumerate(g.get("ces") or []):
        if isinstance(c, dict):
            slots[int(c.get("slot") or i + 1)] = c
    out = []
    for slot_no in (1, 2, 3):
        c = slots.get(slot_no)
        if not c:
            out.append(f'<div class="gbce gbempty">{_back_img(back, slot_no)}</div>')
            continue
        art = _esc(ce_art_for(c)[0])
        star = '<img class="gbstar" src="../assets/grand/ce_mb_star.png">' if ce_is_mb(c) else ""
        bond = '<img class="gbond" src="../assets/grand/bond_ce.png">' if c.get("bond") else ""
        if art:
            out.append(f'<div class="gbce"><img src="../assets/{art}">{bond}{star}</div>')
        else:
            out.append(f'<div class="gbce gbempty">{_back_img(back, slot_no)}{bond}{star}</div>')
    return "".join(out)


def _card_board(g: dict, idx: int, art_override: str = "") -> str:
    back = card_back_for(g, idx)
    if g.get("empty"):
        # 空席只放对应席位的完整卡背，不显示职阶纹章/宝具/等级/礼装；必须套 .gbs
        # 保持与实卡同宽，否则直接作为 .grow 的 flex 子项会被压缩成窄条。
        return (f'<div class="gbs"><div class="gbc gbvac">{_back_img(back)}</div></div>')
    art = _esc(art_override or art_for(g)[0])
    pic = f'<img class="gbart" src="../assets/{art}">' if art else ""
    icon, _ = icon_for(g)
    icon = _esc(icon)
    ico = f'<img src="../assets/{icon}">' if icon else ""
    np_ = int(g.get("np") or 0)
    np_cls = "gnp2 max" if int(np_ or 0) >= 5 else "gnp2"
    np_html = f'<div class="{np_cls}">宝具{np_}</div>' if np_ else ""
    lv = g.get("lv")
    return (
        f'<div class="gbs">'
        f'<div class="gbc">'
        f'{_back_img(back)}'
        f'{pic}'
        f'<div class="gic2">{ico}</div>'
        f'{np_html}'
        f'<div class="gblv2">{_esc(lv if lv is not None else "—")}</div>'
        f'<div class="gbces">{_ce_rows(g, back)}</div>'
        f'</div></div>'
    )


def cards_html_board(grand, art_override: dict | None = None) -> str:
    seats = [g for g in (grand or []) if isinstance(g, dict)]
    if not seats:                                   # 完全没有冠位数据 → 空态
        return '<div class="gempty">未设置冠位编队</div>'
    grand = normalize_slots(seats)
    grand.sort(key=lambda d: GRAND_SLOTS.index(d["slot"]) if d.get("slot") in GRAND_SLOTS else 99)
    items = [(g, i) for i, g in enumerate(grand)]
    ov = art_override or {}
    cards = [_card_board(g, i, ov.get(i, "")) for g, i in items]
    rows = ["".join(cards[i:i + PER_ROW_TALL]) for i in range(0, len(cards), PER_ROW_TALL)]
    return "".join(f'<div class="grow board">{r}</div>' for r in rows)
