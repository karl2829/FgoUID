# -*- coding: utf-8 -*-
"""设置卡：一张小图说清楚当前偏好和对应指令。

尺寸比其它卡窄（840 vs 1080）——设置项少、纯文字，拉满 1080 会显得空。
出图失败或用户关了出图时，调用方仍然发 ``format_settings()`` 的纯文字版。
"""
from __future__ import annotations

import hashlib
import html as _html
from pathlib import Path

from . import render, store
from .settings import CHOICES, LABELS, all_of, scope_of

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "settings_card.html"
WIDTH, BLEED, MARGIN = 1080, 24, 8

CMDS = [
    ("fgo设置出图 开/关", "关掉后所有卡片命令只回文字"),
    ("fgo设置语言 中/日", "从者卡/礼装卡的名称语言"),
    ("fgo设置画质 高清/标准/省流", "1.3MB ／ 360KB ／ 200KB"),
    ("fgo设置技能 完整/精简", "技能数值全列，还是只看 Lv.1/6/10"),
    ("fgo设置 数据进度 国服/最新", "从者数据按「国服已实装」或「最新（日服）」展示"),
    ("fgo设置公告 开/关", "订阅官网维护公告（8-23 点每小时）"),
    ("fgo设置 抽卡记录 开/关", "累积保留逐抽记录（全局，默认开）"),
    ("fgo设置限频 <次数>", "每分钟最多几条指令，0 = 不限（默认 12）"),
    ("fgo下载资源", "后台预热立绘／图标，减少首次出图等待"),
]


def model_for(ev) -> dict:
    scope = scope_of(ev)
    cur = all_of(scope)
    where = "本群" if scope.startswith("g:") else "私聊"
    items = []
    from .settings import hist_on

    for key in ("image", "lang", "quality", "skill", "region", "notice", "rate"):
        val = cur.get(key)
        shown = CHOICES.get(key, {}).get(val, str(val)) if CHOICES.get(key) else f"{val} 次/分"
        # 画质那串太长，卡上只留括注前的短名
        shown = shown.split("（")[0]
        items.append({"k": LABELS[key], "v": shown})
    from .settings import CHOICES as _CH

    items.append({"k": "抽卡记录", "v": _CH["hist"][hist_on()].split("（")[0]})
    return {"where": where, "items": items}


def settings_html(model: dict) -> str:
    esc = _html.escape
    cur = "".join(f'<div class="b"><div class="k">{esc(i["k"])}</div>'
                  f'<div class="v">{esc(i["v"])}</div></div>' for i in model["items"])
    cmds = "".join(f'<div class="cmd"><div class="k">{esc(k)}</div>'
                   f'<div class="d">{esc(d)}</div></div>' for k, d in CMDS)
    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {"WHERE": esc(model["where"]), "CUR": cur, "CMDS": cmds}.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"设置卡模板还有未填充占位符：{left[:3]}")
    return html


async def get_settings_png(ev, quality: str = "std") -> bytes | None:
    if not render.available():
        return None
    model = model_for(ev)
    html = settings_html(model)
    # 画布参数也进 key：只改宽高/裁边时缓存才不会命中旧图
    sig = f"|{WIDTH}x{BLEED}x{MARGIN}"
    key = hashlib.sha1((html + quality + sig).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"set_{key}.img"
    if path.is_file():
        return path.read_bytes()
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  width=WIDTH, bleed=BLEED, margin=MARGIN)
    try:
        path.write_bytes(png)
        for stale in folder.glob("set_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
