# -*- coding: utf-8 -*-
"""从者素材需求/规划卡：四段素材 +（可选）个人持有对比。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import card_time, player_identity, render, stars as _stars, store
from .servant_material import fmt_qp

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "servant_material_card.html"
WIDTH, BLEED, MARGIN = 1080, 40, 8
PUBLIC_FOOT = "数据来源　fgo-wiki・Atlas Academy API　｜　版权所有　TYPE-MOON / FGO PROJECT"
PERSONAL_FOOT = ("数据来源　游戏登录快照・fgo-wiki・Atlas Academy API"
                 "　｜　版权所有　TYPE-MOON / FGO PROJECT")


def _esc(value) -> str:
    return _html.escape(str(value or ""), quote=True)


def _icon_asset(tile: dict) -> str:
    url = str(tile.get("icon") or "")
    if not url:
        return ""
    try:
        iid = int(tile.get("id") or 0)
    except (TypeError, ValueError):
        iid = 0
    return f"matitem_{iid}_{hashlib.sha1(url.encode()).hexdigest()[:6]}.png"


def _tile_html(tile: dict, available: set[str]) -> str:
    asset = _icon_asset(tile)
    if asset and asset in available:
        pic = f'<img src="../assets/{_esc(asset)}">'
    else:
        pic = '<div class="no">?</div>'
    if tile.get("is_qp"):
        num = fmt_qp(tile.get("amount"))
    else:
        num = f"×{int(tile.get('amount') or 0):,}"
    own = ""
    cls = ""
    if tile.get("owned") is not None:
        owned = int(tile.get("owned") or 0)
        ok = bool(tile.get("enough"))
        cls = " ok" if ok else " bad"
        mark = "✓" if ok else "✗"
        shown = fmt_qp(owned) if tile.get("is_qp") else f"{owned:,}"
        own = f'<span class="own {cls[1:]}">持 {shown} {mark}</span>'
    return (
        f'<div class="tile{cls}">'
        f'<div class="ic">{pic}</div>'
        '<div class="tx">'
        f'<div class="nm">{_esc(tile.get("name"))}</div>'
        f'<div class="num">{_esc(num)}</div>'
        f'{own}'
        '</div></div>'
    )


def _row_html(row: dict, available: set[str], total: bool = False) -> str:
    tile_list = list(row.get("tiles") or [])
    if total:
        tiles = "".join(_tile_html(t, available) for t in tile_list)
        return (
            '<div class="stage total">'
            f'<div class="slabel">{_esc(row.get("label"))}</div>'
            f'<div class="tiles">{tiles}</div></div>'
        )
    qp = next((t for t in tile_list if t.get("is_qp")), None)
    mats = [t for t in tile_list if not t.get("is_qp")]
    mats_html = "".join(_tile_html(t, available) for t in mats)
    qp_cls = ""
    if qp and qp.get("owned") is not None:
        qp_cls = " ok" if qp.get("enough") else " bad"
    qp_html = (f'<div class="qpcell{qp_cls}">{_tile_html(qp, available)}</div>'
               if qp else "")
    return (
        '<div class="stage">'
        f'<div class="slabel">{_esc(row.get("label"))}</div>'
        f'<div class="tiles">{mats_html}</div>{qp_html}</div>'
    )


def _section_html(section: dict, available: set[str]) -> str:
    sub = str(section.get("sub") or "")
    parts = [
        '<div class="sec"><div class="sec-h"><div class="bar"></div>'
        f'<div class="t">{_esc(section.get("title"))}</div>'
        + (f'<div class="sub">{_esc(sub)}</div>' if sub else "")
        + '<div class="line"></div></div>'
    ]
    rows = section.get("rows") or []
    if rows:
        parts.append('<div class="stage-grid">')
        for row in rows:
            parts.append(_row_html(row, available))
        parts.append("</div>")
    if section.get("total"):
        parts.append(_row_html(section["total"], available, total=True))
    if not rows and not section.get("total"):
        parts.append(f'<div class="empty">{_esc(section.get("empty") or "暂无素材需求数据")}</div>')
    parts.append("</div>")
    return "".join(parts)


def _owner_for_render(owner: dict | None, available: set[str]) -> dict:
    out = dict(owner or {})
    face = str(out.get("face") or "")
    face_url = str(out.get("face_url") or "")
    if face_url and face:
        local = (PKG / "assets" / face).is_file()
        if face not in available and not local:
            out["face"] = str(out.get("master_face") or "")
            out["face_url"] = ""
    return out


def _stamp(model: dict) -> str:
    if not model.get("personal_ready"):
        return ""
    today, data_at, stale = card_time.labels(model.get("saved_at"))
    return (
        '<div class="stamp">'
        f'<div class="when">{_esc(today)}</div>'
        f'<div class="at{" warn" if stale else ""}">个人道具截至 {_esc(data_at)}</div>'
        '</div>'
    )


def _hero_name_size(name: str, compact: bool) -> int:
    n = len(name or "")
    if not n:
        return 38
    return max(22, min(38, int((450 if compact else 780) / n)))


def _servant_html(servant: dict, available: set[str],
                  owner: dict | None = None) -> str:
    cls_icon = str(servant.get("class_icon") or "cls_unknown.png")
    face = str(servant.get("face") or "")
    face_ok = bool(face and face in available)
    if face_ok:
        face_img = f'<img src="../assets/{_esc(face)}">'
        top = [f'<img class="clsm" src="../assets/{_esc(cls_icon)}">']
    else:
        face_img = f'<img class="fallback" src="../assets/{_esc(cls_icon)}">'
        top = []
    if servant.get("cno") is not None:
        top.append(f'<span class="no">No.{int(servant["cno"])}</span>')
    if servant.get("rarity"):
        top.append(_stars.span(servant.get("rarity"), "font-size:23px"))
    tags = []
    if servant.get("jp_only"):
        tags.append('<span class="tag hot">日服先行</span>')
    if servant.get("region_note"):
        tags.append(f'<span class="tag region">{_esc(servant["region_note"])}</span>')
    tags_html = f'<div class="htags">{"".join(tags)}</div>' if tags else ""
    jp = (f'<div class="hero-jp">{_esc(servant.get("name_jp"))}</div>'
          if servant.get("name_jp") else "")
    name = str(servant.get("name") or "")
    name_size = _hero_name_size(name, compact=bool(owner))
    master = ""
    if owner:
        master = (
            '<div class="hero-master">'
            '<div class="master-kicker">御主</div>'
            f'{player_identity.block(owner, show_push=False)}'
            '<div class="chips"><span class="chip hot">我的持有</span>'
            '<span class="chip">逐格比较</span></div>'
            '</div>'
        )
    return (
        '<div class="hero">'
        '<div class="hero-servant">'
        f'<div class="facewrap"><div class="face">{face_img}</div></div>'
        '<div class="hero-tx">'
        f'<div class="hero-top">{"".join(top)}</div>'
        f'<div class="hero-name" style="font-size:{name_size}px">{_esc(name)}</div>'
        f'{jp}{tags_html}'
        '</div>'
        '</div>'
        f'{master}'
        '</div>'
    )

def build_html(model: dict, available: set[str] | None = None) -> str:
    available = set(available or ())
    tpl = TEMPLATE.read_text(encoding="utf-8")
    personal = bool(model.get("personal"))
    ready = bool(model.get("personal_ready"))
    body = "".join(_section_html(sec, available) for sec in model.get("sections") or [])
    if not model.get("has_material"):
        body += '<div class="empty">该从者暂无素材需求数据。</div>'
    owner = None
    if ready and model.get("owner"):
        owner = _owner_for_render(model["owner"], available)
    repl = {
        "EYEBROW": ("F G O U I D&nbsp;&nbsp;／&nbsp;&nbsp;<b>从者素材 · 个人规划</b>"
                    if personal else
                    "F G O U I D&nbsp;&nbsp;／&nbsp;&nbsp;<b>从者素材</b>"),
        "TITLE": "从者素材规划" if personal else "从者素材需求",
        "STAMP": _stamp(model),
        "WARNING": (f'<div class="warn">{_esc(model.get("warning"))}</div>'
                    if model.get("warning") else ""),
        "SERVANT": _servant_html(
            {**(model.get("servant") or {}),
             "region_note": model.get("region_note") or ""}, available, owner),
        "BODY": body,
        "LEGEND": ((
            '<div class="legend">个人持有按当前格需求比较：'
            '<span class="dot g"></span>足够<span class="dot r"></span>不足；'
            '总计行按该表合计比较，不扣减其他格消耗。</div>'
        ) if ready else ""),
        "FOOT": PERSONAL_FOOT if ready else PUBLIC_FOOT,
    }
    for key, value in repl.items():
        tpl = tpl.replace("{{%s}}" % key, value)
    left = [m for m in tpl.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"从者素材卡模板还有未填充占位符：{left[:3]}")
    return tpl


async def get_png(model: dict, quality: str = "std") -> bytes | None:
    if not model or model.get("missing"):
        return None
    if not render.available():
        return None
    mapping: dict[str, str] = {}
    for sec in model.get("sections") or []:
        rows = list(sec.get("rows") or [])
        if sec.get("total"):
            rows.append(sec["total"])
        for row in rows:
            for tile in row.get("tiles") or []:
                asset, url = _icon_asset(tile), str(tile.get("icon") or "")
                if asset and url and asset not in mapping:
                    mapping[asset] = url
    servant = model.get("servant") or {}
    sface, sface_url = str(servant.get("face") or ""), str(servant.get("face_url") or "")
    if sface and sface_url and sface not in mapping:
        mapping[sface] = sface_url
    owner = model.get("owner") or {}
    face, face_url = str(owner.get("face") or ""), str(owner.get("face_url") or "")
    if face and face_url and face not in mapping:
        mapping[face] = face_url

    try:
        from ..card import fetch as card_fetch
    except ImportError:
        from card import fetch as card_fetch
    images = {}
    if mapping:
        try:
            images = await asyncio.to_thread(card_fetch.remote_images, mapping, 4)
        except Exception:  # noqa: BLE001
            images = {}
    available = {name for name in mapping if f"../assets/{name}" in images}
    html = build_html(model, available)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"servant_material_{key}.img"
    if path.is_file():
        return path.read_bytes()
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images or None, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        store.keep_recent(folder, "servant_material_*.img", 20)
    except Exception:
        pass
    return png
