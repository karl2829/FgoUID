# -*- coding: utf-8 -*-
"""抽卡排行卡：群头像横幅 + 排行说明 + 榜单。

云图：群头像 ``p.qlogo.cn/gh/<gid>/<gid>/640``、QQ 头像 ``q1.qlogo.cn``；
两者都走 ``card_fetch`` 的 ``art/`` 缓存，下载失败用占位符，不阻塞出图。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
import time
from pathlib import Path

from . import nickname, render, store
from .gacha_rank import MIN_DRAWS, TOP_N

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "gacha_rank_card.html"
GROUP_AVATAR = "https://p.qlogo.cn/gh/{gid}/{gid}/640"
QQ_AVATAR = "https://q1.qlogo.cn/g?b=qq&nk={qq}&s=100"


def avatar_map(data: dict) -> dict[str, str]:
    """卡片需要的远端头像：群头像 + 每个展示行的 QQ 头像。"""
    out: dict[str, str] = {}
    gid = str(data.get("gid") or "")
    if gid.isdigit():
        out["group.png"] = GROUP_AVATAR.format(gid=gid)
    for r in data.get("rows") or []:
        qq = str(r.get("qq") or "")
        if qq.isdigit():
            out[f"qq_{qq}.png"] = QQ_AVATAR.format(qq=qq)
    return out


def _avail(images: dict) -> set[str]:
    return {k.rsplit("/", 1)[-1] for k in images}


def _group_html(avail: set[str]) -> str:
    if "group.png" in avail:
        return '<div class="gav"><img src="../assets/group.png"></div>'
    return '<div class="gav noimg">群</div>'


def _row_html(r: dict, avail: set[str]) -> str:
    esc = _html.escape
    rank = int(r.get("rank") or 0)
    rc = ("r1" if rank == 1 else "r2" if rank == 2
          else "r3" if rank == 3 else "rn")
    qq = str(r.get("qq") or "")
    av_name = f"qq_{qq}.png"
    if av_name in avail:
        av = f'<img class="av" src="../assets/{esc(av_name)}">'
    else:
        initial = esc(nickname.plain(r.get("name") or "")[:1] or "?")
        av = f'<div class="av noimg">{initial}</div>'
    me = " me" if r.get("me") else ""
    chip = '<span class="y">你</span>' if r.get("me") else ""
    color = esc(str(r.get("color") or "#E3C36B"))
    stroke = esc(str(r.get("stroke") or ""))
    stroke_w = esc(str(r.get("stroke_w") or ""))
    shine = str(r.get("shine") or "")
    name = nickname.to_html(str(r.get("name") or "未知御主"))
    gap = '<div class="gap">· · ·</div>' if r.get("gap_before") else ""
    rate_txt = f'{float(r.get("rate") or 0):.2f}'
    avg_txt = f'{float(r.get("avg") or 0):.1f}'
    five_txt = str(int(r.get("five") or 0))
    draws_txt = f'{int(r.get("draws") or 0):,}'
    tier_txt = esc(str(r.get("tier") or ""))

    def _val(text: str, unit: str = "") -> str:
        unit_html = f'<s>{unit}</s>' if unit else ""
        if shine:
            body = (f'<span style="display:inline-block;background:{shine};'
                    f'-webkit-background-clip:text;background-clip:text;'
                    f'color:transparent;-webkit-text-stroke:{stroke_w} '
                    f'{stroke}">{text}</span>')
        elif stroke:
            body = (f'<span style="display:inline-block;color:{color};'
                    f'-webkit-text-stroke:{stroke_w} {stroke}">'
                    f'{text}</span>')
        else:
            body = text
        return f'<div class="v" style="color:{color}">{body}{unit_html}</div>'

    if shine:
        tier_html = (f'<span style="display:inline-block;background:{shine};'
                     f'-webkit-background-clip:text;background-clip:text;'
                     f'color:transparent;-webkit-text-stroke:0.6px '
                     f'{stroke}">{tier_txt}</span>')
    elif stroke:
        tier_html = (f'<span style="color:{color};'
                     f'-webkit-text-stroke:0.35px {stroke}">'
                     f'{tier_txt}</span>')
    else:
        tier_html = f'<span style="color:{color}">{tier_txt}</span>'

    return (
        gap
        + f'<div class="row{me}">'
        + f'<div class="rk {rc}">{rank}</div>'
        + f'<div class="avw">{av}</div>'
        + f'<div class="who"><div class="nm">{name}{chip}</div>'
        + f'<div class="uid">UID {esc(str(r.get("code") or ""))}'
        + f'<span class="sep">　·　</span>{tier_html}'
        + '</div></div>'
        + f'<div class="st rate"><div class="k">出货率</div>'
        + _val(rate_txt, "%") + '</div>'
        + f'<div class="st avg"><div class="k">平均</div>'
        + _val(avg_txt, "抽/五星") + '</div>'
        + f'<div class="st five"><div class="k">五星总数</div>'
        + _val(five_txt, "骑") + '</div>'
        + f'<div class="st draws"><div class="k">总抽数</div>'
        + _val(draws_txt) + '</div>'
        + '</div>'
    )


def html(data: dict, avail: set[str] | None = None) -> str:
    esc = _html.escape
    avail = avail or set()
    tpl = TEMPLATE.read_text(encoding="utf-8")
    members = int(data.get("members") or 0)
    eligible = int(data.get("eligible") or 0)
    below = int(data.get("below") or 0)
    no_model = int(data.get("no_model") or 0)
    note1 = (f"本群识别到 {members} 位已绑定玩家，仅显示总抽数 &gt; {MIN_DRAWS} 的 "
             f"{eligible} 位")
    extra = []
    if below:
        extra.append(f"{below} 位未达标")
    if no_model:
        extra.append(f"{no_model} 位数据待刷新")
    if extra:
        note1 += f"（另有 {'、'.join(extra)}）"
    ts = int(data.get("generated_at") or 0) or int(time.time())
    date = time.strftime("%Y-%m-%d", time.localtime(ts))
    body = "".join(_row_html(r, avail) for r in data.get("rows") or [])
    if not body:
        body = '<div class="empty">本群暂无总抽数达标的玩家</div>'
    truncated = int(data.get("truncated") or 0)
    more = ""
    if truncated:
        more = (f'<div class="more">仅展示前 {TOP_N} 名 · '
                f'另有 {truncated} 位达标未展示</div>')
    if members < 3:
        more += ('<div class="more hint">群友在本群发送任意 fgo 指令即可加入排行</div>')
    repl = {
        "GROUP_AV": _group_html(avail),
        "MODE": esc(str(data.get("mode") or "欧")),
        "MODE_CLS": "fei" if str(data.get("mode") or "欧") == "非" else "ou",
        "DATE": date,
        "MEMBERS": str(members),
        "NOTE1": note1,
        "NOTE2": "按累计出货率排名，欧非分界线 1.00%（官方五星基准）",
        "NOTE3": "出货率口径同 fgo抽卡记录",
        "BODY": body,
        "MORE": more,
    }
    for k, v in repl.items():
        tpl = tpl.replace("{{%s}}" % k, v)
    left = [m for m in tpl.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"抽卡排行模板还有未填充占位符：{left[:3]}")
    return tpl


async def get_png(data: dict, quality: str = "hd") -> bytes | None:
    if not render.available():
        return None
    mapping = avatar_map(data)
    images: dict[str, bytes] = {}
    if mapping:
        from ..card import fetch as card_fetch

        images = await asyncio.to_thread(card_fetch.remote_images, mapping, 10)
    h = html(data, _avail(images))
    key = hashlib.sha1((h + quality).encode("utf-8")).hexdigest()[:12]
    folder = store.file("cards")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"gacha_rank_{key}.img"
    if path.is_file():
        return path.read_bytes()
    png = await render.render_png(h, TEMPLATE.parent, quality=quality,
                                  extra_images=images, width=1080,
                                  bleed=28, margin=8)
    try:
        path.write_bytes(png)
        for stale in folder.glob("gacha_rank_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
