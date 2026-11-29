# -*- coding: utf-8 -*-
"""阵容卡：把 Chaldea 的玩家上传阵容画成「灵基一览」。

版式直接照搬 wiki 版定稿 ``~/chaldea/render_teams_v5.py``（2026-11-15 定为 V1），
只做两件事的替换：

  * 素材来源 → 插件自带的 ``card/assets``（职阶图标）+ 仓库内小图
    （``card/assets/teams``：官方 listframes 金属底板、单颗金星、👍）
  * 远程图 → 复用 ``card.fetch.ensure_remote`` 的 300MB LRU 缓存

**为什么用 PIL 而不是 pytakumi**：这个版式大量依赖官方位图素材（金属底板、
金星、职阶徽章）叠在固定格子里，PIL 逐层 alpha_composite 是照着设计图直接
落地的；换成 HTML 再复刻一遍反而容易走样。插件其它卡仍走 pytakumi，互不影响。

设计坐标按 940px 宽写死（和定稿一致），真正出图时整体 × ``SCALE`` —— 所有
尺寸都是线性的，所以 2 倍图与定稿像素级同构，只是更清晰。
"""
from __future__ import annotations

import hashlib
import io
import math
import time
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from . import render, store

SCALE = 2                     # 出图倍率（设计稿 940 → 实际 1880）
W = 940                       # 设计稿宽度
PAD = 26

ASSETS = Path(__file__).resolve().parent.parent / "card" / "assets"
TEAM_ASSETS = ASSETS / "teams"

SINGLE_STAR = TEAM_ASSETS / "star_single.png"
THUMB = TEAM_ASSETS / "thumb_up.png"
PLATE = {5: "listframes3_bg", 4: "listframes3_bg", 3: "listframes2_bg",
         2: "listframes1_bg", 1: "listframes1_bg", 0: "listframes0_bg"}
RARITY_COLOR = {5: (198, 152, 66), 4: (198, 152, 66), 3: (150, 160, 180),
                2: (170, 120, 72), 1: (170, 120, 72), 0: (150, 160, 182)}
CLS_TIER = {5: "gold", 4: "gold", 3: "silver", 2: "bronze", 1: "bronze"}

FACE_URL = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"
CE_URL = "https://static.atlasacademy.io/CN/EquipFaces/f_{}0.png"

C = {
    "bg_top": (250, 253, 255), "bg_bottom": (224, 236, 250),
    "blue": (27, 63, 143), "navy": (15, 26, 54), "blue_bright": (72, 122, 218),
    "gold": (198, 152, 66), "gold_light": (236, 202, 118),
    "ink": (20, 28, 48), "sub": (98, 110, 138), "faint": (150, 160, 182),
    "paper": (241, 237, 226),
}

KICKER = "S P I R I T   O R I G I N   L I S T"

import asyncio as _asyncio
_RENDER_SEM = _asyncio.Semaphore(1)


def p(v: float) -> int:
    """设计坐标 → 实际像素。"""
    return int(round(v * SCALE))


# ---------------------------------------------------------------- 字体 / 素材

@lru_cache(maxsize=32)
def font(size: int) -> ImageFont.FreeTypeFont:
    path = render.font_path()
    if path is None:
        return ImageFont.load_default()
    try:
        return ImageFont.truetype(str(path), max(8, int(size * SCALE)))
    except Exception:
        return ImageFont.load_default()


@lru_cache(maxsize=512)
def _remote(name: str, url: str) -> Image.Image | None:
    if not url:
        return None
    card_fetch = None
    try:
        from ..card import fetch as card_fetch  # 作为插件包导入时
    except Exception:
        try:
            from card import fetch as card_fetch  # 本地/工具脚本里直接跑
        except Exception:
            return None
    try:
        blob = card_fetch.ensure_remote(name, url)
    except Exception:
        blob = None
    if not blob:
        return None
    try:
        return Image.open(io.BytesIO(blob)).convert("RGBA")
    except Exception:
        return None


def _face(sid: int) -> Image.Image | None:
    return _remote(f"face_{sid}0.png", FACE_URL.format(sid))


def _ce_img(cid: int) -> Image.Image | None:
    return _remote(f"ce_{cid}0.png", CE_URL.format(cid))


def _mc_img(mc_id: int, icon_url: str, box: int) -> tuple[Image.Image | None, int]:
    """Mooncell 图标 → 等比缩进 box 方框（不拉伸）。"""
    im = _remote(f"mc_icon_{mc_id}.png", icon_url) if icon_url else None
    if im is None:
        return None, 0
    bb = im.split()[3].getbbox()
    if bb:
        im = im.crop(bb)
    k = min(box / im.width, box / im.height)
    nm = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
    return nm, nm.width


@lru_cache(maxsize=16)
def _class_icon(cls_key: str, rarity: int, size: int) -> Image.Image | None:
    tier = CLS_TIER.get(int(rarity or 0), "bronze")
    fp = ASSETS / f"{cls_key}_{tier}.png"
    if not fp.is_file():
        return None
    try:
        im = Image.open(fp).convert("RGBA")
    except Exception:
        return None
    bb = im.split()[3].getbbox()
    if bb:
        im = im.crop(bb)
    k = size / max(im.width, im.height)
    return im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)


def _plate(rarity: int, w: int, h: int) -> Image.Image | None:
    fp = TEAM_ASSETS / f"{PLATE.get(int(rarity or 0), 'listframes0_bg')}.png"
    if not fp.is_file():
        return None
    try:
        im = Image.open(fp).convert("RGBA")
    except Exception:
        return None
    return im.resize((w, h), Image.LANCZOS)


def _add_outline(layer: Image.Image, px: int = 1,
                 color=(16, 12, 6, 220)) -> Image.Image:
    a = layer.split()[3]
    ring = ImageChops.subtract(a.filter(ImageFilter.MaxFilter(px * 2 + 1)), a)
    out = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    out.paste(Image.new("RGBA", layer.size, color), (0, 0), ring)
    return Image.alpha_composite(out, layer)


def _round(im: Image.Image, radius: int) -> Image.Image:
    r = max(0, int(radius * SCALE))
    if r <= 0:
        return im
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.width - 1, im.height - 1], r, fill=255)
    out = im.copy()
    out.putalpha(mask)
    return out


# ---------------------------------------------------------------- 绘图小件

def _vgrad(size: tuple[int, int], top: tuple, bottom: tuple) -> Image.Image:
    w, h = size
    base = Image.new("RGBA", (1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        base.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
                      + (255,))
    return base.resize((w, h), Image.BILINEAR)


def _diamond(size: int, fill: tuple, outline: tuple | None = None,
             width: int = 2) -> Image.Image:
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    half = size / 2
    pts = [(half, 0), (size, half), (half, size), (0, half)]
    d.polygon(pts, fill=fill + (255,), outline=(outline + (255,)) if outline else None,
              width=max(1, int(width * SCALE)))
    return im


def _banner(w: int, h: int, fill: tuple, outline: tuple | None = None) -> Image.Image:
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    notch = int(h * 0.22)
    d.polygon([(0, 0), (w - notch, 0), (w, h / 2), (w - notch, h), (0, h),
               (notch, h / 2)], fill=fill + (255,),
              outline=(outline + (220,)) if outline else None, width=max(1, SCALE))
    return im


def _tw(d: ImageDraw.ImageDraw, text: str, f) -> float:
    return d.textlength(text, font=f)


def _ellipsis(d: ImageDraw.ImageDraw, text: str, f, max_w: float) -> str:
    if _tw(d, text, f) <= max_w:
        return text
    while text and _tw(d, text + "…", f) > max_w:
        text = text[:-1]
    return text + "…"


def _star_row(base: Image.Image, right_x: float, bottom_y: float, n: int, av: int) -> None:
    n = int(n or 0)
    if n < 1 or not SINGLE_STAR.is_file():
        return
    h = max(10, round(av * 0.105))
    sp = Image.open(SINGLE_STAR).convert("RGBA")
    w = max(1, round(sp.width * h / sp.height))
    sp = _add_outline(sp.resize((w, h), Image.LANCZOS), 1)
    gap = max(1, round(h * 0.12))
    for i in range(n):
        x = int(right_x - (n - i) * w - (n - 1 - i) * gap)
        y = int(bottom_y - h)
        sh = Image.new("RGBA", sp.size, (0, 0, 0, 0))
        sh.putalpha(sp.split()[3].point(lambda v: int(v * 0.55)))
        base.alpha_composite(sh, (x + 1, y + 2))
        base.alpha_composite(sp, (x, y))


# ---------------------------------------------------------------- 主渲染

def _layout(model: dict) -> dict:
    teams = model.get("teams") or []
    max_n = max([len(t.get("seats") or []) for t in teams] or [3]) or 3
    inner_w = W - PAD * 2 - 40
    cell_max = inner_w / max(1, max_n)
    av = int(min(148, max(84, cell_max - 58)))
    card_w = av + 24
    card_h = int(card_w * 155 / 142)
    ce_w, ce_h = card_w, int(card_w / 2)
    band_h = ce_h + 20
    row_h = card_h + 6 + 22 + 6 + ce_h + 10
    team_h = band_h + row_h + 10
    header_h = 142
    foot_h = 44
    height = header_h + team_h * len(teams) + 12 * max(0, len(teams) - 1) + foot_h + PAD
    return {"av": av, "card_w": card_w, "card_h": card_h, "ce_w": ce_w, "ce_h": ce_h,
            "band_h": band_h, "row_h": row_h, "team_h": team_h,
            "header_h": header_h, "foot_h": foot_h,
            "inner_w": inner_w, "width": W, "height": int(height)}


def draw(model: dict) -> Image.Image:
    L = _layout(model)
    teams = model.get("teams") or []
    width, height = p(L["width"]), p(L["height"])
    base = _vgrad((width, height), C["bg_top"], C["bg_bottom"])

    # 背景：深蓝菱形网格 + 顶部白光
    deco = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    dd = ImageDraw.Draw(deco)
    step = p(118)
    for gx in range(-p(70), width + p(140), step):
        for gy in range(-p(70), height + p(140), step):
            r = p(30)
            dd.polygon([(gx, gy - r), (gx + r, gy), (gx, gy + r), (gx - r, gy)],
                       outline=C["blue_bright"] + (26,), width=max(1, SCALE))
    base.alpha_composite(deco)
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([-width * 0.3, -height * 0.5, width * 1.3, height * 0.24],
                                 fill=(255, 255, 255, 205))
    base.alpha_composite(glow.filter(ImageFilter.GaussianBlur(p(40))))

    d = ImageDraw.Draw(base)

    # ---------------- 页头
    f_kick, f_title, f_meta, f_tag = font(13), font(33), font(17), font(21)
    d.text((p(PAD + 2), p(20)), KICKER, font=f_kick, fill=C["gold"])
    title = model.get("name") or "未知关卡"
    tag = str(model.get("ap") or "")
    tag = f"{tag} AP" if tag and tag != "0" else ""
    tag_w = int(_tw(d, tag, f_tag) + p(56)) if tag else 0
    title = _ellipsis(d, title, f_title, p(W - PAD * 2) - (tag_w + p(20) if tag else 0))
    for dx in (0, SCALE):
        d.text((p(PAD) + dx, p(41)), title, font=f_title, fill=C["navy"])
    if tag:
        tx = int(p(PAD) + _tw(d, title, f_title) + p(16))
        base.alpha_composite(_banner(tag_w, p(42), C["blue"], C["gold_light"]), (tx, p(43)))
        d.text((tx + tag_w / 2, p(64)), tag, font=f_tag, fill=(255, 255, 255), anchor="mm")

    # 金色分隔线 + 中间菱形
    ly = p(94)
    line = Image.new("RGBA", (p(W - PAD * 2 - 60), max(1, p(2))), C["gold"] + (0,))
    grad = Image.new("RGBA", line.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for x in range(line.width):
        a = int(178 * math.sin(math.pi * x / max(1, line.width)))
        gd.line([(x, 0), (x, line.height)], fill=C["gold"] + (max(0, a),))
    base.alpha_composite(grad, (p(PAD + 30), ly))
    dia = _diamond(p(13), C["gold"], C["blue"], width=1)
    base.alpha_composite(dia, (int(p(W / 2) - dia.width / 2), ly - int(dia.height / 2)))

    meta = _meta_text(model)
    d.text((p(PAD + 2), p(106)), meta, font=f_meta, fill=C["sub"])

    f_idx, f_head = font(20), font(16)
    f_name = font(19 if L["av"] >= 110 else 17)
    f_lv, f_np, f_tiny = font(14), font(16), font(16)
    thumb = None
    if THUMB.is_file():
        thumb = Image.open(THUMB).convert("RGBA").resize((p(20), p(20)), Image.LANCZOS)

    y0 = L["header_h"]
    ax0 = p(PAD + 20)

    for t in teams:
        seats = t.get("seats") or []
        band_w = p(W - PAD * 2)

        # ---- 队伍头带
        band = Image.new("RGBA", (band_w, p(L["band_h"])), (0, 0, 0, 0))
        bmask = Image.new("L", band.size, 0)
        ImageDraw.Draw(bmask).rounded_rectangle(
            [0, 0, band_w - 1, band.height - 1], p(10), fill=255)
        fill = _vgrad(band.size, (36, 66, 128), (20, 40, 88))
        fill.putalpha(bmask)
        band.alpha_composite(fill)
        base.alpha_composite(band, (p(PAD), p(y0)))
        d = ImageDraw.Draw(base)
        d.rounded_rectangle([p(PAD), p(y0), p(PAD) + band_w - 1, p(y0) + band.height - 1],
                            p(10), outline=C["gold"] + (200,), width=max(1, SCALE))

        sz = p(28)
        cx = p(PAD + 16)
        cy = p(y0 + (L["band_h"] - 28) / 2)
        base.alpha_composite(_diamond(sz, (255, 255, 255), C["gold"], width=2), (cx, cy))
        d.text((cx + sz / 2, cy + sz / 2), str(t.get("idx") or ""), font=f_idx,
               fill=C["navy"], anchor="mm")

        vx = int(cx + sz + p(14))
        cy_mid = cy + sz / 2
        if thumb:
            base.alpha_composite(thumb, (vx, int(cy_mid - p(10))))
            vx += p(25)
        d.text((vx, cy_mid), str(t.get("up") or 0), font=font(19), fill=C["gold_light"],
               anchor="lm")

        mc = t.get("mc") or {}
        mid = mc.get("id") or 0
        if mc.get("name"):
            box = p(L["ce_h"] - 6)
            ico, iw = _mc_img(mid, mc.get("icon_url") or "", box)
            label = _ellipsis(d, mc["name"], f_head, p(320))
            right = p(PAD) + band_w - p(16)
            if ico:
                px0 = right - (box + p(12))
                py0 = p(y0) + (band.height - (box + p(12))) / 2
                d.rounded_rectangle([px0, py0, px0 + box + p(12), py0 + box + p(12)],
                                    p(6), fill=(255, 255, 255, 240),
                                    outline=C["gold"] + (170,), width=max(1, SCALE))
                base.alpha_composite(ico, (int(px0 + p(6) + (box - iw) / 2), int(py0 + p(6))))
                d.text((px0 - p(12), p(y0) + band.height / 2), label, font=f_head,
                       fill=(228, 236, 250), anchor="rm")
            else:
                d.text((right, p(y0) + band.height / 2), label, font=f_head,
                       fill=(228, 236, 250), anchor="rm")

        # ---- 灵基格
        n = len(seats)
        cell = p(L["inner_w"]) / max(1, n)
        ry = p(y0 + L["band_h"] + 4)
        start = ax0 + (p(L["inner_w"]) - cell * n) / 2
        card_w, card_h = p(L["card_w"]), p(L["card_h"])
        ce_w, ce_h = p(L["ce_w"]), p(L["ce_h"])
        av = p(L["av"])

        for si, s in enumerate(seats):
            ccx = start + cell * si + cell / 2
            ax = int(ccx - card_w / 2)
            ay = int(ry)
            rc = RARITY_COLOR.get(int(s.get("rarity") or 0), C["faint"])

            plate = _plate(int(s.get("rarity") or 0), card_w, card_h)
            if plate:
                base.alpha_composite(plate, (ax, ay))

            fx = int(ccx - av / 2)
            fy = ay + p(9)
            face = _face(int(s.get("svt") or 0))
            if face:
                base.alpha_composite(_round(face.resize((av, av), Image.LANCZOS), 4), (fx, fy))
            d.rounded_rectangle([fx, fy, fx + av - 1, fy + av - 1], p(4),
                                outline=rc + (255,), width=max(2, SCALE * 2))

            csz = max(p(16), round(av * 0.21))
            cls = s.get("cls_key") or ""
            icon = _class_icon(cls, int(s.get("rarity") or 0), csz) if cls else None
            if icon:
                base.alpha_composite(_add_outline(icon, max(1, SCALE)), (fx + p(2), fy + p(2)))

            _star_row(base, fx + av - p(4), fy + av - p(4), int(s.get("rarity") or 0), av)

            if s.get("np"):
                txt = f"宝{int(s['np'])}"
                bw = int(_tw(d, txt, f_np) + p(14))
                bh = p(24)
                bx, by = fx + av - bw - p(2), fy + p(2)
                col = (246, 208, 108) if int(s["np"]) >= 5 else C["blue"]
                d.rounded_rectangle([bx, by, bx + bw, by + bh], p(4), fill=col,
                                    outline=(255, 255, 255, 200), width=max(1, SCALE))
                d.text((bx + bw / 2, by + bh / 2), txt, font=f_np,
                       fill=(34, 24, 8) if int(s["np"]) >= 5 else (255, 255, 255), anchor="mm")

            # 金色名字条
            bar_y = ay + card_h - p(30)
            bar = _vgrad((card_w - p(10), p(26)), (246, 226, 168), (198, 154, 72))
            bar.putalpha(230)
            base.alpha_composite(bar, (ax + p(5), bar_y))
            d.line([(ax + p(5), bar_y), (ax + card_w - p(5), bar_y)],
                   fill=(255, 246, 214), width=max(1, SCALE))
            d.text((ccx, bar_y + p(13)), _ellipsis(d, s.get("name") or "", f_name, card_w - p(14)),
                   font=f_name, fill=(38, 26, 8), anchor="mm")

            sk = "/".join(str(x) for x in (s.get("skills") or []))
            d.text((ccx, ay + card_h + p(4)), f"Lv{s.get('lv') or 0}" + (f"   {sk}" if sk else ""),
                   font=f_lv, fill=C["ink"], anchor="ma")

            cey = ay + card_h + p(6) + p(22)
            cex = int(ccx - ce_w / 2)
            if s.get("ce"):
                before = bool(s.get("ce_mb")) and int(s.get("ce_lv") or 0) >= 12
                d.rounded_rectangle([cex - p(2), cey - p(2), cex + ce_w + p(2), cey + ce_h + p(2)],
                                    p(5), fill=(255, 255, 255), outline=C["gold"] + (170,),
                                    width=max(1, SCALE))
                ce_img = _ce_img(int(s["ce"]))
                if ce_img:
                    base.alpha_composite(_cover(ce_img, ce_w, ce_h, 4), (cex, cey))
                chip = f"Lv{int(s.get('ce_lv') or 0)}" + (" 满破" if before else " 未满")
                cw = int(_tw(d, chip, f_tiny) + p(14))
                cy0 = cey + ce_h - p(24)
                d.rounded_rectangle([cex + p(2), cy0, cex + p(2) + cw, cy0 + p(22)], p(4),
                                    fill=(10, 18, 36, 235))
                d.text((cex + p(9), cy0 + p(11)), chip, font=f_tiny,
                       fill=(250, 214, 120) if before else (238, 243, 252), anchor="lm")
            else:
                d.rounded_rectangle([cex - p(2), cey - p(2), cex + ce_w + p(2), cey + ce_h + p(2)],
                                    p(5), outline=C["faint"] + (130,), width=max(1, SCALE))
                d.text((ccx, cey + ce_h / 2), "无礼装", font=font(14), fill=C["faint"],
                       anchor="mm")

        y0 += L["team_h"] + 12

    # ---------------- 页脚
    fy = p(L["height"] - 36)
    d.rounded_rectangle([p(PAD), fy, p(W - PAD), fy + p(26)], p(6), fill=C["paper"],
                        outline=C["gold"] + (120,), width=max(1, SCALE))
    d.text((p(PAD + 16), fy + p(13)), _foot_left(model), font=font(14), fill=C["sub"],
           anchor="lm")
    d.text((p(W - PAD - 16), fy + p(13)),
           time.strftime("%Y-%m-%d %H:%M", time.localtime(model.get("at") or time.time())),
           font=font(14), fill=C["sub"], anchor="rm")
    return base


def _meta_text(model: dict) -> str:
    bits = ["灵基一览"]
    if model.get("event"):
        bits.append(str(model["event"]))
    bits.append(f"共享阵容 {model.get('total') or 0} 队")
    bits.append(f"关卡 {model.get('qid')}/{model.get('phase')}")
    return "　·　".join(bits)


def _foot_left(model: dict) -> str:
    if model.get("auto"):
        return "灵基一览　·　当前活动最高难度　·　数据：Chaldea 玩家上传阵容"
    return "灵基一览　·　数据：Chaldea 玩家上传阵容"


def _cover(im: Image.Image, w: int, h: int, radius: int = 0) -> Image.Image:
    """中心裁切铺满 w:h（礼装卡面是 2:1）。"""
    bb = im.split()[3].getbbox()
    if bb:
        im = im.crop(bb)
    tw, th = w / h, im.width / im.height
    if th > tw:
        nw = int(im.height * tw)
        im = im.crop(((im.width - nw) // 2, 0, (im.width + nw) // 2, im.height))
    else:
        nh = int(im.width / tw)
        im = im.crop((0, (im.height - nh) // 2, im.width, (im.height + nh) // 2))
    im = im.resize((w, h), Image.LANCZOS)
    return _round(im, radius) if radius else im


# ---------------------------------------------------------------- 对外入口

def encode(model: dict, quality: str = "std") -> bytes:
    im = draw(model)
    buf = io.BytesIO()
    if quality == "hd":
        im.convert("RGB").save(buf, format="PNG", optimize=True)
    elif quality == "lite":
        small = im.convert("RGB")
        small = small.resize((int(small.width * 0.7), int(small.height * 0.7)), Image.LANCZOS)
        small.save(buf, format="WEBP", quality=82, method=6)
    else:
        im.convert("RGB").save(buf, format="WEBP", quality=88, method=6)
    return buf.getvalue()


def cache_path(model: dict, quality: str) -> Path:
    blob = (str(model.get("qid")) + str(model.get("phase")) + quality
            + str([(t.get("idx"), t.get("up"), [s.get("svt") for s in t.get("seats") or []])
                   for t in model.get("teams") or []]))
    key = hashlib.sha1(blob.encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"teams_{key}.img"


def prewarm(model: dict, workers: int = 8) -> None:
    """先把这张卡要用的头像/礼装/御主礼装并发抓下来。

    冷启动时如果边画边下，一次要 30 秒；并发预取能压到 5 秒级。
    """
    mapping: dict[str, str] = {}
    for t in model.get("teams") or []:
        for s in t.get("seats") or []:
            if s.get("svt"):
                mapping[f"face_{int(s['svt'])}0.png"] = FACE_URL.format(int(s["svt"]))
            if s.get("ce"):
                mapping[f"ce_{int(s['ce'])}0.png"] = CE_URL.format(int(s["ce"]))
        mc = t.get("mc") or {}
        if mc.get("id") and mc.get("icon_url"):
            mapping[f"mc_icon_{int(mc['id'])}.png"] = mc["icon_url"]
    if not mapping:
        return
    try:
        from ..card import fetch as card_fetch
    except Exception:
        try:
            from card import fetch as card_fetch
        except Exception:
            return
    try:
        card_fetch.remote_images(mapping, workers)
    except Exception:
        pass


async def get_png(model: dict, quality: str = "std") -> bytes | None:
    if not model.get("teams"):
        return None
    path = cache_path(model, quality)
    if path.is_file():
        return path.read_bytes()
    import asyncio

    # 一张 1880x3070 的 RGBA 图加中间层约 100MB 峰值，串行出图更稳
    async with _RENDER_SEM:
        await asyncio.to_thread(prewarm, model)
        png = await asyncio.to_thread(encode, model, quality)
    try:
        path.write_bytes(png)
        _trim_cache(path)
    except Exception:
        pass
    return png


def _trim_cache(keep: Path, limit: int = 8) -> None:
    """只保留最近 8 张阵容卡，免得换个关卡就把缓存冲掉。"""
    files = sorted(keep.parent.glob("teams_*.img"),
                   key=lambda f: f.stat().st_mtime, reverse=True)
    for stale in files[limit:]:
        stale.unlink(missing_ok=True)
