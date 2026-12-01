# -*- coding: utf-8 -*-
"""今日老婆卡：粉色恋爱风，主角是大立绘 + 一句召唤语。

刻意和其它卡（暗金主题）分开：这张是娱乐卡，走粉色/爱心，不走金属框。
立绘用官方 CharaGraph（`art_url`，和从者卡同一份缓存）。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
import zlib
import json
from pathlib import Path

from . import render, store
from . import stars as _stars
from .db import CLASS_CN, DB_PATH, _conn, summon_text

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "waifu_card.html"
WIDTH, BLEED, MARGIN = 1080, 30, 8
ART_W = 470          # 立绘显示宽度（原图 512×724，按比例缩）

CLS_KEY = {
    "saber": "saber", "archer": "archer", "lancer": "lancer", "rider": "rider",
    "caster": "caster", "assassin": "assassin", "berserker": "berserker",
    "ruler": "ruler", "avenger": "avenger", "alterego": "alterego",
    "mooncancer": "mooncancer", "foreigner": "foreigner", "pretender": "pretender",
    "shielder": "shielder", "beast": "beast",
}

# 召唤语：按「当天 + 从者」确定性抽一句，不落库
QUOTES = (
    "御主，今天也请多指教。",
    "能和你在一起，连战斗都变得值得期待了。",
    "今天的一整天，我都只属于你。",
    "别一直盯着我看……会害羞的。",
    "只要你需要，我随时都在。",
    "今天的我，状态绝佳哦。",
    "陪我一会儿，就一会儿，好吗？",
    "就算只有今天，也让我任性一次吧。",
    "召唤我来，是有什么想做的事吗？",
    "你的目光，我可是一直都感觉到的。",
    "跟着你走的话，去哪里都可以。",
    "今天也要好好看着我哦。",
)


def _card(servant_id: str) -> dict:
    """从 servant_cards 里取卡片模型（含 art_url / 名字 / 职阶）。"""
    try:
        con = _conn()
        try:
            row = con.execute(
                "SELECT data FROM servant_cards WHERE id = ? AND region = 'CN' LIMIT 1",
                (str(servant_id),)).fetchone()
        finally:
            con.close()
    except Exception:
        return {}
    if not row:
        return {}
    try:
        return json.loads(zlib.decompress(row["data"]))
    except Exception:
        return {}


def model_for(pick: dict) -> dict | None:
    d = _card(pick.get("id"))
    if not d:
        return None
    day = str(pick.get("date") or "")
    # 优先用官方召唤台词（纯文本），没有再回落到通用句池
    quote = summon_text(pick.get("id"))
    if not quote:
        seed = hashlib.sha1(f"quote:{pick.get('id')}:{day}".encode()).hexdigest()
        quote = QUOTES[int(seed, 16) % len(QUOTES)]
    quote = " ".join(quote.split())          # 多行台词压成一行
    if len(quote) > 54:                      # 气泡放得下，长了就截断
        quote = quote[:54].rstrip("，、, ") + "……"
    cls_en = str(d.get("class") or "").lower()
    is_husband = str(pick.get("kind") or "wife") == "husband"
    return {
        "date": day,
        "title": "今 日 老 公" if is_husband else "今 日 老 婆",
        "name": d.get("name") or pick.get("name") or "",
        "name_jp": d.get("name_jp") or "",
        "class": CLASS_CN.get(cls_en, cls_en or "从者"),
        "icon": f"cls_{CLS_KEY.get(cls_en, 'saber')}.png",
        "stars": int(d.get("rarity") or 0),
        "quote": quote,
        "pool": pick.get("pool") or 0,
        "art": f"art_{pick['id']}.png",
        "art_url": d.get("art_url") or "",
        "sid": str(pick["id"]),
    }


def waifu_html(model: dict) -> str:
    esc = _html.escape
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("{{ART}}", esc(model["art"]))
    if model.get("title", "").endswith("公"):        # 老公卡换蓝色调
        html = html.replace('<div class="card">', '<div class="card male">')
        html = html.replace("<body>", '<body class="male">')
    for key, val in {
        "DATE": esc(model["date"]),
        "TITLE": esc(model.get("title") or "今 日 老 婆"),
        "NAME": esc(model["name"]),
        "NAME_JP": esc(model["name_jp"] or "&nbsp;") if model["name_jp"] else "&nbsp;",
        "ICON": esc(model["icon"]),
        "CLASS": esc(model["class"]),
        "STARS": _stars.span(model["stars"], "font-size:19px"),
        "QUOTE": esc(model["quote"]),
        "POOL": str(model["pool"]),
        "DAY_NO": "D A I L Y　W I F U",
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"今日老婆卡模板还有未填充占位符：{left[:3]}")
    return html


def _fit(blob: bytes, w: int) -> bytes:
    """立绘先缩到显示尺寸（引擎不会帮我们缩，见羁绊卡的教训）。"""
    try:
        import io

        from PIL import Image

        im = Image.open(io.BytesIO(blob)).convert("RGBA")
        h = int(im.height * w / im.width)
        im = im.resize((w, h), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return blob


async def get_waifu_png(pick: dict, quality: str = "hd") -> bytes | None:
    from ..card import fetch

    model = model_for(pick)
    if not model:
        return None
    html = waifu_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"waifu_{key}.img"
    if path.is_file():
        return path.read_bytes()
    if not render.available():
        return None

    # 立绘：走从者卡的缓存（art_{sid}.png → art_url）
    mapping = {model["art"]: model["art_url"]}
    images = await asyncio.to_thread(fetch.remote_images, mapping, 2)
    for k in list(images):
        images[k] = _fit(images[k], ART_W)
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=WIDTH,
                                  bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("waifu_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
