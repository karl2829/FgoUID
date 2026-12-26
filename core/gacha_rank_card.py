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
        + '<span class="sep">·</span>'
        + f'<span style="{tier_style}">{tier_txt}</span>'
        + '</div></div>'
        + f'<div class="st rate">{_val(rate_txt, "%")}</div>'
        + f'<div class="st avg">{_val(avg_txt, "抽/五星")}</div>'
        + f'<div class="st five">{_val(five_txt, "骑")}</div>'
        + f'<div class="st draws">{_val(draws_txt)}</div>'
        + '</div>'
    )


def _podium_html(rows: list[dict], avail: set[str]) -> str:
    """前 3 名领奖台卡片；3 人时按 2-1-3 排列突出第一名。"""
    esc = _html.escape
    by = {int(r.get("rank") or 0): r for r in rows
          if 1 <= int(r.get("rank") or 0) <= 3}
    order = [2, 1, 3] if len(by) == 3 else sorted(by)
    cards = []
    for rank in order:
        r = by[rank]
        qq = str(r.get("qq") or "")
        name = str(r.get("name") or "群友")
        av = _avatar(qq, avail, "av", name)
        color = esc(str(r.get("color") or "#E3C36B"))
        tier_style = esc(str(r.get("style") or f"color:{color}"))
        rate_txt = f'{float(r.get("rate") or 0):.2f}'
        avg_txt = f'{float(r.get("avg") or 0):.1f}'
        five_txt = str(int(r.get("five") or 0))
        draws_txt = f'{int(r.get("draws") or 0):,}'
        tier_txt = esc(str(r.get("tier") or ""))
        cards.append(
            f'<div class="pcard p{rank}{" me" if r.get("me") else ""}">'
            f'<div class="p-rank"><img class="rkimg" '
            f'src="../assets/rank_{rank}.png"></div>'
            + ('<div class="p-you">你</div>' if r.get("me") else "")
            + f'<div class="p-avw">{av}</div>'
            + f'<div class="p-name">{esc(name)}</div>'
            + f'<div class="p-meta">UID {esc(str(r.get("code") or ""))}'
            + '<span class="sep">·</span>'
            + f'<span style="{tier_style}">{tier_txt}</span></div>'
            + '<div class="p-rate"><div class="k">出货率</div>'
            + f'<div class="v" style="{tier_style}">{rate_txt}<s>%</s></div></div>'
            + '<div class="p-stats">'
            + '<div><div class="k">平均</div>'
            + f'<div class="v" style="{tier_style}">{avg_txt}<s>抽/五星</s></div></div>'
            + '<div><div class="k">五星总数</div>'
            + f'<div class="v" style="{tier_style}">{five_txt}<s>骑</s></div></div>'
            + '<div><div class="k">总抽数</div>'
            + f'<div class="v" style="{tier_style}">{draws_txt}</div></div>'
            + '</div></div>'
        )
    return '<div class="podium">' + ''.join(cards) + '</div>'


def _self_html(data: dict, avail: set[str]) -> str:
    s = data.get("self") or {}
    if not s:
        return ""
    esc = _html.escape
    qq = str(s.get("qq") or "")
    name = str(s.get("name") or "")
    av = _avatar(qq, avail, "av", name or "你")
    kind = s.get("kind")
    if kind == "rank":
        color = esc(str(s.get("color") or "#E3C36B"))
        tier_style = esc(str(s.get("style") or f"color:{color}"))
        rank = int(s.get("rank") or 0)
        total = max(int(data.get("eligible") or 0), rank)
        gap = max(0, rank - TOP_N)
        rate = f'{float(s.get("rate") or 0):.2f}'
        avg = f'{float(s.get("avg") or 0):.1f}'
        five = str(int(s.get("five") or 0))
        draws = f'{int(s.get("draws") or 0):,}'
        tier = esc(str(s.get("tier") or ""))
        return (
            '<div class="mine mine-rank">'
            '<div class="mine-hd"><div class="mine-kicker">你的排名</div>'
            f'<div class="mine-rank-text">第 {rank} 名'
            f'<span class="mine-total">/ 共 {total} 位达标</span></div></div>'
            '<div class="mine-body">'
            f'{av}'
            f'<div class="mine-id"><div class="mine-name">{esc(name)}'
            '<span class="y">你</span></div>'
            f'<div class="mine-sub">UID {esc(str(s.get("code") or ""))}'
            '<span class="sep">·</span>'
            f'<span style="{tier_style}">{tier}</span></div></div>'
            '<div class="mine-stats">'
            f'<div class="mst"><div class="k">出货率</div><div class="v" style="{tier_style}">{rate}<s>%</s></div></div>'
            f'<div class="mst"><div class="k">平均</div><div class="v" style="{tier_style}">{avg}<s>抽/五星</s></div></div>'
            f'<div class="mst"><div class="k">五星总数</div><div class="v" style="{tier_style}">{five}<s>骑</s></div></div>'
            f'<div class="mst"><div class="k">总抽数</div><div class="v" style="{tier_style}">{draws}</div></div>'
            '</div></div>'
            f'<div class="mine-ft"><span>前 {TOP_N} 名展示于上方榜单</span>'
            f'<span>距前 {TOP_N} 还差 <b>{gap}</b> 名</span></div>'
            '</div>'
        )
    if kind == "unqualified":
        draws_n = int(s.get("draws") or 0)
        target = MIN_DRAWS + 1
        pct = max(0, min(100, int(round(draws_n * 100 / target)))) if target else 0
        remain = max(0, target - draws_n)
        return (
            '<div class="mine mine-soft">'
            '<div class="mine-hd"><div class="mine-kicker">你的排名</div>'
            '<div class="mine-tag">未上榜</div></div>'
            '<div class="mine-body">'
            f'{av}'
            f'<div class="mine-id"><div class="mine-name">{esc(name or "你")}</div>'
            f'<div class="mine-sub">总抽数 {draws_n:,} · 未满 {MIN_DRAWS}</div></div>'
            '<div class="mine-prog">'
            f'<div class="mp-top"><span>入榜进度</span><b>{draws_n:,} / {target:,} 抽</b></div>'
            f'<div class="mp-bar"><i style="width:{pct}%"></i></div>'
            f'<div class="mp-foot">还差 {remain:,} 抽即可上榜（需 &gt;{MIN_DRAWS} 抽）</div>'
            '</div></div></div>'
        )
    if kind == "unbound":
        head, tail, tag, cta = ("未绑定 FGOUID 账号", "先 fgo登录 / fgo导入",
                                "未绑定", "fgo登录 / 导入")
    elif kind == "no_data":
        head, tail, tag, cta = ("暂无抽卡汇总", "先 fgo刷新", "待刷新", "fgo刷新")
    else:
        head, tail, tag, cta = ("未进入本群排行", "在本群发送任意 fgo 指令即可加入排行",
                                "未上榜", "发 fgo 指令")
    return (
        '<div class="mine mine-soft">'
        '<div class="mine-hd"><div class="mine-kicker">你的状态</div>'
        f'<div class="mine-tag">{tag}</div></div>'
        '<div class="mine-body">'
        f'{av}'
        f'<div class="mine-id"><div class="mine-name">{head}</div>'
        f'<div class="mine-sub">{tail}</div></div>'
        f'<div class="mine-cta">{cta}</div>'
        '</div></div>'
    )


def html(data: dict, avail: set[str] | None = None) -> str:
    esc = _html.escape
    avail = avail or set()
    tpl = TEMPLATE.read_text(encoding="utf-8")
    members = int(data.get("members") or 0)
    eligible = int(data.get("eligible") or 0)
    ts = int(data.get("generated_at") or 0) or int(time.time())
    date = time.strftime("%Y-%m-%d", time.localtime(ts))
    rows = list(data.get("rows") or [])
    if rows:
        body = _podium_html(rows[:3], avail)
        rest = rows[3:]
        if rest:
            body += ('<div class="rows-head">'
                     '<div class="rk"></div><div class="avw"></div>'
                     '<div class="who">玩家</div>'
                     '<div class="st rate">出货率</div>'
                     '<div class="st avg">平均</div>'
                     '<div class="st five">五星总数</div>'
                     '<div class="st draws">总抽数</div></div>')
            body += "".join(_row_html(r, avail) for r in rest)
    else:
        body = ('<div class="empty">'
                '<div class="empty-t">本群暂无总抽数达标的玩家</div>'
                f'<div class="empty-s">总抽数超过 {MIN_DRAWS} 的群友会出现在这里</div>'
                '</div>')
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
        "BOARD_TITLE": "本群非酋榜" if mode == "非" else "本群欧皇榜",
        "TOP_N": str(TOP_N),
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
