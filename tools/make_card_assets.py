# -*- coding: utf-8 -*-
"""生成通用卡面：红蓝绿卡底 + 自绘「宝具」/「暴击」/「力击·技击·迅击」文字。

用解包 CommandAtlas 的卡底（135×172）+ 系统 CJK 字体（文泉驿正黑），
文字样式仿游戏：金色渐变填充 + 深棕描边 + 红/蓝/绿外描边。
输出 270×344（2 倍），写入 assets/cards/。
解包切片目录由 FGO_APK_SLICES 显式指定（不默认读 wiki raw）。
"""
from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "cards"
# 解包 CommandAtlas 切片目录由维护者显式提供（FGO_APK_SLICES）；不再默认读 wiki raw
RAW = os.path.join(os.environ.get("FGO_APK_SLICES", ""), "CommandAtlas")
BASES = {
    "buster": "038__143-489_135x172.png",
    "arts": "036__530-459_135x171.png",
    "quick": "041__665-529_135x172.png",
}
ACCENT = {"buster": (196, 26, 24), "arts": (28, 92, 200), "quick": (34, 140, 52)}
TEXTS = {"np": "宝具", "crit": "暴击", "cmd_buster": "力击", "cmd_arts": "技击", "cmd_quick": "迅击"}
# 第二层：颜色图标（解包 CommandAtlas 的特效图，官方卡面第二层）
ICONS = {
    "buster": "005__614-72_177x137.png",     # ef_cardsealed_burst 红橙爆裂
    "arts": "018__215-179_173x132.png",      # ef_star_burst_blue 蓝色星芒
    "quick": "026__759-255_157x118.png",     # ef_ring_green_slash 绿色环斩
}

CARD_FONTS = [
    ("assets/fonts_local/方正小标宋_GBK.ttf", "CN"),
    ("assets/fonts_local/FZXiaoBiaoSong-B05S.ttf", "CN"),
    ("assets/fonts_local/FOT-TelopMinProN-B.otf", "JP"),
    ("assets/fonts_local/test-tsukuaoldminpr6n-b.otf", "JP"),
    ("assets/fonts/NotoSerifSC-Black.subset.ttf", "CN"),
    ("assets/fonts/ShipporiMincho-Bold.subset.ttf", "JP"),
]
SYSTEM_FONTS = [
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
]
ROOT_DIR = Path(__file__).resolve().parent.parent


def _covers(path: str, text: str) -> bool:
    """字体是否覆盖 text 的全部字形（按 cmap 查，避免豆腐块）。"""
    try:
        from fontTools.ttLib import TTFont
        cmap = TTFont(path, lazy=True).getBestCmap()
        return all(ord(c) in cmap for c in text)
    except Exception:
        try:
            font = ImageFont.truetype(path, 32)
            return all(font.getmask(c).getbbox() for c in text)
        except Exception:
            return False


def _font_for(text: str, size: int) -> ImageFont.FreeTypeFont:
    # 与卡片标题同一套字体栈：自备商业字体（本地）> 随包 Noto Serif SC（中文衬线）
    cands = []
    for rel, _kind in CARD_FONTS:
        p = ROOT_DIR / rel
        if p.is_file():
            cands.append(str(p))
    # 自备字体目录里的任意 ttf/otf（按优先级未命中时兜底）
    local = ROOT_DIR / "assets" / "fonts_local"
    if local.is_dir():
        for ext in ("*.ttf", "*.otf"):
            cands += sorted(str(x) for x in local.glob(ext))
    cands += SYSTEM_FONTS
    for p in cands:
        if _covers(p, text):
            return ImageFont.truetype(p, size)
    raise SystemExit(f"没有覆盖「{text}」的字体（检查 assets/fonts 与 assets/fonts_local）")


def _text_mask(text: str, font_size: int, size: tuple[int, int], y_ratio: float = 0.52):
    """返回 (填充蒙版, 深棕内描边蒙版, 彩色外描边蒙版)，均与画布同尺寸。"""
    w, h = size
    font = _font_for(text, font_size)
    def render(stroke: int, fill=255):
        im = Image.new("L", size, 0)
        d = ImageDraw.Draw(im)
        bb = d.textbbox((0, 0), text, font=font, stroke_width=stroke)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        x = (w - tw) // 2 - bb[0]
        y = int(h * y_ratio) - th // 2 - bb[1]
        d.text((x, y), text, font=font, fill=fill, stroke_width=stroke, stroke_fill=fill)
        return im
    return render(0), render(4), render(9)


def _icon_layer(card_type: str, size: tuple[int, int], width_ratio: float = 1.0, y_ratio: float = 0.48):
    """颜色图标层：裁到 alpha 包围盒后按卡宽缩放，居中。"""
    w, h = size
    im = Image.open(Path(RAW) / ICONS[card_type]).convert("RGBA")
    bb = im.getbbox()
    if bb:
        im = im.crop(bb)
    tw = int(w * width_ratio)
    th = max(1, int(im.height * tw / im.width))
    im = im.resize((tw, th), Image.LANCZOS)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    layer.alpha_composite(im, ((w - tw) // 2, int(h * y_ratio) - th // 2))
    return layer


def compose(base_name: str, card_type: str, text: str, scale: int = 2) -> Image.Image:
    base = Image.open(Path(RAW) / BASES[card_type]).convert("RGBA")
    # 卡面改正方形：整张竖版卡底等比压成正方形（保留四边金框和圆角），输出 2 倍
    base = base.resize((min(base.width, base.height), min(base.width, base.height)), Image.LANCZOS)
    SS = scale
    w, h = base.width * SS, base.height * SS
    canvas = base.resize((w, h), Image.LANCZOS)
    canvas.alpha_composite(_icon_layer(card_type, (w, h), 1.0, 0.5))  # 第二层：颜色图标
    font_size = int(0.44 * w)                                   # 两个字 ≈ 卡宽 88%
    fill_m, inner_m, outer_m = _text_mask(text, font_size, (w, h))
    accent = ACCENT[card_type]
    # 投影（文字右下暗影，贴近官方厚重感）
    shadow = Image.new("RGBA", (w, h), (6, 4, 2, 170))
    shadow.putalpha(outer_m.point(lambda v: int(v * 0.55)))
    off = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    off.alpha_composite(shadow, (4, 6))
    canvas.alpha_composite(off)
    # 外描边（红/蓝/绿）
    outer = Image.new("RGBA", (w, h), accent + (0,))
    outer.putalpha(outer_m)
    canvas.alpha_composite(outer)
    # 内描边（深棕）
    inner = Image.new("RGBA", (w, h), (48, 22, 10, 0))
    inner.putalpha(inner_m)
    canvas.alpha_composite(inner)
    # 金色渐变填充
    grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(h):
        t = y / max(1, h - 1)
        c = (int(255 - 55 * t), int(240 - 85 * t), int(178 - 95 * t), 255)
        gd.line([(0, y), (w, y)], fill=c)
    grad.putalpha(fill_m)
    canvas.alpha_composite(grad)
    return canvas.resize((base.width * scale, base.height * scale), Image.LANCZOS)


def main():
    if not os.path.isdir(RAW):
        raise SystemExit(f"找不到解包 CommandAtlas 目录：{RAW}；请设置 FGO_APK_SLICES 指向解包 _slices 目录")
    OUT.mkdir(parents=True, exist_ok=True)
    made = []
    for kind in ("np", "crit"):
        for ct in BASES:
            im = compose(ct, ct, TEXTS[kind])
            p = OUT / f"{kind}_{ct}.png"
            im.save(p)
            made.append(p.name)
    for ct in BASES:
        im = compose(ct, ct, TEXTS[f"cmd_{ct}"])
        p = OUT / f"cmd_{ct}.png"
        im.save(p)
        made.append(p.name)
    print("生成", len(made), "张：", ", ".join(made))


if __name__ == "__main__":
    main()
