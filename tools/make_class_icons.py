# -*- coding: utf-8 -*-
"""从游戏解包图集生成统一职阶图标素材。

**素材规则：职阶图标优先使用解包切片**（``raw/apk_cn_*/assets_cn_*/_slices/
DownloadClassIconsAtlas``）。不抓 CDN、不从截图/旧图放大重绘；解包缺少某个
职阶/档位时脚本会明确列出缺项并以非零退出，提醒维护者补充解包切片后再生成，
不会静默用非解包素材替代。

输出（176×176，金档 ``cls_<class>.png``，银/铜带后缀）：

    python tools/make_class_icons.py
    python tools/make_class_icons.py --unpacked /path/to/DownloadClassIconsAtlas
    # 默认从 $FGO_WIKI/raw/apk_cn_*/assets_cn_*/_slices/DownloadClassIconsAtlas 找最新

``cls_unknown.png`` 是未知/未定位占位（问号）；游戏解包包内暂时没有官方
unknown 职阶图标切片，脚本保留现有占位并提醒补充，不拿 Pretender/13 号图标冒充。
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from PIL import Image

PKG = Path(__file__).resolve().parent.parent
OUT = PKG / "assets"
SIZE = 176

# 解包 DownloadClassIconsAtlas 切片映射：class -> tier -> 切片文件名。
# 全部来自 apk_cn_2.129.1/assets_cn_2.129.1/_slices/DownloadClassIconsAtlas；
# 同形状不同档位靠颜色区分（金=暖金、银=灰、铜=棕）。
UNPACKED_SLICES = {
    "saber": {"gold": "074__1041-436_83x83.png", "silver": "243__1-930_82x82.png",
              "bronze": "146__631-696_82x81.png"},
    "archer": {"gold": "229__1107-913_82x83.png", "silver": "242__83-929_82x84.png",
               "bronze": "081__795-449_82x83.png"},
    "lancer": {"gold": "016__1298-83_82x82.png", "silver": "084__385-450_82x83.png",
               "bronze": "101__794-532_83x82.png"},
    "rider": {"gold": "095__1123-519_82x82.png", "silver": "096__385-531_82x84.png",
              "bronze": "073__877-436_84x83.png"},
    "caster": {"gold": "159__1041-764_82x83.png", "silver": "118__385-614_82x82.png",
               "bronze": "047__904-288_82x84.png"},
    "assassin": {"gold": "115__1123-601_82x82.png", "silver": "142__385-695_82x83.png",
                 "bronze": "046__986-287_82x84.png"},
    "berserker": {"gold": "139__1123-683_82x82.png", "silver": "166__385-778_82x82.png",
                  "bronze": "010__1051-1_83x82.png"},
    "shielder": {"gold": "162__1123-765_82x82.png", "silver": "161__958-765_83x82.png",
                 "bronze": "012__1051-82_83x82.png"},
    "ruler": {"gold": "230__1189-913_82x83.png", "silver": "228__1025-912_82x83.png",
              "bronze": "023__1051-165_83x82.png"},
    "alterego": {"gold": "045__1150-269_82x82.png", "silver": "092__877-519_82x81.png",
                 "bronze": "168__631-778_82x82.png"},
    "avenger": {"gold": "113__1041-600_82x83.png", "silver": "007__1134-0_82x83.png",
                "bronze": "169__713-778_82x82.png"},
    "mooncancer": {"gold": "076__1122-437_83x82.png", "silver": "024__1134-165_82x82.png",
                   "bronze": "014__888-83_82x82.png"},
    "foreigner": {"gold": "053__1190-351_82x82.png", "silver": "093__959-519_82x82.png",
                  "bronze": "000__970-0_83x83.png"},
    "pretender": {"gold": "001__1298-0_82x83.png", "silver": "112__959-600_82x83.png",
                  "bronze": "011__970-82_83x83.png"},
    "beast": {"gold": "026__1298-165_82x83.png", "silver": "138__959-683_82x82.png",
              "bronze": "164__795-777_82x84.png"},
}
TIERS = ("gold", "silver", "bronze")

# 解包素材暂缺的职阶/档位：始终打印提醒，请维护者补充切片。
MISSING_UNPACKED = {
    "unknown": "未知/未定位职阶没有官方解包 unknown 切片（当前保留问号占位 cls_unknown.png）",
}


def _find_unpacked() -> Path | None:
    env = os.environ.get("FGO_APK_SLICES")
    if env and Path(env).expanduser().is_dir():
        return Path(env).expanduser()
    wiki = Path(os.environ.get("FGO_WIKI", "~/fgo-wiki")).expanduser()
    found = sorted(wiki.glob("raw/apk_cn_*/assets_cn_*/_slices/DownloadClassIconsAtlas"))
    return found[-1] if found else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--unpacked", default=str(_find_unpacked() or ""),
                    help="解包 DownloadClassIconsAtlas 切片目录；默认 $FGO_APK_SLICES 或 $FGO_WIKI/raw/apk_cn_* 最新")
    ap.add_argument("--out", default=str(OUT), help="输出 assets 目录")
    args = ap.parse_args()
    slices = Path(args.unpacked).expanduser() if args.unpacked else None
    if not slices or not slices.is_dir():
        print("⚠ 找不到解包切片目录：请用 --unpacked 指定 DownloadClassIconsAtlas，"
              "或设置 FGO_APK_SLICES / FGO_WIKI。", file=sys.stderr)
        return 2

    missing = []
    for cls, tiers in UNPACKED_SLICES.items():
        for tier in TIERS:
            if not (slices / tiers[tier]).is_file():
                missing.append(f"{cls}/{tier}: {tiers[tier]}")
    if missing:
        print("⚠ 缺少解包图标切片，请维护者补充后再生成：", file=sys.stderr)
        for item in missing:
            print("  -", item, file=sys.stderr)
        return 1

    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for cls, tiers in UNPACKED_SLICES.items():
        for tier in TIERS:
            src = slices / tiers[tier]
            dst = out / (f"cls_{cls}.png" if tier == "gold" else f"cls_{cls}_{tier}.png")
            Image.open(src).convert("RGBA").resize((SIZE, SIZE), Image.LANCZOS).save(
                dst, format="PNG", optimize=True)
            written.append(dst.name)

    for key, note in MISSING_UNPACKED.items():
        dst = out / f"cls_{key}.png"
        if not dst.is_file():
            print(f"⚠ 缺少解包职阶图标 {key} 且无占位文件 {dst}；请维护者补充。", file=sys.stderr)
            return 1
        print(f"⚠ 请补充解包素材：{note}；已保留 {dst.name}", file=sys.stderr)

    # 清理旧版编号占位/无底板符号文件，避免两套图标继续并存
    for old in ("cls_1.png", "cls_2.png", "cls_3.png", "cls_4.png", "cls_5.png",
                "cls_6.png", "cls_7.png", "cls_13.png"):
        (out / old).unlink(missing_ok=True)
    print("wrote", len(written), "files from unpacked slices →", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
