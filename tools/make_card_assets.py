# -*- coding: utf-8 -*-
"""生成通用卡面：红蓝绿卡底 + 自绘「宝具」/「暴击」/「力击·技击·迅击」文字。

用解包 CommandAtlas 的卡底（135×172）+ 系统 CJK 字体（文泉驿正黑），
文字样式仿游戏：金色渐变填充 + 深棕描边 + 红/蓝/绿外描边。
输出 270×344（2 倍），写入 assets/cards/。
"""
from __future__ import annotations

import glob
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "cards"
RAW = "/home/user/fgo-wiki/raw/apk_cn_2.129.1/assets_cn_2.129.1/_slices/CommandAtlas"
BASES = {
    "buster": "038__143-489_135x172.png",
    "arts": "036__530-459_135x171.png",
    "quick": "041__665-529_135x172.png",
}
ACCENT = {"buster": (196, 26, 24), "arts": (28, 92, 200), "quick": (34, 140, 52)}
TEXTS = {"np": "宝具", "crit": "暴击", "cmd_buster": "力击", "cmd_arts": "技击", "cmd_quick": "迅击"}

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
]


def _font(size: int) -> ImageFont.FreeTypeFont:
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    hits = glob.glob("/usr/share/fonts/**/wqy*.ttc", recursive=True)
    if not hits:
        raise SystemExit("找不到中文字体（wqy-zenhei/wqy-microhei/NotoSansCJK）")
    return ImageFont.truetype(hits[0], size)


def _text_mask(text: str, font_size: int, size: tuple[int, int], y_ratio: float = 0.52):
    """返回 (填充蒙版, 深棕内描边蒙版, 彩色外描边蒙版)，均与画布同尺寸。"""
    w, h = size
    font = _font(font_size)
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


def compose(base_name: str, card_type: str, text: str, scale: int = 2) -> Image.Image:
    base = Image.open(Path(RAW) / BASES[card_type]).convert("RGBA")
    SS = scale                                                    # 2x 超采样后缩回 2x
    w, h = base.width * SS, base.height * SS
    canvas = base.resize((w, h), Image.LANCZOS)
    font_size = int(0.455 * w)                                  # 两个字 ≈ 卡宽 91%
    fill_m, inner_m, outer_m = _text_mask(text, font_size, (w, h))
    accent = ACCENT[card_type]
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
