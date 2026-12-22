# -*- coding: utf-8 -*-
"""从者立绘卡：2×2 原始立绘 + 左下信息（No./星级/画师/声优/职阶图标）。"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
from pathlib import Path

from . import render, store
from .servant_art import FOOT

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "servant_art_card.html"
WIDTH, BLEED, MARGIN = 1080, 40, 8


def _png_height(png: bytes) -> int:
    if len(png) >= 24 and png[:8] == b"\x89PNG\r\n\x1a\n" and png[12:16] == b"IHDR":
        return int.from_bytes(png[20:24], "big")
    return 0


def _cell(a: dict, failed: set[str]) -> str:
    idx = int(a.get("index") or 0)
    name = str(a.get("name") or "")
    if name and name not in failed and a.get("url"):
        return f'<div class="cell" data-art="{idx}"><img src="../assets/{_html.escape(name)}"></div>'
    return f'<div class="cell ph" data-art="{idx}"><span>立绘暂缺</span></div>'


def build_html(built: dict, failed: set[str] | None = None) -> str:
    if not built or built.get("missing"):
        raise ValueError("立绘模型为空")
    failed = set(failed or ())
    cells = "".join(_cell(a, failed) for a in (built.get("arts") or []))
    name = _html.escape(str(built.get("name") or "未知"))
    no = _html.escape(str(built.get("no") or "—"))
    artist = _html.escape(str(built.get("artist") or "—"))
    cv = _html.escape(str(built.get("cv") or "—"))
    cls = _html.escape(str(built.get("class_icon") or "cls_unknown.png"))
    stars = str(built.get("stars_html") or "")
    # 第三张立绘底部（透明叠加）：职阶图标 → 星级 → 名称 → 编号 → 画师 → 声优
    left = (
        '<div class="info-left">'
        f'<img class="cls" src="../assets/{cls}">'
        f'{stars}'
        f'<span class="nm">{name}</span>'
        f'<span class="no">No.{no}</span>'
        f'<span class="by"><b>画师</b> {artist}</span>'
        f'<span class="by"><b>声优</b> {cv}</span>'
        '</div>'
    )
    # 第四张立绘底部（透明叠加）：数据来源 + 版权
    right = f'<div class="info-right">{_html.escape(FOOT)}</div>'
    bars = left + right
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("{{CELLS}}", cells).replace("{{OVERLAY}}", bars)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"立绘卡模板还有未填充占位符：{left[:3]}")
    return html


async def get_png(built: dict, quality: str = "hd") -> bytes | None:
    if not built or built.get("missing") or not render.available():
        return None
    try:
        from ..card import fetch
    except ImportError:
        from card import fetch

    arts = built.get("arts") or []
    mapping = {str(a["name"]): str(a["url"]) for a in arts
               if a.get("name") and a.get("url")}
    extra = await asyncio.to_thread(fetch.remote_images, mapping, 4)
    failed = {n for n in mapping if f"../assets/{n}" not in extra}
    html = build_html(built, failed=failed)
    key = hashlib.sha1((html + "|" + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"art_{built.get('servant_id')}_{key}.img"
    if path.is_file():
        return path.read_bytes()
    png = await render.render_png(html, TEMPLATE.parent, extra_images=extra,
                                  quality=quality, width=WIDTH, bleed=BLEED, margin=MARGIN)
    # 4 张立绘的 hd PNG 体积很大；超过 2MB 时同资料卡一样降 std，避免聊天发送过重
    if quality == "hd" and (_png_height(png) > 3600 or len(png) > 2 * 1024 * 1024):
        try:
            png = await render.render_png(html, TEMPLATE.parent, extra_images=extra,
                                          quality="std", width=WIDTH, bleed=BLEED, margin=MARGIN)
        except Exception:
            pass
    try:
        if not failed:
            path.write_bytes(png)
    except Exception:
        pass
    return png
