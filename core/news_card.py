# -*- coding: utf-8 -*-
"""官网公告卡（暗金公共骨架）：维护公告推送用。

输入是 news 表的一行；输出 1080 宽的截图卡。外框/页眉/装饰/.rule/.orn/居中页脚
与其它卡片一致，正文按“开场说明（按句分段）→ 维护时间 → 维护内容 → 维护补偿”
简洁排版；渲染失败时调用方回落纯文字。
"""
from __future__ import annotations

import hashlib
import html as _html
import json
from datetime import date
import re
from pathlib import Path

from . import render, store

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "news_card.html"

SOURCE = "数据来源　游戏官网　｜　版权所有　TYPE-MOON / FGO PROJECT"


def cache_dir() -> Path:
    d = store.file("cards")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    # 官网正文/维护内容会带 &times;、&amp; 等 HTML 实体；先还原再展示
    text = _html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _text_units(text: str) -> float:
    """估算文字宽度：中文约 1em，ASCII 约 0.55em。"""
    return sum(1.0 if ord(ch) > 0x2E7F else 0.55 for ch in text)


def _title_size(title: str) -> int:
    """长标题降字号：正常 44px；超过一行依次 40/36/34px，避免挤成两行以上。"""
    units = _text_units(title)
    for size in (44, 40, 36, 34):
        if units * size <= 900:
            return size
    return 34


def _summary_block(item: dict, summary: str) -> str:
    """开场说明按句号/叹号/问号分段；无内容时返回空串（不留空白块）。"""
    text = _clean(item.get("intro") or summary)
    if not text:
        return ""
    if len(text) > 400:
        text = text[:400].rstrip() + "……"
    sentences = [x.strip() for x in re.split(r"(?<=[。！？])", text) if x.strip()]
    if not sentences:
        sentences = [text]
    paras = "".join(f'<div class="para">{_html.escape(x)}</div>' for x in sentences)
    return f'<div class="summary">{paras}</div>'



def news_html(item: dict) -> str:
    esc = _html.escape
    title = _clean(item.get("title", ""))
    summary = _clean(item.get("summary", ""))
    meta = [f"发布　{esc(_clean((item.get('ctime') or '')[:16]))}"]
    WEEK = "一二三四五六日"

    def _weekday(d: str) -> str:
        try:
            y, m, dd = int(d[0:4]), int(d[5:7]), int(d[8:10])
            return "周" + WEEK[date(y, m, dd).weekday()]
        except Exception:
            return ""

    ms, me = (item.get("maint_start") or ""), (item.get("maint_end") or "")
    time_band = ""
    if ms:
        day, hm = ms[:10], ms[11:]
        end_txt = me[11:] if (me and me[:10] == day) else (me or "")
        pretty = f"{int(day[5:7])}月{int(day[8:10])}日"
        est = "（预计）" if str(item.get("maint_est") or "0").strip() == "1" else ""
        span = f"{hm}~{end_txt}{est}" if end_txt else hm
        time_band = (f'<div class="band"><span class="k">维护时间</span>'
                     f'<span class="d2">{pretty} {_weekday(day)}</span>'
                     f'<span class="v">{span}</span></div>')

    items_block = ""
    try:
        items = json.loads(item.get("contents") or "[]")
    except Exception:
        items = []
    if items:
        rows = "".join(
            f'<div class="it"><i>{i}</i><span>{esc(_clean(str(x)))}</span></div>'
            for i, x in enumerate(items[:12], start=1)
        )
        items_block = (f'<div class="block"><div class="bh"><i></i><b>维护内容</b></div>'
                       f'<div class="items">{rows}</div></div>')

    comp = (item.get("comp") or "").strip()
    comp_time = (item.get("comp_time") or "").strip()
    comp_to = (item.get("comp_to") or "").strip()
    comp_block = ""
    if comp or comp_time or comp_to:
        rows = []
        if comp:
            rows.append(f'<div class="row"><i>补偿内容</i><b class="hl">{esc(_clean(comp))}</b></div>')
        if comp_time:
            rows.append(f'<div class="row"><i>发放时间</i><b>{esc(_clean(comp_time))}</b></div>')
        if comp_to:
            rows.append(f'<div class="row"><i>补偿对象</i><b>{esc(_clean(comp_to))}</b></div>')
        comp_block = ('<div class="block"><div class="bh"><i></i><b>维护补偿</b></div>'
                      f'<div class="comp">{"".join(rows)}</div></div>')

    summary_block = _summary_block(item, summary)

    html = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {
        "TITLE": esc(title),
        "TITLE_SIZE": str(_title_size(title)),
        "META": "<span>　·　</span>".join(meta),
        "SOURCE": SOURCE,
        "TIME_BAND": time_band,
        "ITEMS_BLOCK": items_block,
        "COMP_BLOCK": comp_block,
        "SUMMARY": summary_block,
    }.items():
        html = html.replace("{{%s}}" % key, val)
    left = [m for m in html.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"模板还有未填充占位符：{left[:3]}")
    return html


async def get_news_png(item: dict, quality: str = "std") -> bytes | None:
    if not render.available():
        return None
    key = hashlib.sha1(
        (news_html(item) + quality).encode("utf-8")
    ).hexdigest()[:12]
    path = cache_dir() / f"news_{item.get('id', '0')}_{key}.img"
    if path.is_file():
        return path.read_bytes()
    png = await render.render_png(
        news_html(item), TEMPLATE.parent, quality=quality, bleed=40, margin=8
    )
    try:
        path.write_bytes(png)
        for stale in path.parent.glob(f"news_{item.get('id', '0')}_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
