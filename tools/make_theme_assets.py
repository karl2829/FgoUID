# -*- coding: utf-8 -*-
"""生成共享主题层底纹（assets/theme/stars.png）。

浅淡星点 512×512 可平铺；透明度点级控制，叠加在卡片深蓝底上只提供氛围，
不参与正文对比度。固定随机种子，重复生成字节一致。
"""
from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "theme" / "stars.png"
SCALE = 2
SIZE = 512


def build() -> None:
    rnd = random.Random(20261218)
    big = SIZE * SCALE
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    # 稀疏星点：白/暖金两种，低透明度
    for _ in range(150):
        x = rnd.uniform(10, SIZE - 10) * SCALE
        y = rnd.uniform(10, SIZE - 10) * SCALE
        r = rnd.choice((0.55, 0.7, 0.8, 1.0, 1.25, 1.5)) * SCALE
        a = int(rnd.uniform(22, 86))
        col = (255, 236, 196, a) if rnd.random() < 0.34 else (232, 241, 255, a)
        d.ellipse((x - r, y - r, x + r, y + r), fill=col)
    # 少量十字星芒（更亮但数量极少）
    for _ in range(7):
        x = rnd.uniform(24, SIZE - 24) * SCALE
        y = rnd.uniform(24, SIZE - 24) * SCALE
        L = rnd.uniform(3.2, 5.6) * SCALE
        a = int(rnd.uniform(55, 105))
        col = (255, 240, 206, a)
        d.line((x - L, y, x + L, y), fill=col, width=max(1, SCALE // 2))
        d.line((x, y - L, x, y + L), fill=col, width=max(1, SCALE // 2))
        rr = 0.9 * SCALE
        d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(255, 247, 228, min(170, a + 55)))
    img = base.resize((SIZE, SIZE), Image.LANCZOS)
    # 柔光层：给少数亮点加很淡的光晕
    glow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for _ in range(10):
        x, y = rnd.uniform(20, SIZE - 20), rnd.uniform(20, SIZE - 20)
        r = rnd.uniform(3.0, 6.0)
        a = int(rnd.uniform(8, 16))
        gd.ellipse((x - r, y - r, x + r, y + r), fill=(214, 228, 255, a))
    glow = glow.filter(ImageFilter.GaussianBlur(2.2))
    img = Image.alpha_composite(glow, img)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, format="PNG", optimize=True)
    print(f"{OUT.relative_to(ROOT)} {OUT.stat().st_size} bytes")


if __name__ == "__main__":
    build()
