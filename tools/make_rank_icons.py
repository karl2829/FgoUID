# -*- coding: utf-8 -*-
"""生成排名/统计前三名素材：assets/rank_1.png ~ rank_3.png（金/银/铜月桂奖章，192×192）。

用游戏纹章 ``assets/emblem.png`` 的月桂环做底，金/银/铜三套金属渐变 + 深色章面 +
衬线数字 1/2/3；只在需要重做素材时手动运行（需要 Pillow，容器里有）：

    docker exec -i ng-gscore python /gsuid_core/gsuid_core/plugins/FGOUID/tools/make_rank_icons.py
    # 或本地：python tools/make_rank_icons.py [输出目录]

脚本默认写回插件 assets/ 目录；跑完把三张 PNG 一起提交即可。
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

PKG = Path(__file__).resolve().parent.parent
EMBLEM = PKG / "assets" / "emblem.png"
FONT = PKG / "assets" / "fonts" / "NotoSerifSC-Black.subset.ttf"
OUT = PKG / "assets"

SIZE = 192
SS = 4                      # 超采样，缩小后边缘更干净
S = SIZE * SS

# 每套金属色：高光 / 主色 / 暗部 / 章面高光 / 章面底 / 数字高光 / 数字暗部
METALS = {
    1: {  # 金
        "hi": (255, 247, 214), "mid": (240, 211, 130), "dark": (138, 100, 20),
        "face_hi": (28, 40, 66), "face_lo": (10, 16, 28),
        "num_hi": (255, 249, 228), "num_lo": (236, 196, 104),
        "glow": (255, 210, 110), "glow_a": 58,
    },
    2: {  # 银
        "hi": (255, 255, 255), "mid": (220, 229, 241), "dark": (92, 108, 136),
        "face_hi": (26, 37, 60), "face_lo": (10, 16, 28),
        "num_hi": (255, 255, 255), "num_lo": (196, 208, 224),
        "glow": (200, 214, 238), "glow_a": 44,
    },
    3: {  # 铜
        "hi": (255, 224, 190), "mid": (224, 163, 106), "dark": (111, 58, 27),
        "face_hi": (28, 34, 51), "face_lo": (10, 15, 25),
        "num_hi": (255, 234, 214), "num_lo": (205, 139, 88),
        "glow": (220, 140, 80), "glow_a": 40,
    },
}


def _lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(len(a)))


def _mix_stops(stops, t):
    t = max(0.0, min(1.0, t))
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        if t <= t1:
            return _lerp(c0, c1, (t - t0) / max(1e-9, t1 - t0))
    return stops[-1][1]


def _diag_gradient(size: int, stops) -> Image.Image:
    """左上→右下 的金属斜向渐变（64px 计算后放大，省时且平滑）。"""
    small = Image.new("RGB", (64, 64))
    px = small.load()
    for y in range(64):
        for x in range(64):
            px[x, y] = _mix_stops(stops, (x + y) / 126.0)
    return small.resize((size, size), Image.BICUBIC)


def _vert_gradient(size: int, top, bottom) -> Image.Image:
    small = Image.new("RGB", (16, 64))
    px = small.load()
    for y in range(64):
        c = _lerp(top, bottom, y / 63.0)
        for x in range(16):
            px[x, y] = c
    return small.resize((size, size), Image.BICUBIC)


def _radial_alpha(size: int, max_alpha: int, power: float = 2.0) -> Image.Image:
    """中心亮、四周透明的径向 alpha（64px 计算后放大）。"""
    small = Image.new("L", (64, 64))
    px = small.load()
    c = 31.5
    for y in range(64):
        for x in range(64):
            d = (((x - c) ** 2 + (y - c) ** 2) ** 0.5) / c
            a = max(0.0, 1.0 - d) ** power
            px[x, y] = int(max_alpha * a)
    return small.resize((size, size), Image.BICUBIC)


def _ellipse_mask(size: int, radius: int) -> Image.Image:
    m = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(m)
    c = size // 2
    d.ellipse([c - radius, c - radius, c + radius, c + radius], fill=255)
    return m


def _ring_mask(size: int, r_out: int, r_in: int) -> Image.Image:
    m = _ellipse_mask(size, r_out)
    d = ImageDraw.Draw(m)
    c = size // 2
    d.ellipse([c - r_in, c - r_in, c + r_in, c + r_in], fill=0)
    return m


def _emblem_mask(size: int) -> Image.Image:
    emb = Image.open(EMBLEM).convert("RGBA")
    emb = emb.crop(emb.getbbox())
    # 和旧版一致：按高度缩放后居中放进正方形（月桂环/纹章保持比例）
    h = size
    w = round(emb.width * h / emb.height)
    emb = emb.resize((w, h), Image.LANCZOS)
    sq = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    sq.paste(emb, ((size - w) // 2, 0), emb)
    return sq.getchannel("A")


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    c = S // 2

    for rank, m in METALS.items():
        canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))

        # 1) 外发光：金属色柔光，金/银/铜氛围
        glow = Image.new("RGBA", (S, S), (*m["glow"], 0))
        glow.putalpha(_radial_alpha(S, m["glow_a"], 2.2))
        canvas.alpha_composite(glow)

        # 2) 月桂环：纹章着色（斜向金属渐变）
        wreath_side = int(S * 0.86)
        emb_mask = _emblem_mask(wreath_side)
        metal_stops = [(0.0, m["dark"]), (0.18, m["mid"]), (0.42, m["hi"]),
                       (0.62, m["mid"]), (0.86, m["dark"]), (1.0, m["mid"])]
        wreath = _diag_gradient(wreath_side, metal_stops).convert("RGBA")
        wreath.putalpha(emb_mask)
        canvas.alpha_composite(wreath, ((S - wreath_side) // 2, (S - wreath_side) // 2))

        # 3) 金属外环（斜向渐变）+ 上左高光/下右暗边
        r_out = int(S * 0.325)
        r_in = int(S * 0.285)
        ring = _diag_gradient(S, metal_stops).convert("RGBA")
        ring.putalpha(_ring_mask(S, r_out, r_in))
        canvas.alpha_composite(ring)
        d = ImageDraw.Draw(canvas)
        d.arc([c - r_out, c - r_out, c + r_out, c + r_out], 190, 330,
              fill=(*m["hi"], 220), width=max(1, SS // 2))
        d.arc([c - r_out, c - r_out, c + r_out, c + r_out], 20, 150,
              fill=(*m["dark"], 180), width=max(1, SS // 2))

        # 4) 深色章面 + 内圈细线
        face = _vert_gradient(S, m["face_hi"], m["face_lo"]).convert("RGBA")
        face.putalpha(_ellipse_mask(S, r_in - max(1, SS // 3)))
        canvas.alpha_composite(face)
        d = ImageDraw.Draw(canvas)
        d.ellipse([c - r_in + 2 * SS, c - r_in + 2 * SS,
                   c + r_in - 2 * SS, c + r_in - 2 * SS],
                  outline=(*m["mid"], 70), width=max(1, SS // 4))

        # 5) 数字：柔和阴影 + 暗色描边 + 金属渐变数字（Noto Serif SC Black）
        font = ImageFont.truetype(str(FONT), int(S * 0.42))
        tmask = Image.new("L", (S, S), 0)
        td = ImageDraw.Draw(tmask)
        td.text((c, c + int(S * 0.012)), str(rank), font=font, fill=255, anchor="mm")
        sh = tmask.filter(ImageFilter.GaussianBlur(1.6 * SS))
        sh_rgb = Image.new("RGBA", (S, S), (0, 0, 0, 150))
        sh_rgb.putalpha(sh)
        canvas.alpha_composite(sh_rgb, (0, int(2.2 * SS)))
        stroke = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        sd = ImageDraw.Draw(stroke)
        sd.text((c, c + int(S * 0.012)), str(rank), font=font,
                fill=(*m["dark"], 255), anchor="mm",
                stroke_width=max(1, int(S * 0.012)), stroke_fill=(*m["dark"], 255))
        canvas.alpha_composite(stroke)
        num_grad = _vert_gradient(S, m["num_hi"], m["num_lo"]).convert("RGBA")
        num_grad.putalpha(tmask)
        canvas.alpha_composite(num_grad)

        # 6) 1 名顶部加一颗小星冠，2/3 名保持简洁（仍靠金/银/铜+数字区分）
        if rank == 1:
            d = ImageDraw.Draw(canvas)
            cx, cy = c, int(S * 0.098)
            rr = S * 0.035
            pts = []
            for i in range(10):
                ang = -math.pi / 2 + i * math.pi / 5
                r = rr if i % 2 == 0 else rr * 0.45
                pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
            d.polygon(pts, fill=(*m["hi"], 245), outline=(*m["dark"], 220))

        icon = canvas.resize((SIZE, SIZE), Image.LANCZOS)
        icon.save(out_dir / f"rank_{rank}.png", format="PNG", optimize=True)

    print("wrote", [str(out_dir / f"rank_{i}.png") for i in (1, 2, 3)])


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    build(target)
