# -*- coding: utf-8 -*-
"""生成抽卡排行前三名的本地素材：assets/rank_1.png ~ rank_3.png。

用游戏纹章 ``assets/emblem.png`` 的月桂环做底，金/银/铜配色 + 名次数字；
只在需要重做素材时手动运行（需要 Pillow，容器里有）：

    docker exec -i ng-gscore python /gsuid_core/gsuid_core/plugins/FGOUID/tools/make_rank_icons.py
    docker cp ng-gscore:/gsuid_core/gsuid_core/plugins/FGOUID/assets/rank_1.png assets/

脚本默认写回插件 assets/ 目录；跑完把三张 PNG 一起提交即可。
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PKG = Path(__file__).resolve().parent.parent
EMBLEM = PKG / "assets" / "emblem.png"
FONT = PKG / "assets" / "fonts" / "NotoSerifSC-Black.subset.ttf"
OUT = PKG / "assets"

COLORS = {
    1: ("#E3C36B", "#FFF3C4", "#231A08"),   # 金
    2: ("#C9D4E2", "#FFFFFF", "#1A2230"),   # 银
    3: ("#C98B5A", "#FFE0C0", "#241812"),   # 铜
}


def main() -> None:
    emb = Image.open(EMBLEM).convert("RGBA")
    emb = emb.crop(emb.getbbox())
    side = max(emb.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(emb, ((side - emb.width) // 2, (side - emb.height) // 2), emb)
    emb = sq

    for rank, (metal, light, dark) in COLORS.items():
        size = 128
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        icon = emb.resize((116, 116), Image.LANCZOS)
        tint = Image.new("RGBA", icon.size, metal)
        tint.putalpha(icon.getchannel("A"))
        canvas.paste(tint, (6, 6), tint)
        d = ImageDraw.Draw(canvas)
        d.ellipse([64 - 37, 64 - 37, 64 + 37, 64 + 37], fill=dark,
                  outline=metal, width=2)
        d.ellipse([64 - 41, 64 - 41, 64 + 41, 64 + 41], outline=metal, width=1)
        font = ImageFont.truetype(str(FONT), 46)
        d.text((64, 65), str(rank), font=font, fill=light, anchor="mm",
               stroke_width=1, stroke_fill=metal)
        canvas.save(OUT / f"rank_{rank}.png")
    print("wrote", [str(OUT / f"rank_{i}.png") for i in (1, 2, 3)])


if __name__ == "__main__":
    main()
