# -*- coding: utf-8 -*-
"""抽卡排行卡：群头像横幅 + 榜单 + 你的排名。

云图：群头像 ``p.qlogo.cn/gh/<gid>/<gid>/640``、QQ 头像 ``q1.qlogo.cn``；
两者都走 ``card_fetch`` 的 ``art/`` 缓存，下载失败用占位符，不阻塞出图。
显示名用 QQ 昵称；前 3 名用本地游戏风素材 ``assets/rank_[123].png``。
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
import time
from pathlib import Path

from . import render, store
from .gacha_rank import MIN_DRAWS, TOP_N

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "gacha_rank_card.html"
GROUP_AVATAR = "https://p.qlogo.cn/gh/{gid}/{gid}/640"
QQ_AVATAR = "https://q1.qlogo.cn/g?b=qq&nk={qq}&s=100"


def avatar_map(data: dict) -> dict[str, str]:
    """卡片需要的远端头像：群头像 + 展示行 / 自己那一行的 QQ 头像。"""
    out: dict[str, str] = {}
    gid = str(data.get("gid") or "")
    if gid.isdigit():
        out["group.png"] = GROUP_AVATAR.format(gid=gid)
    qqs = set()
    for r in data.get("rows") or []:
        qqs.add(str(r.get("qq") or ""))
    qqs.add(str((data.get("self") or {}).get("qq") or ""))
    for qq in qqs:
        if qq.isdigit():
            out[f"qq_{qq}.png"] = QQ_AVATAR.format(qq=qq)
    return out


def _avail(images: dict) -> set[str]:
    return {k.rsplit("/", 1)[-1] for k in images}


def _group_html(avail: set[str]) -> str:
    if "group.png" in avail:
        return '<div class="gav"><img src="../assets/group.png"></div>'
    return '<div class="gav noimg">群</div>'


def _avatar(qq: str, avail: set[str], cls: str, name: str) -> str:
    esc = _html.escape
    if qq.isdigit() and f"qq_{qq}.png" in avail:
        return f'<img class="{cls}" src="../assets/qq_{qq}.png">'
    initial = (str(name or "").strip()[:1] or "你")
    return f'<div class="{cls} noimg">{esc(initial)}</div>'


def _rank_html(rank: int) -> str:
    if 1 <= rank <= 3:
        return (f'<div class="rk"><img class="rkimg" '
                f'src="../assets/rank_{rank}.png"></div>')
    return f'<div class="rk"><div class="rn">{rank}</div></div>'


def _row_html(r: dict, avail: set[str]) -> str:
    esc = _html.escape
    rank = int(r.get("rank") or 0)
    qq = str(r.get("qq") or "")
    name = str(r.get("name") or "群友")
    av = _avatar(qq, avail, "av", name)
    me = " me" if r.get("me") else ""
    chip = '<span class="y">你</span>' if r.get("me") else ""
    color = esc(str(r.get("color") or "#E3C36B"))
    tier_style = esc(str(r.get("style") or f"color:{color}"))
    rate_txt = f'{float(r.get("rate") or 0):.2f}'
    avg_txt = f'{float(r.get("avg") or 0):.1f}'
    five_txt = str(int(r.get("five") or 0))
    draws_txt = f'{int(r.get("draws") or 0):,}'
    tier_txt = esc(str(r.get("tier") or ""))

    def _val(text: str, unit: str = "") -> str:
        unit_html = f'<s>{unit}</s>' if unit else ""
        return f'<div class="v" style="{tier_style}">{text}{unit_html}</div>'

    return (
        f'<div class="row{me}">'
        + _rank_html(rank)
        + f'<div class="avw">{av}</div>'
        + f'<div class="who"><div class="nm">{esc(name)}{chip}</div>'
        + f'<div class="uid">UID {esc(str(r.get("code") or ""))}'
        + f'<span class="sep">　·　</span>'
        + f'<span style="{tier_style}">{tier_txt}</span>'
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


def _self_html(data: dict, avail: set[str]) -> str:
    s = data.get("self") or {}
    if not s:
        return ""
    esc = _html.escape
    qq = str(s.get("qq") or "")
    name = str(s.get("name") or "")
    av = _avatar(qq, avail, "sav", name or "你")
    kind = s.get("kind")
    if kind == "rank":
        color = esc(str(s.get("color") or "#E3C36B"))
        tier_style = esc(str(s.get("style") or f"color:{color}"))
        rank = int(s.get("rank") or 0)
        rate = f'{float(s.get("rate") or 0):.2f}'
        avg = f'{float(s.get("avg") or 0):.1f}'
        draws = f'{int(s.get("draws") or 0):,}'
        return (
            '<div class="selfbar">'
            f'<div class="savw">{av}</div>'
            '<div class="stx"><div class="sl">你的排名</div>'
            f'<div class="sr"><b style="{tier_style}">第 {rank} 名</b>'
            f'<span class="sn">{esc(name)}</span></div></div>'
            f'<div class="sv" style="{tier_style}">{rate}<i>%</i></div>'
            f'<div class="sv">{avg}<i>抽/五星</i></div>'
            f'<div class="sv">{draws}<i>抽</i></div>'
            '</div>'
        )
    label = "你的排名" if kind in ("unqualified", "not_in_group") else "你的状态"
    if kind == "unqualified":
        txt = (f'未上榜 · 总抽数 {int(s.get("draws") or 0):,}'
               f'（未满 {MIN_DRAWS}）')
    elif kind == "unbound":
        txt = "未绑定 FGOUID 账号 · 先 fgo登录 / fgo导入"
    elif kind == "no_data":
        txt = "暂无抽卡汇总 · 先 fgo刷新"
    else:
        txt = "未进入本群排行"
    return ('<div class="selfbar dim">'
            f'<div class="savw">{av}</div>'
            f'<div class="stx"><div class="sl">{label}</div>'
            f'<div class="sr">{esc(txt)}</div></div></div>')


def html(data: dict, avail: set[str] | None = None) -> str:
    esc = _html.escape
    avail = avail or set()
    tpl = TEMPLATE.read_text(encoding="utf-8")
    members = int(data.get("members") or 0)
    eligible = int(data.get("eligible") or 0)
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
    mode = str(data.get("mode") or "欧")
    repl = {
        "GROUP_AV": _group_html(avail),
        "MODE": esc(mode),
        "MODE_CLS": "fei" if mode == "非" else "ou",
        "HERO_IMG": "gacha_rank_bg_fei.png" if mode == "非" else "gacha_rank_bg_ou.png",
        "DATE": date,
        "MEMBERS": str(members),
        "ELIGIBLE": str(eligible),
        "MIN_DRAWS": str(MIN_DRAWS),
        "BODY": body,
        "MORE": more,
        "SELF": _self_html(data, avail),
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
                                  bleed=40, margin=8)
    try:
        path.write_bytes(png)
        for stale in folder.glob("gacha_rank_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
