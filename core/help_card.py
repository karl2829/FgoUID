# -*- coding: utf-8 -*-
"""帮助卡：数据模型 → HTML 投影 →（将来可换）PIL 投影。

分三层，故意拆开：
  1. ``help_model()``  —— 纯数据（文案、数字、区块结构），不含任何渲染细节
  2. ``help_html(model)`` —— 把模型投影成 HTML 片段（当前后端：pytakumi/Skia）
  3. ``get_help_png()`` —— 渲染 + 磁盘缓存 + 降级

将来若要把渲染换成 PIL，只需要照着 ``help_model()`` 再写一个 ``help_pil(model)``，
模型层不用动——这也是当初把模板拆成「外框 + 区块占位符」的原因。
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import sqlite3
import tempfile
from pathlib import Path

from . import render
from .db import DB_PATH

PKG = Path(__file__).resolve().parent.parent
TEMPLATE = PKG / "templates" / "help_card.html"
META = PKG / "data" / "meta.json"

EYEBROW_LEFT = "F G O U I D"
EYEBROW_RIGHT = "G S - C O R E&nbsp;&nbsp;·&nbsp;&nbsp;P L U G I N"
TITLE = "指令帮助"
SUB = "FGO 查询插件　·　指令即查　·　数据来自 fgo-wiki 离线快照"
PILL = "运行中"

# 四块结构（改命令就改这里，HTML 与将来的 PIL 共用）
SECTION_WIKI = {
    "title": "WIKI 查询",
    "en": "W I K I",
    "kind": "rows",
    "rows": [
        {"k": "fgo&lt;名称&gt;", "d": "从者 ／ 礼装 ／ 御主衣服，别名也能直接打",
         "e": "fgo宝石翁"},
        {"k": "fgo&lt;名称&gt;别名", "d": "反查这个条目有哪些叫法（内置＋大家加的）",
         "e": "fgoC呆别名"},
    ],
}

SECTION_TEAMS = {
    "title": "Chaldea 阵容",
    "en": "C H A L D E A",
    "kind": "rows",
    "rows": [
        {"k": "fgo阵容", "d": "当前活动最高难度的前 3 队；回 1-3 看该队 3T 操作",
         "e": "fgo阵容"},
        {"k": "fgo阵容 &lt;活动名称&gt;", "d": "指定活动／关卡，也能只筛某个从者；`下一页` 翻页",
         "e": "fgo阵容 弓冠"},
        {"k": "fgo阵容 下个活动", "d": "日服进度前瞻：国服还没开的活动最快本",
         "e": "fgo阵容 术冠 陈宫"},
    ],
}

SECTION_ACCOUNT = {
    "title": "个人数据",
    "en": "A C C O U N T",
    "kind": "grid",
    "cols": 2,
    "items": [
        {"k": "fgo导入", "d": "上传抓包数据建档　<b>推荐</b>，不扫码、不掉线", "on": True},
        {"k": "fgo登录", "d": "扫码绑定　<b>不建议</b>：可能顶号／掉线", "on": True},
        {"k": "fgo刷新", "d": "免扫码增量更新（55 分钟内）", "on": True},
        {"k": "fgo档案", "d": "资源／图鉴／冠位助战／通关 TOP5", "on": True},
        {"k": "fgo抽卡记录", "d": "五星、出货率、卡池；`全部`前缀看总账", "on": True},
        {"k": "fgo周常", "d": "御主任务／圣晶片／每月兑换", "on": True},
        {"k": "fgo硬币", "d": "五星榜、四星榜，或查单个从者", "on": True},
        {"k": "fgo登出", "d": "解绑并删除本地数据", "on": True},
    ],
}

SECTION_FUN = {
    "title": "趣味",
    "en": "F U N",
    "kind": "grid",
    "cols": 3,
    "items": [
        {"k": "fgo今日老婆", "d": "每天一位，按 ID+日期定种子", "on": True},
        {"k": "fgo每日一抽", "d": "一天一抽，出货记进图鉴", "on": True},
        {"k": "fgo图鉴", "d": "收集进度与最近几抽", "on": True},
    ],
}

FOOTER = {
    "l1": "数据来源　fgo-wiki 快照　·　Mooncell / Atlas Academy API",
    "l2": "版权所有　TYPE-MOON / FGO PROJECT",
    "r1": "DESIGN BY MILA",
    "r2": "DARK-CHALDEA FRAME ／ HELP v1",
}


REGIONS = ("CN", "JP")


def _counts_by_region() -> dict:
    """从者/礼装/活动/卡池 分国服、日服计数（两个服有重复 id，不能直接加总展示）。"""
    out = {r: {"servants": 0, "ce": 0, "events": 0, "gacha": 0} for r in REGIONS}
    try:
        con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        try:
            for r in REGIONS:
                for key, table in (("servants", "servants"), ("ce", "craft_essences"),
                                   ("events", "events"), ("gacha", "gacha")):
                    out[r][key] = con.execute(
                        f"SELECT COUNT(*) FROM {table} WHERE region=?", (r,)).fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error:
        pass
    return out


def _stats_html(model: dict) -> str:
    """国服/日服两行的计数表（用 flex 排，pytakumi 对 grid 支持不全）。"""
    cnt = model["region_counts"]
    head = '<div class="r hd"><span class="rg"></span>' + "".join(
        f'<span>{lb}</span>' for lb, _ in model["stats"]) + "</div>"
    rows = []
    for r, name in (("CN", "国服"), ("JP", "日服")):
        cells = "".join(f'<b>{cnt[r][k]:,}</b>' for _, k in model["stats"])
        rows.append(f'<div class="r"><span class="rg">{name}</span>{cells}</div>')
    return '<div class="st2">' + head + "".join(rows) + "</div>"


def _alias_count() -> int:
    try:
        with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as con:
            return con.execute("select count(*) from aliases").fetchone()[0]
    except Exception:
        return 0


def help_model() -> dict:
    """卡片内容模型（唯一数据源，渲染后端无关）。"""
    aliases = _alias_count()
    region_counts = _counts_by_region()
    return {
        "header": {"eyebrow_left": EYEBROW_LEFT, "eyebrow_right": EYEBROW_RIGHT,
                   "title": TITLE, "sub": SUB, "pill": PILL},
        "stats": [("从　者", "servants"), ("礼　装", "ce"),
                  ("活　动", "events"), ("卡　池", "gacha")],
        "region_counts": region_counts,
        "sections": [
            SECTION_WIKI,
            SECTION_TEAMS,
            SECTION_ACCOUNT,
            SECTION_FUN,
            {
                "title": "使用提醒",
                "en": "N O T E S",
                "kind": "notes",
                "notes": [
                    {"mark": "◆", "hl": True,
                     "html": f"内置 <b>{aliases:,}</b> 条叫法可直接打（C呆、宝石翁、黑杯…），"
                             "<b>fgo别名</b> 看全部；新人从 <b>fgo帮助</b> 开始"},
                    {"mark": "◇", "hl": False,
                     "html": "直接发指令即可，不用 @；数据是离线快照，查询不联网"},
                ],
            },
        ],
        "footer": FOOTER,
    }


# ---------------------------------------------------------------- HTML 投影

def _sec_head(title: str, en: str, status: str = "") -> str:
    tag = f'<span class="wip">{status}</span>' if status else ""
    return (
        '<div class="sec-h"><div class="bar"></div>'
        f'<div class="t">{title}</div>{tag}<div class="line"></div><div class="n">{en}</div></div>'
    )


def _grid_html(items: list[dict], cols: int = 3) -> str:
    """网格卡片：可用的不标状态（都已上线），未开放才挂「施工中」。"""
    out = []
    for i in range(0, len(items), cols):
        cells = "".join(
            '<div class="gi%s"><div class="gk">%s</div><div class="gd">%s</div>%s</div>'
            % (" on" if it.get("on") else "", it["k"], it["d"],
               "" if it.get("on") else '<div class="go">施 工 中</div>')
            for it in items[i:i + cols]
        )
        out.append(f'<div class="grid">{cells}</div>')
    return "".join(out)


def _section_html(sec: dict) -> str:
    kind = sec["kind"]
    head = _sec_head(sec["title"], sec["en"], sec.get("status", ""))
    if kind == "grid":
        return head + _grid_html(sec["items"], cols=sec.get("cols", 3))
    if kind == "rows":
        rows = "".join(
            f'<div class="row"><div class="k">{r["k"]}</div>'
            f'<div class="d">{r["d"]}</div>'
            f'<div class="e">例　<b>{r["e"]}</b></div></div>'
            for r in sec["rows"]
        )
        return head + f'<div class="cmds">{rows}</div>'
    if kind == "duo":
        rows = "".join(
            f'<div class="row"><div class="k">{r["k"]}</div><div class="d">{r["d"]}</div></div>'
            for r in sec["rows"]
        )
        return head + f'<div class="duo">{rows}</div>'
    if kind == "notes":
        items = "".join(
            f'<div class="nt{" hl" if n.get("hl") else ""}"><i>{n["mark"]}</i><div>{n["html"]}</div></div>'
            for n in sec["notes"]
        )
        return head + f'<div class="notes">{items}</div>'
    raise ValueError(f"未知区块类型：{kind}")


def help_html(model: dict) -> str:
    stats = _stats_html(model)
    body = "\n".join(_section_html(sec) for sec in model["sections"])
    hd, ft = model["header"], model["footer"]
    out = TEMPLATE.read_text(encoding="utf-8")
    for key, val in {
        "EYEBROW_LEFT": hd["eyebrow_left"],
        "EYEBROW_RIGHT": hd["eyebrow_right"],
        "TITLE": hd["title"],

        "PILL": hd["pill"],
        "STATS": stats,
        "BODY": body,
        "FOOT_L1": ft["l1"],
        "FOOT_L2": ft["l2"],
        "FOOT_R1": ft["r1"],
        "FOOT_R2": ft["r2"],
    }.items():
        out = out.replace("{{%s}}" % key, val)
    left = [m for m in out.split("{{") if "}}" in m and m.split("}}")[0].isupper()]
    if left:
        raise ValueError(f"模板还有未填充占位符：{left[:3]}")
    return out


# ---------------------------------------------------------------- 缓存 + 渲染

def cache_dir() -> Path:
    try:
        from gsuid_core.data_store import get_res_path

        return get_res_path("FGOUID")
    except Exception:
        p = Path(tempfile.gettempdir()) / "FGOUID"
        p.mkdir(parents=True, exist_ok=True)
        return p


async def get_help_png(quality: str = "hd") -> bytes | None:
    """返回帮助图 bytes；pytakumi 不可用或渲染失败时返回 None（调用方降级）。

    缓存 key 用**最终 HTML**，这样改版式（哪怕只是投影代码）也会自动失效。
    """
    model = help_model()
    html = help_html(model)
    key = hashlib.sha1((html + quality).encode("utf-8")).hexdigest()[:12]
    path = cache_dir() / f"help_{key}.img"
    if path.is_file():
        return path.read_bytes()
    if not render.available():
        return None

    png = await render.render_png(html, TEMPLATE.parent, quality=quality)
    try:
        path.write_bytes(png)
        for stale in path.parent.glob("help_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
