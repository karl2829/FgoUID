# -*- coding: utf-8 -*-
"""羁绊加成礼装卡：一张礼装 → 达标从者（按职阶分组，5★/4★ 默认，``全部`` 看全）。

从者头像走 ``static.atlasacademy.io/CN/Faces``，和档案卡同一套缓存。
放不下就分页：每页最多 ``PER_PAGE`` 个头像，且尽量在「职阶」之间断开。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import render, store
from .db import bond_bonus_servants, bond_bonus_one

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "bond_card.html"
FACE_URL = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
FACE_URL_JP = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"   # 日服限定从者国服图库里没有

PER_PAGE = 72          # 每页头像上限（9 个/行 × 8 行）
COLS = 9
WIDTH, BLEED, MARGIN = 1080, 32, 8

# 中文职阶 → 资源里的图标名
CLS_KEY = {
    "剑士": "saber", "弓兵": "archer", "枪兵": "lancer", "骑兵": "rider",
    "魔术师": "caster", "暗杀者": "assassin", "狂战士": "berserker",
    "裁定者": "ruler", "复仇者": "avenger", "Alterego": "alterego",
    "MoonCancer": "mooncancer", "降临者": "foreigner", "Pretender": "pretender",
    "盾兵": "shielder", "Beast": "beast",
}
# 游戏里的职阶顺序：常规七 → 盾 → 特殊
CLS_ORDER = ["剑士", "弓兵", "枪兵", "骑兵", "魔术师", "暗杀者", "狂战士", "盾兵",
             "裁定者", "复仇者", "MoonCancer", "Alterego", "降临者", "Pretender",
             "Beast"]


def _cls_set(only) -> set:
    if not only:
        return set()
    return {only} if isinstance(only, str) else set(only)


def pages_for(ce_no: str, show_all: bool = False,
              only_cls="") -> list[list[tuple[str, list]]]:
    """把达标从者按职阶分组后切成若干页；每页是 [(职阶, [从者行…])]。"""
    rows = bond_bonus_servants(ce_no)
    want = _cls_set(only_cls)
    if want:
        rows = [r for r in rows if r["cls"] in want]
    if not show_all:
        rows = [r for r in rows if int(r["rarity"] or 0) >= 4]

    by: dict[str, list] = {}
    for r in rows:
        by.setdefault(r["cls"], []).append(r)

    pages: list[list[tuple[str, list]]] = []
    cur: list[tuple[str, list]] = []
    used = 0
    for cls in sorted(by, key=lambda c: CLS_ORDER.index(c) if c in CLS_ORDER else 99):
        items = by[cls]
        rest, first = items, True
        while rest:
            room = PER_PAGE - used
            if room <= 0:
                pages.append(cur)
                cur, used = [], 0
                room = PER_PAGE
            take = rest[:room]
            cur.append((cls if first else f"{cls}（续）", take))
            used += len(take)
            rest = rest[len(take):]
            first = False
            if rest:
                pages.append(cur)
                cur, used = [], 0
    if cur:
        pages.append(cur)
    return pages or [[]]


def model_for(ce_no: str, page: int = 0, show_all: bool = False,
              only_cls="") -> dict | None:
    ce = bond_bonus_one(ce_no)
    if not ce:
        return None
    pages = pages_for(ce_no, show_all, only_cls)
    page = max(0, min(page, len(pages) - 1))
    return {"ce": dict(ce), "pages": pages, "page": page,
            "show_all": show_all, "only_cls": only_cls, "total": len(pages)}


def _sec_html(cls: str, rows: list) -> str:
    esc = _html.escape
    key = CLS_KEY.get(cls, "saber")
    cells = "".join(
        f'<div class="cell"><img src="../assets/face_{r["svt_id"]}.png">'
        + ('<div class="jp">日服</div>' if r["jp"] else "")
        + f'<div class="nm">{esc(r["name"])}</div></div>'
        for r in rows)
    return (f'<div class="sec"><div class="bar"></div>'
            f'<img src="../assets/cls_{key}.png">'
            f'<div class="t">{esc(cls)}</div><div class="line"></div>'
            f'<div class="n">{len(rows)} 名</div></div>'
            f'<div class="grid">{cells}</div>')


def bond_html(model: dict) -> str:
    esc = _html.escape
    ce = model["ce"]
    page_secs = model["pages"][model["page"]] or []
    n_page = sum(len(rows) for _, rows in page_secs)
    total = int(ce.get("total") or 0)

    chips = [f'条件　<b>{esc(ce.get("cond") or "—")}</b>',
             f'加成　{esc(ce.get("base") or "4%")} → <b>{esc(ce.get("mx") or "20%")}</b>',
             f'达标　<b>{total}</b> 名']
    if ce.get("server") == "日服":
        chips.append('<span class="chip hot">日服限定</span>')
    if model.get("only_cls"):
        oc = model["only_cls"]
        label = oc if isinstance(oc, str) else " / ".join(oc)
        chips.append(f'只看 <b>{esc(label)}</b>')
    chips.append("全部星级" if model["show_all"] else "只显示 5★ / 4★")

    body = "".join(_sec_html(c, r) for c, r in page_secs)
    if not body:
        body = '<div class="grid"><div class="empty">这个星级段没有达标从者</div></div>'

    stat = f"第 {model['page'] + 1}/{model['total']} 页 · 本页 {n_page} 名"
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {"NAME": esc(ce["name"]), "NO": esc(ce["ce_no"]),
                     "PAGE": stat,
                     "META": "".join(f'<div class="chip">{c}</div>' for c in chips),
                     "BODY": body}.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"羁绊卡模板还有未填充占位符：{left[:3]}")
    return html


async def get_bond_png(ce_no: str, page: int = 0, show_all: bool = False,
                       quality: str = "std", only_cls="") -> tuple[bytes, dict] | None:
    from ..card import fetch

    model = model_for(ce_no, page, show_all, only_cls)
    if not model:
        return None
    html = bond_html(model)
    oc = model.get("only_cls") or ""
    sig = (f"|{WIDTH}x{BLEED}x{MARGIN}|{model['page']}|{int(show_all)}|"
           + (oc if isinstance(oc, str) else ",".join(oc)))
    key = hashlib.sha1((html + quality + sig).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"bond_{key}.img"

    if path.is_file():
        return path.read_bytes(), model
    if not render.available():
        return None

    mapping = {}
    for _, rows in model["pages"][model["page"]]:
        for r in rows:
            sid = str(r["svt_id"])
            if sid:
                url = FACE_URL_JP if r["jp"] else FACE_URL
                mapping[f"face_{sid}.png"] = url.format(sid)
    images = await asyncio.to_thread(fetch.remote_images, mapping, 3)
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("bond_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png, model
