# -*- coding: utf-8 -*-
"""阵容卡：Chaldea 玩家共享阵容 → FGOUID 暗金主题（PIL 出图）。

版式底子是 wiki 版定稿 v5「灵基一览」（2026-11-15），改成和御主档案/召唤记录
一套的暗金风格：卡片金属描边、深蓝渐变底、金色分节、官方 listframes 金属底板。

两个和 wiki 版不同的地方：
  * **冠位从者能带 3 张礼装**（戴冠战），座位下方按 1 大 + 2 小排开
  * 点赞图标换成 Bootstrap Icons 的 hand-thumbs-up-fill（MIT，见 assets/teams/README）

为什么还用 PIL：这个版式全靠官方位图素材（金属底板、金星、职阶徽章）叠在
固定格子里，PIL 逐层 alpha_composite 就是照着设计图落地；插件其它卡仍走
pytakumi，互不影响。

设计坐标按 1080 宽写死，出图时整体 × SCALE。
"""
from __future__ import annotations

import hashlib
import io
import math
import time
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

from . import render, store

SCALE = 2                     # 出图倍率（设计稿 1080 → 实际 2160）
W = 1080                      # 设计稿宽度
PAD = 40                      # 内容左右留白
RADIUS = 22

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
GRAND_ICON_URL = "https://static.atlasacademy.io/CN/ClassIcons/class1_{}.png"
# 礼装的方脸图（128×128）：EquipFaces 是 150×68 的异形卡框，塞方格要裁剪
CE_URL = "https://static.atlasacademy.io/CN/Faces/f_{}0.png"

# ---- FGOUID 暗金主题 ----
C = {
    "page": (8, 13, 21),
    "bg_top": (23, 36, 61), "bg_mid": (19, 30, 51), "bg_bot": (12, 21, 36),
    "gold": (227, 195, 107), "gold_hi": (245, 227, 174), "gold_mid": (201, 162, 39),
    "num": (255, 233, 174),
    "text": (231, 238, 249), "sub": (169, 184, 204), "dim": (142, 156, 176),
    "band_top": (30, 47, 77), "band_bot": (20, 33, 56),
    "line": (58, 74, 100),
}
RING_STOPS = [
    (0.00, (110, 86, 32)), (0.09, (201, 162, 39)), (0.19, (248, 237, 203)),
    (0.31, (232, 200, 119)), (0.47, (168, 134, 47)), (0.63, (201, 162, 39)),
    (0.79, (245, 227, 174)), (0.93, (138, 110, 26)), (1.00, (201, 162, 39)),
]
BG_STOPS = [(0.0, C["bg_top"]), (0.46, C["bg_mid"]), (1.0, C["bg_bot"])]

KICKER_L = "F G O U I D"
KICKER_R = "S P I R I T   O R I G I N"

import asyncio as _asyncio
_RENDER_SEM = _asyncio.Semaphore(1)


def p(v: float) -> int:
    """设计坐标 → 实际像素。"""
    return int(round(v * SCALE))


# ---------------------------------------------------------------- 渐变 / 图形

def _lerp_stops(stops, t: float) -> tuple[int, int, int]:
    t = min(1.0, max(0.0, t))
    for i in range(len(stops) - 1):
        a, b = stops[i], stops[i + 1]
        if a[0] <= t <= b[0]:
            k = (t - a[0]) / max(b[0] - a[0], 1e-6)
            return tuple(int(a[1][j] + (b[1][j] - a[1][j]) * k) for j in range(3))
    return stops[-1][1]


def _vgrad(size: tuple[int, int], stops) -> Image.Image:
    w, h = size
    im = Image.new("RGB", (1, 128))
    px = im.load()
    for y in range(128):
        px[0, y] = _lerp_stops(stops, y / 127)
    return im.resize((w, h), Image.BILINEAR).convert("RGBA")


def _diag_grad(size: tuple[int, int], stops, angle: float = 128.0) -> Image.Image:
    sw = sh = 96
    a = math.radians(angle)
    ca, sa = math.cos(a), math.sin(a)
    im = Image.new("RGB", (sw, sh))
    px = im.load()
    for y in range(sh):
        ny = y / (sh - 1) - 0.5
        for x in range(sw):
            nx = x / (sw - 1) - 0.5
            px[x, y] = _lerp_stops(stops, nx * ca + ny * sa + 0.5)
    return im.resize(size, Image.BILINEAR).convert("RGBA")


def _ring(size: tuple[int, int], radius: int, bw: int, stops) -> Image.Image:
    grad = _diag_grad(size, stops)
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], radius, fill=255)
    d.rounded_rectangle([bw, bw, size[0] - 1 - bw, size[1] - 1 - bw],
                        max(0, radius - bw), fill=0)
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.paste(grad, (0, 0), mask)
    return out


def _diamond(size: int, fill: tuple, outline: tuple | None = None,
             width: int = 2) -> Image.Image:
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    half = size / 2
    ImageDraw.Draw(im).polygon([(half, 0), (size, half), (half, size), (0, half)],
                               fill=fill + (255,),
                               outline=(outline + (255,)) if outline else None,
                               width=max(1, int(width * SCALE)))
    return im


def _pill(w: int, h: int, fill: tuple, outline: tuple | None = None,
          radius: int = 0) -> Image.Image:
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle(
        [0, 0, w - 1, h - 1], radius or h // 2, fill=fill + (255,),
        outline=(outline + (255,)) if outline else None, width=max(1, SCALE))
    return im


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


def _tint(im: Image.Image, color: tuple[int, int, int]) -> Image.Image:
    out = Image.new("RGBA", im.size, color + (255,))
    out.putalpha(im.split()[3])
    return out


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
    # 缓存名带上来源标记：之前存的是 EquipFaces 的异形图，同名会读到旧图
    return _remote(f"ce_face_{cid}.png", CE_URL.format(cid))


def _mc_img(mc_id: int, icon_url: str, box: int) -> tuple[Image.Image | None, int]:
    im = _remote(f"mc_icon_{mc_id}.png", icon_url) if icon_url else None
    if im is None:
        return None, 0
    bb = im.split()[3].getbbox()
    if bb:
        im = im.crop(bb)
    k = min(box / im.width, box / im.height)
    nm = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
    return nm, nm.width


@lru_cache(maxsize=8)
def _grand_plate(size: tuple[int, int]) -> Image.Image | None:
    """冠位专用底板：把官方 listframes3 金属底板染成冰蓝（冠位箱是蓝的）。

    游戏里冠位从者的卡框在加密 bundle（GrandServantList）里，Atlas 只镜像了
    「未开放」的职阶图标，所以底色用官方底板派生，边框质感保持一致。
    """
    fp = TEAM_ASSETS / "listframes3_bg.png"
    if not fp.is_file():
        return None
    try:
        src = Image.open(fp).convert("RGBA")
    except Exception:
        return None
    gray = ImageOps.grayscale(src)
    blue = ImageOps.colorize(gray, black=(8, 30, 70), mid=(30, 130, 205),
                             white=(120, 225, 255)).convert("RGBA")
    blue.putalpha(src.split()[3])
    return blue.resize(size, Image.LANCZOS)


@lru_cache(maxsize=32)
def _grand_class_icon(grand_id: int, size: int) -> Image.Image | None:
    im = _remote(f"grandcls_{grand_id}.png", GRAND_ICON_URL.format(grand_id))
    if im is None:
        return None
    bb = im.split()[3].getbbox()
    if bb:
        im = im.crop(bb)
    k = size / max(im.width, im.height)
    return im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)


@lru_cache(maxsize=16)
def _class_icon(cls_key: str, rarity: int, size: int) -> Image.Image | None:
    fp = ASSETS / f"{cls_key}_{CLS_TIER.get(int(rarity or 0), 'bronze')}.png"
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
        return Image.open(fp).convert("RGBA").resize((w, h), Image.LANCZOS)
    except Exception:
        return None


@lru_cache(maxsize=2)
def _thumb_icon(height: int, color: tuple[int, int, int]) -> Image.Image | None:
    if not THUMB.is_file():
        return None
    try:
        im = Image.open(THUMB).convert("RGBA")
    except Exception:
        return None
    w = max(1, round(im.width * height / im.height))
    return _tint(im.resize((w, height), Image.LANCZOS), color)


# ---------------------------------------------------------------- 文本小件

def _tw(d: ImageDraw.ImageDraw, text: str, f) -> float:
    return d.textlength(text, font=f)


def _ellipsis(d: ImageDraw.ImageDraw, text: str, f, max_w: float) -> str:
    if _tw(d, text, f) <= max_w:
        return text
    while text and _tw(d, text + "…", f) > max_w:
        text = text[:-1]
    return text + "…"


def _line_center(canvas: Image.Image, d: ImageDraw.ImageDraw, cx: float, y: float,
                 parts: list) -> None:
    """一行里混排不同颜色/字号并居中。parts = [(文本, 字体, 颜色)]。"""
    widths = [_tw(d, t, f) for t, f, _c in parts]
    x = cx - sum(widths) / 2
    for (t, f, c), w in zip(parts, widths):
        d.text((x, y), t, font=f, fill=c, anchor="la")
        x += w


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


# ---------------------------------------------------------------- 布局

def _layout(model: dict) -> dict:
    teams = model.get("teams") or []
    max_n = max([len(t.get("seats") or []) for t in teams] or [3]) or 3
    inner_w = W - PAD * 2
    cell = inner_w / max(1, max_n)
    av = int(min(160, max(88, cell - 70)))
    card_w = av + 24
    card_h = int(card_w * 155 / 142)
    ce_w, ce_h = card_w, int(card_w / 2)
    band_h = 106
    header_h = 162
    foot_h = 58

    # 每队单独算高度：礼装有几个就排几排
    rows = []
    total = header_h
    for t in teams:
        seats = t.get("seats") or []
        max_ce = max([len(s.get("ces") or []) for s in seats] or [0])
        has_app = any(any(s.get("append") or []) for s in seats)
        ce_block = (max_ce * ce_h + (max_ce - 1) * 8) if max_ce else 44
        row_h = card_h + 8 + 24 + 18 + 8 + ce_block + 12
        team_h = band_h + row_h + 12
        rows.append({"max_ce": max_ce, "ce_block": ce_block, "row_h": row_h,
                     "team_h": team_h, "has_app": has_app})
        total += team_h + 14
    total += foot_h + 24
    return {"av": av, "card_w": card_w, "card_h": card_h, "ce_w": ce_w, "ce_h": ce_h,
            "band_h": band_h, "header_h": header_h, "foot_h": foot_h,
            "inner_w": inner_w, "rows": rows, "width": W, "height": int(total)}


# ---------------------------------------------------------------- 主渲染

def draw(model: dict) -> Image.Image:
    L = _layout(model)
    teams = model.get("teams") or []
    width, height = p(W), p(L["height"])
    canvas = Image.new("RGBA", (width, height), C["page"] + (255,))

    # 卡片本体：金属描边 + 深蓝渐变
    canvas.alpha_composite(_ring((width, height), p(RADIUS), p(2), RING_STOPS))
    body = _vgrad((width, height), BG_STOPS)
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle([p(2), p(2), width - p(2), height - p(2)],
                                           p(RADIUS), fill=255)
    inv = Image.new("L", (width, height), 0)
    inv.paste(mask, (0, 0))
    body.putalpha(inv)
    canvas.alpha_composite(body)
    # 顶部一道高光
    gloss = Image.new("RGBA", (width, p(6)), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gloss)
    gd.rectangle([p(PAD), 0, width - p(PAD), p(1)], fill=(255, 255, 255, 70))
    canvas.alpha_composite(gloss, (0, p(2)))

    d = ImageDraw.Draw(canvas)

    # ---------------- 页头
    f_kick, f_title, f_meta, f_tag = font(11), font(34), font(14), font(17)
    y = 30
    d.text((p(PAD), p(y)), KICKER_L, font=f_kick, fill=C["gold_mid"])
    d.text((p(W - PAD), p(y)),
           time.strftime("生成 %m-%d %H:%M", time.localtime(model.get("at") or time.time())),
           font=font(11), fill=C["dim"], anchor="ra")

    title = model.get("name") or "未知关卡"
    tag = f"{int(model.get('ap') or 0)}AP" if model.get("ap") else ""
    ty = y + 30
    tag_w = int(_tw(d, tag, f_tag) + p(26)) if tag else 0
    title = _ellipsis(d, title, f_title, p(W - PAD * 2) - (tag_w + p(18) if tag else 0))
    d.text((p(PAD), p(ty)), title, font=f_title, fill=C["gold_hi"])
    if tag:
        tx = int(p(PAD) + _tw(d, title, f_title) + p(16))
        canvas.alpha_composite(_pill(tag_w, p(28), C["gold_mid"], None, p(14)), (tx, p(ty + 10)))
        d.text((tx + tag_w / 2, p(ty + 24)), tag, font=f_tag, fill=(26, 20, 6), anchor="mm")

    my = ty + 42
    d.text((p(PAD), p(my)), _meta_text(model), font=f_meta, fill=C["sub"])

    # 金色分隔线 + 中间菱形
    ly = p(my + 32)
    grad = Image.new("RGBA", (p(W - PAD * 2), max(1, p(1))), (0, 0, 0, 0))
    gdd = ImageDraw.Draw(grad)
    for x in range(grad.width):
        a = int(150 * (0.35 + 0.65 * math.sin(math.pi * x / max(1, grad.width - 1))))
        gdd.line([(x, 0), (x, grad.height)], fill=C["gold_mid"] + (max(0, a),))
    canvas.alpha_composite(grad, (p(PAD), ly))
    dia = _diamond(p(11), C["gold_mid"], None)
    canvas.alpha_composite(dia, (int(p(W / 2) - dia.width / 2), ly - dia.height // 2))

    f_idx, f_head = font(19), font(14)
    f_name = font(18 if L["av"] >= 120 else 16)
    f_lv, f_np, f_tiny = font(13), font(15), font(12)
    thumb = _thumb_icon(p(19), C["num"])

    y0 = L["header_h"]
    for ti, t in enumerate(teams):
        TL = L["rows"][ti]
        seats = t.get("seats") or []
        band_w = p(W - PAD * 2)
        bh = p(L["band_h"])

        # ---- 队伍头带
        band = _vgrad((band_w, bh), [(0.0, C["band_top"]), (1.0, C["band_bot"])])
        bmask = Image.new("L", (band_w, bh), 0)
        ImageDraw.Draw(bmask).rounded_rectangle([0, 0, band_w - 1, bh - 1], p(12), fill=255)
        band.putalpha(bmask)
        canvas.alpha_composite(band, (p(PAD), p(y0)))
        d.rounded_rectangle([p(PAD), p(y0), p(PAD) + band_w - 1, p(y0) + bh - 1], p(12),
                            outline=C["gold_mid"] + (120,), width=max(1, SCALE))

        sz = p(26)
        cx = p(PAD + 18)
        cy = p(y0 + (L["band_h"] - 26) / 2)
        canvas.alpha_composite(_diamond(sz, C["gold_mid"], None), (cx, cy))
        d.text((cx + sz / 2, cy + sz / 2), str(t.get("idx") or ""), font=f_idx,
               fill=(26, 20, 6), anchor="mm")

        vx = int(cx + sz + p(14))
        cy_mid = cy + sz / 2
        if thumb:
            canvas.alpha_composite(thumb, (vx, int(cy_mid - thumb.height / 2)))
            vx += thumb.width + p(6)
        d.text((vx, cy_mid), str(t.get("up") or 0), font=font(20), fill=C["num"], anchor="lm")
        vx += int(_tw(d, str(t.get("up") or 0), font(20))) + p(12)
        if t.get("user"):
            d.text((vx, cy_mid + p(1)), _ellipsis(d, str(t["user"]), font(11.5), p(190)),
                   font=font(11.5), fill=C["dim"], anchor="lm")

        mc = t.get("mc") or {}
        mid = mc.get("id") or 0
        right = p(PAD) + band_w - p(16)
        cy_mid2 = p(y0) + bh / 2
        label_right = right
        _label_w = 0.0
        if mc.get("name"):
            box = p(L["ce_h"] - 24)
            ico, iw = _mc_img(mid, mc.get("icon_url") or "", box)
            label = _ellipsis(d, mc["name"], f_head, p(400))
            label_w = _tw(d, label, f_head)
            if ico:
                pad_box = box + p(12)
                px0 = right - pad_box
                py0 = p(y0) + (bh - pad_box) / 2
                canvas.alpha_composite(_pill(pad_box, pad_box, (255, 255, 255),
                                             C["gold_mid"], p(8)), (int(px0), int(py0)))
                canvas.alpha_composite(ico, (int(px0 + (pad_box - iw) / 2),
                                             int(py0 + (pad_box - ico.height) / 2)))
                label_right = int(px0 - p(12))
                d.text((label_right, cy_mid2), label, font=f_head,
                       fill=C["text"], anchor="rm")
            else:
                d.text((right, cy_mid2), label, font=f_head, fill=C["text"], anchor="rm")

        # ---- 灵基格
        n = len(seats)
        cell = p(L["inner_w"]) / max(1, n)
        ry = p(y0 + L["band_h"] + 6)
        start = p(PAD) + (p(L["inner_w"]) - cell * n) / 2
        card_w, card_h = p(L["card_w"]), p(L["card_h"])
        ce_w, ce_h = p(L["ce_w"]), p(L["ce_h"])
        av = p(L["av"])

        for si, s in enumerate(seats):
            ccx = start + cell * si + cell / 2
            ax = int(ccx - card_w / 2)
            ay = int(ry)
            rc = RARITY_COLOR.get(int(s.get("rarity") or 0), C["dim"])

            if s.get("grand"):
                glow = Image.new("RGBA", (card_w + p(18), card_h + p(18)), (0, 0, 0, 0))
                ImageDraw.Draw(glow).rounded_rectangle(
                    [p(9), p(9), card_w + p(8), card_h + p(8)], p(10), fill=(96, 200, 255, 105))
                canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(p(7))),
                                       (ax - p(9), ay - p(9)))
                plate = _grand_plate((card_w, card_h))
            else:
                plate = _plate(int(s.get("rarity") or 0), card_w, card_h)
            if plate:
                canvas.alpha_composite(plate, (ax, ay))

            fx = int(ccx - av / 2)
            fy = ay + p(10)
            face = _face(int(s.get("svt") or 0))
            if face:
                canvas.alpha_composite(_round(face.resize((av, av), Image.LANCZOS), 4), (fx, fy))
            if s.get("grand"):
                rc = (128, 214, 255)
            d.rounded_rectangle([fx, fy, fx + av - 1, fy + av - 1], p(4),
                                outline=rc + (255,), width=max(2, SCALE * 2))

            csz = max(p(16), round(av * 0.21))
            cls = s.get("cls_key") or ""
            icon = None
            if s.get("grand") and s.get("grand_cls"):
                icon = _grand_class_icon(int(s["grand_cls"]), csz)
            if icon is None and cls:
                icon = _class_icon(cls, int(s.get("rarity") or 0), csz)
            if icon:
                canvas.alpha_composite(_add_outline(icon, max(1, SCALE)), (fx + p(3), fy + p(3)))

            _star_row(canvas, fx + av - p(5), fy + av - p(5), int(s.get("rarity") or 0), av)

            if s.get("np"):
                txt = f"宝{int(s['np'])}"
                bw = int(_tw(d, txt, f_np) + p(14))
                bh2 = p(23)
                bx, by = fx + av - bw - p(3), fy + p(3)
                col = C["gold_mid"] if int(s["np"]) >= 5 else (27, 63, 143)
                canvas.alpha_composite(_pill(bw, bh2, col, (255, 255, 255), p(4)), (bx, by))
                d.text((bx + bw / 2, by + bh2 / 2), txt, font=f_np,
                       fill=(30, 22, 6) if int(s["np"]) >= 5 else (255, 255, 255), anchor="mm")

            # 金色名字条
            bar_y = ay + card_h - p(30)
            if s.get("grand"):
                bar = _vgrad((card_w - p(10), p(26)), [(0, (78, 148, 208)), (1, (26, 70, 124))])
                bar.putalpha(238)
                bar_name, bar_text = (214, 240, 255), (240, 250, 255)
            else:
                bar = _vgrad((card_w - p(10), p(26)), [(0, (246, 226, 168)), (1, (198, 154, 72))])
                bar.putalpha(235)
                bar_name, bar_text = (255, 246, 214), (38, 26, 8)
            canvas.alpha_composite(bar, (ax + p(5), bar_y))
            d.line([(ax + p(5), bar_y), (ax + card_w - p(5), bar_y)],
                   fill=bar_name + (255,), width=max(1, SCALE))
            d.text((ccx, bar_y + p(13)),
                   _ellipsis(d, s.get("name") or "", f_name, card_w - p(14)),
                   font=f_name, fill=bar_text, anchor="mm")

            sk = "/".join(str(x) for x in (s.get("skills") or []))
            app = s.get("append") or []
            lv_text = f"Lv{s.get('lv') or 0}" + (f"  {sk}" if sk else "")
            f_line = f_lv if card_w >= p(150) else font(10.5)
            parts = []
            if s.get("grand"):
                parts.append(("冠位 ", font(11), C["gold"]))
            parts.append((lv_text, f_line, C["text"]))
            _line_center(canvas, d, ccx, ay + card_h + p(5), parts)
            if any(app):
                _line_center(canvas, d, ccx, ay + card_h + p(23),
                             [(f"追 {'/'.join(str(x) for x in app)}", font(11.5), C["gold"])])

            # 礼装：1 张全宽；冠位 3 张时下面再排两小张
            ces = s.get("ces") or []
            cey = ay + card_h + p(8) + p(20) + p(18)
            cex = int(ccx - ce_w / 2)
            if ces:
                for ci, ce in enumerate(ces):
                    _ce_slot(canvas, d, ce, cex, cey + ci * (ce_h + p(8)), ce_w, ce_h, f_tiny)
            else:
                eh = min(ce_h, p(44))
                d.rounded_rectangle([cex, cey, cex + ce_w - 1, cey + eh - 1], p(6),
                                    outline=C["line"] + (150,), width=max(1, SCALE))
                d.text((ccx, cey + eh / 2), "无礼装", font=font(12), fill=C["dim"],
                       anchor="mm")

        y0 += TL["team_h"] + 14

    # ---------------- 页脚
    fy = p(L["height"] - 40)
    grad = Image.new("RGBA", (p(W - PAD * 2), max(1, p(1))), (0, 0, 0, 0))
    gdd = ImageDraw.Draw(grad)
    for x in range(grad.width):
        a = int(110 * math.sin(math.pi * x / max(1, grad.width - 1)))
        gdd.line([(x, 0), (x, grad.height)], fill=C["gold_mid"] + (max(0, a),))
    canvas.alpha_composite(grad, (p(PAD), fy - p(14)))
    d.text((p(W / 2), fy), _foot_left(model), font=font(11.5), fill=C["dim"], anchor="mm")
    return canvas


def _ce_slot(canvas: Image.Image, d: ImageDraw.ImageDraw, ce: dict,
             x: int, y: int, w: int, h: int, f, chip: bool = True,
             small: bool = False) -> None:
    """一张礼装：深色描边 + 卡面 + 右下角 Lv/满破 小角标。"""
    canvas.alpha_composite(_pill(w, h, (255, 255, 255), C["gold_mid"], p(5)), (x, y))
    img = _ce_img(int(ce.get("id") or 0))
    if img:
        canvas.alpha_composite(_cover(img, w - p(3), h - p(3), 3), (x + p(2), y + p(2)))
    else:
        d.rectangle([x + p(2), y + p(2), x + w - p(3), y + h - p(3)], fill=(22, 32, 52))
    if chip:
        before = bool(ce.get("mb")) and int(ce.get("lv") or 0) >= 12
        if ce.get("bond"):
            # 羁绊礼装固定 Lv80、必满破，报文里的 lv=1 会误导，直接标「羁绊」
            label, before = "羁绊", False
        else:
            label = f"Lv{int(ce.get('lv') or 0)}" + ("满破" if before else "")
        cw = int(_tw(d, label, f) + p(8))
        ch = p(13) if small else p(17)
        cx, cy = x + p(2), y + h - ch - p(2)
        canvas.alpha_composite(_pill(cw, ch, (10, 18, 36), None, p(3)), (cx, cy))
        d.text((cx + cw / 2, cy + ch / 2), label, font=f,
               fill=(250, 214, 120) if before else (226, 234, 246), anchor="mm")


def _cover(im: Image.Image, w: int, h: int, radius: int = 0) -> Image.Image:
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


def _meta_text(model: dict) -> str:
    bits = []
    if model.get("preview"):
        bits.append("日服前瞻 · 国服未开")
    if model.get("war"):
        bits.append(str(model["war"]))
    if model.get("filtered") and model.get("svt_name"):
        bits.append(f"只看 {model['svt_name']}")
    bits.append(f"共享阵容 {model.get('total') or 0} 队")
    bits.append(f"关卡 {model.get('qid')}/{model.get('phase')}")
    page, pages = int(model.get("page") or 1), int(model.get("pages") or 1)
    if pages > 1:
        bits.append(f"第 {page}/{pages} 页")
    return "　·　".join(bits) or f"关卡 {model.get('qid')}/{model.get('phase')}"


def _foot_left(model: dict) -> str:
    if model.get("preview"):
        tail = "下个活动前瞻（日服进度）　·　"
    else:
        tail = "当前活动最高难度　·　" if model.get("auto") else ""
    return f"{tail}阵容来自 Chaldea 玩家共享　·　版权所有 TYPE-MOON / FGO PROJECT"


# ---------------------------------------------------------------- 对外入口

def prewarm(model: dict, workers: int = 8) -> None:
    """先把这张卡要用的头像/礼装/御主礼装并发抓下来。"""
    mapping: dict[str, str] = {}
    for t in model.get("teams") or []:
        for s in t.get("seats") or []:
            if s.get("svt"):
                mapping[f"face_{int(s['svt'])}0.png"] = FACE_URL.format(int(s["svt"]))
            if s.get("grand") and s.get("grand_cls"):
                mapping[f"grandcls_{int(s['grand_cls'])}.png"] = GRAND_ICON_URL.format(
                    int(s["grand_cls"]))
            for ce in (s.get("ces") or []):
                if ce.get("id"):
                    mapping[f"ce_face_{int(ce['id'])}.png"] = CE_URL.format(int(ce["id"]))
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
        card_fetch.remote_images(mapping, min(workers, 4))
    except Exception:
        pass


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


def _src_hash() -> str:
    """用渲染器源码指纹当版式版本：改了版式老卡缓存自然失效。"""
    try:
        return hashlib.sha1(Path(__file__).read_bytes()).hexdigest()[:10]
    except Exception:
        return "0"


LAYOUT_VERSION = _src_hash()


def cache_path(model: dict, quality: str) -> Path:
    blob = (LAYOUT_VERSION + str(model.get("qid")) + str(model.get("phase")) + quality
            + str([(t.get("idx"), t.get("up"),
                    [(s.get("svt"), [c.get("id") for c in (s.get("ces") or [])])
                     for s in t.get("seats") or []])
                   for t in model.get("teams") or []]))
    key = hashlib.sha1(blob.encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"teams_{key}.img"


async def get_png(model: dict, quality: str = "std") -> bytes | None:
    if not model.get("teams"):
        return None
    path = cache_path(model, quality)
    if path.is_file():
        return path.read_bytes()
    import asyncio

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
    files = sorted(keep.parent.glob("teams_*.img"),
                   key=lambda f: f.stat().st_mtime, reverse=True)
    for stale in files[limit:]:
        stale.unlink(missing_ok=True)
