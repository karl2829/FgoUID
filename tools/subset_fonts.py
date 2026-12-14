#!/usr/bin/env python3
"""把开源衬线字体裁成子集（只保留 wiki 数据里实际出现的字符）。

用法（需要先把源字体下载到本地）：
  pip install fonttools brotli
  python tools/subset_fonts.py \
      --shippori /path/ShipporiMincho-Bold.ttf \
      --noto /path/NotoSerifSC[wght].ttf

产物写到 assets/fonts/：
  ShipporiMincho-Bold.subset.ttf   （日文衬线，OFL）
  NotoSerifSC-Black.subset.ttf      （中文衬线，OFL，变量字体先实例化到 700）
记得同时保留 OFL-ShipporiMincho.txt / OFL-NotoSerifSC.txt。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import zlib
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "fgo.db"
OUT = ROOT / "assets" / "fonts"

EXTRA = "宝具技能指令卡属性阵营性别职阶图鉴编号星级持有追加开放条件强化前后效果提升" \
        "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz" \
        "・、。，．：；！？（）【】「」『』—…／·＋－%％★☆ "


def collect_chars() -> str:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    chars: set[str] = set()

    def add(v):
        if isinstance(v, str):
            chars.update(v)

    def walk(o):
        if isinstance(o, str):
            add(o)
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    try:
        for name, name_jp, aliases in con.execute(
                "SELECT name_cn, name_jp, aliases FROM servant_entities"):
            add(name); add(name_jp); add(aliases)
        for cur, latest in con.execute("SELECT current_data, latest_data FROM servant_card_entities"):
            for blob in (cur, latest):
                if not blob:
                    continue
                try:
                    walk(json.loads(zlib.decompress(blob)))
                except Exception:
                    pass
        for name, name_jp in con.execute("SELECT name, name_jp FROM craft_essences"):
            add(name)
            add(name_jp)
    finally:
        con.close()
    chars.update(EXTRA)
    return "".join(sorted(chars))


def subset_font(src: Path, dst: Path, text: str, weight: int | None = None) -> None:
    font = TTFont(src)
    if weight and "fvar" in font:
        instantiateVariableFont(font, {"wght": weight}, inplace=True)
        names = {1: "Noto Serif SC", 2: "Bold", 4: "Noto Serif SC Bold",
                 6: "NotoSerifSC-Bold", 16: "Noto Serif SC", 17: "Bold"}
        for rec in font["name"].names:
            if rec.nameID in names:
                rec.string = names[rec.nameID]
        font["OS/2"].usWeightClass = weight
    opts = subset.Options()
    opts.layout_features = ["*"]
    opts.name_IDs = ["*"]
    opts.name_legacy = True
    opts.name_languages = ["*"]
    opts.notdef_outline = True
    opts.recommended_glyphs = True
    opts.glyph_names = True
    opts.symbol_cmap = True
    opts.legacy_cmap = True
    sub = subset.Subsetter(options=opts)
    sub.populate(text=text)
    sub.subset(font)
    font.save(dst)
    print(f"  → {dst.name} ({dst.stat().st_size / 1024 / 1024:.2f}MB)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shippori", type=Path, help="ShipporiMincho-Bold.ttf")
    ap.add_argument("--noto", type=Path, help="NotoSerifSC[wght].ttf")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    text = collect_chars()
    print(f"字符集：{len(text)} 个")
    if a.shippori:
        subset_font(a.shippori, OUT / "ShipporiMincho-Bold.subset.ttf", text)
    if a.noto:
        subset_font(a.noto, OUT / "NotoSerifSC-Black.subset.ttf", text, weight=900)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
