# -*- coding: utf-8 -*-
"""从 fgo-wiki 的官方菱形职阶图标生成随包职阶素材。

来源：``<fgo-wiki>/assets/classes/{class}_{gold|silver|bronze}.png``（80×80 官方徽章）。
输出（176×176，金档 ``cls_<class>.png``，银/铜带后缀，未知职阶 ``cls_unknown.png``）：

    FGO_WIKI=~/fgo-wiki .venv/bin/python tools/make_class_icons.py
    # 或 python tools/make_class_icons.py --wiki /path/to/fgo-wiki

所有普通职阶、特殊职阶和兽阶使用同一套官方菱形徽章；不再输出无底板符号或问号占位。
兽阶官方源只有金/银，缺的铜档由银档临时染铜；未知占位取官方 13 号图标。
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from PIL import Image, ImageOps

PKG = Path(__file__).resolve().parent.parent
OUT = PKG / "assets"

CLASSES = (
    "saber", "archer", "lancer", "rider", "caster", "assassin", "berserker",
    "shielder", "ruler", "alterego", "avenger", "mooncancer", "foreigner",
    "pretender", "beast",
)
TIERS = ("gold", "silver", "bronze")
SIZE = 176


def _resize(src: Path) -> Image.Image:
    im = Image.open(src).convert("RGBA")
    return im.resize((SIZE, SIZE), Image.LANCZOS)


def _bronze_from_silver(src: Path) -> Image.Image:
    """兽阶缺官方铜档：按银档明暗染成铜色占位（当前无低星兽，不影响主要展示）。"""
    im = Image.open(src).convert("RGBA")
    gray = ImageOps.grayscale(im)
    colored = ImageOps.colorize(
        gray, black=(54, 31, 16), mid=(170, 96, 52), white=(255, 206, 164))
    colored.putalpha(im.getchannel("A"))
    return colored.resize((SIZE, SIZE), Image.LANCZOS)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", default=os.environ.get("FGO_WIKI", "~/fgo-wiki"),
                    help="fgo-wiki 路径（默认 $FGO_WIKI 或 ~/fgo-wiki）")
    ap.add_argument("--out", default=str(OUT), help="输出 assets 目录")
    args = ap.parse_args()
    src_dir = Path(args.wiki).expanduser() / "assets" / "classes"
    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    written = []
    for cls in CLASSES:
        for tier in TIERS:
            src = src_dir / f"{cls}_{tier}.png"
            dst = out / (f"cls_{cls}.png" if tier == "gold" else f"cls_{cls}_{tier}.png")
            if src.is_file():
                icon = _resize(src)
            elif cls == "beast" and tier == "bronze":
                silver = src_dir / "beast_silver.png"
                if not silver.is_file():
                    raise SystemExit(f"缺少源文件：{src}")
                icon = _bronze_from_silver(silver)
            else:
                raise SystemExit(f"缺少源文件：{src}")
            icon.save(dst, format="PNG", optimize=True)
            written.append(dst.name)

    unknown_src = src_dir / "13_gold.png"
    if not unknown_src.is_file():
        raise SystemExit(f"缺少未知职阶图标：{unknown_src}")
    _resize(unknown_src).save(out / "cls_unknown.png", format="PNG", optimize=True)
    written.append("cls_unknown.png")

    # 清理旧版编号占位/无底板符号文件，避免两套图标继续并存
    for old in ("cls_1.png", "cls_2.png", "cls_3.png", "cls_4.png", "cls_5.png",
                "cls_6.png", "cls_7.png", "cls_13.png"):
        (out / old).unlink(missing_ok=True)
    print("wrote", len(written), "files →", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
