# -*- coding: utf-8 -*-
"""特性索引 / 从者特性卡（公共 wiki，不读登录快照）。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "trait_card.html"
ASSETS = PKG / "assets"
WIDTH, BLEED, MARGIN = 1080, 30, 8
FOOT = "数据来源　fgo-wiki　｜　版权所有　TYPE-MOON / FGO PROJECT"
EYEBROW = "特 性"
FACE = "https://static.atlasacademy.io/JP/Faces/f_{}0.png"

# 模板占位符；测试会检查模板每个 {{KEY}} 在代码里出现
_FILL_KEYS = ("EYEBROW_RIGHT", "TITLE", "SUB", "PILL", "BODY", "NOTE", "FOOT")


def _esc(v) -> str:
    return _html.escape(str(v or ""), quote=True)


def _png_height(png: bytes) -> int:
    if len(png) >= 24 and png[:8] == b"\x89PNG\r\n\x1a\n" and png[12:16] == b"IHDR":
        return int.from_bytes(png[20:24], "big")
    return 0


def class_asset(cls: str) -> str:
    low = str(cls or "").lower()
    candidates = [low]
    if low.startswith("beast") or low.startswith("u") or low in (
            "unbeastolgamarie", "loregrandcaster"):
        candidates.append("beast")
    candidates.append("13")
    for c in candidates:
        if (ASSETS / f"cls_{c}.png").is_file():
            return f"cls_{c}.png"
    return "cls_13.png"


def pre_quality(quality: str, weight: int) -> str:
    """大卡预估：HD 直接改用 std，省掉「先渲染 HD 再超限重渲染」的一次耗时。"""
    if quality == "hd" and weight > 150:
        return "std"
    return quality


def _class_groups(servants: list[dict]):
    groups = {}
    for s in servants:
        rank = s.get("class_rank")
        key = (int(rank) if rank is not None else 999, str(s.get("class") or "unknown"))
        groups.setdefault(key, []).append(s)
    return [(k, groups[k]) for k in sorted(groups)]


def _face_mapping(servants) -> dict[str, str]:
    mapping = {}
    for s in servants or []:
        sid = str(s.get("id") or "")
        if sid and f"face_{sid}.png" not in mapping:
            mapping[f"face_{sid}.png"] = FACE.format(sid)
    return mapping


async def fetch_faces(servants) -> dict | None:
    """按从者头像取 remote_images；与羁绊加成卡同一套 Faces 缓存。"""
    mapping = _face_mapping(servants)
    if not mapping:
        return None
    try:
        from ..card import fetch

        return await asyncio.to_thread(fetch.remote_images, mapping, 6)
    except Exception:
        return None


def _cell_badges(s: dict) -> str:
    jp = '<div class="jpb">日服</div>' if s.get("jp_only") else ""
    marks = []
    note = str(s.get("note") or "")
    if "仅部分形态" in note:
        marks.append('<span class="asc">部</span>')
    if "Mooncell" in note:
        marks.append('<span class="asc">补</span>')
    ascs = f'<div class="ascs">{"".join(marks)}</div>' if marks else ""
    return jp + ascs


def avatar_cell(s: dict) -> str:
    return (
        f'<div class="cell"><img src="../assets/face_{_esc(s.get("id"))}.png">'
        f'{_cell_badges(s)}'
        f'<div class="nm">{_esc(s.get("name"))}</div></div>'
    )


def avatar_grid(servants: list[dict]) -> str:
    return '<div class="grid">' + "".join(avatar_cell(s) for s in servants) + "</div>"


def _fill(values: dict) -> str:
    tpl = TEMPLATE.read_text(encoding="utf-8")
    for key in _FILL_KEYS:
        tpl = tpl.replace("{{%s}}" % key, values.get(key, ""))
    return tpl


def _index_body(items: list[dict]) -> str:
    rows = []
    for i in range(0, len(items), 3):
        chunk = list(items[i:i + 3])
        while len(chunk) < 3:
            chunk.append(None)
        cells = []
        for it in chunk:
            if not it:
                cells.append('<div class="ii"></div>')
                continue
            cells.append(
                f'<div class="ii"><div class="in">{_esc(it.get("name"))}</div>'
                f'<div class="ic">{int(it.get("count") or 0)} 人</div></div>'
            )
        rows.append('<div class="irow">' + "".join(cells) + "</div>")
    return '<div class="igrid">' + "".join(rows) + "</div>"


def index_html(items: list[dict], total_servants: int = 0) -> str:
    if not items:
        body = '<div class="empty">尚未同步特性数据。</div>'
    else:
        body = _index_body(items)
    sub = f"共 {len(items)} 个特性 · 收录 {total_servants} 位从者"
    return _fill({
        "EYEBROW_RIGHT": EYEBROW,
        "TITLE": "特性索引",
        "SUB": _esc(sub),
        "PILL": f"{len(items)} 个特性",
        "BODY": body,
        "NOTE": _esc(
            "查持有某特性的从者：fgo从者特性 <特性> / fgo<特性>特性从者；"
            "特性页与成员数来自 fgo-wiki 反向索引。"),
        "FOOT": _esc(FOOT),
    })


def _members_body(item: dict) -> str:
    servants = item.get("servants") or []
    if not servants:
        return '<div class="empty">暂无收录从者。</div>'
    out = []
    for (_, cls), rows in _class_groups(servants):
        cls_cn = rows[0].get("class_cn") or cls
        icon = (
            f'<img class="cic" src="../assets/{class_asset(cls)}">' if cls else ""
        )
        out.append(
            f'<div class="sec"><div class="bar"></div>{icon}'
            f'<div class="t">{_esc(cls_cn)}</div><div class="line"></div>'
            f'<div class="n">{len(rows)} 位</div></div>'
            + avatar_grid(rows)
        )
    return "".join(out)


def members_html(item: dict) -> str:
    if not item:
        return _fill({
            "EYEBROW_RIGHT": EYEBROW, "TITLE": "从者特性", "SUB": "",
            "PILL": "", "BODY": '<div class="empty">未找到特性。</div>',
            "NOTE": "", "FOOT": _esc(FOOT),
        })
    count = int(item.get("count") or 0)
    jp = int(item.get("jp_only") or 0)
    sub = f"{count} 位从者 · 按职阶"
    if jp:
        sub += f" · 仅日服 {jp} 位"
    return _fill({
        "EYEBROW_RIGHT": EYEBROW,
        "TITLE": f"从者特性 · {item.get('name', '')}",
        "SUB": _esc(sub),
        "PILL": f"{count} 位",
        "BODY": _members_body(item),
        "NOTE": _esc(
            "日服 = 仅日服实装 · 部 = 仅部分形态 · 补 = Mooncell 补充 · "
            "查其他特性：fgo特性"),
        "FOOT": _esc(FOOT),
    })


async def _get_png(html: str, prefix: str, quality: str,
                   images_fn=None) -> bytes | None:
    if not render.available():
        return None
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{prefix}_{key}.img"
    if path.is_file():
        return path.read_bytes()
    extra_images = None
    if images_fn is not None:
        try:
            extra_images = await images_fn()
        except Exception:
            extra_images = None
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=extra_images, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    if quality == "hd" and (_png_height(png) > 3600 or len(png) > 2 * 1024 * 1024):
        try:
            png = await render.render_png(html, TEMPLATE.parent, quality="std",
                                          extra_images=extra_images, width=WIDTH,
                                          bleed=BLEED, margin=MARGIN)
        except Exception:
            pass
    try:
        path.write_bytes(png)
        for stale in folder.glob(f"{prefix}_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png


async def get_index_png(items: list[dict], total_servants: int = 0,
                        quality: str = "hd") -> bytes | None:
    if not items:
        return None
    html = index_html(items, total_servants)
    return await _get_png(html, "trait_index", pre_quality(quality, len(items)))


async def get_members_png(item: dict, quality: str = "hd") -> bytes | None:
    if not item:
        return None
    html = members_html(item)
    weight = int(item.get("count") or len(item.get("servants") or []))
    return await _get_png(
        html, "trait_members", pre_quality(quality, weight),
        images_fn=lambda: fetch_faces(item.get("servants") or []))
