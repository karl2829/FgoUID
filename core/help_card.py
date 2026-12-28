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
SUB = "FGO 查询插件　·　指令即查　·　模块化速查"
PILL = "运行中"

# 按当前模块划分整理（2026-12-18）：参考「图标 + 功能名 + 小字指令」的清单式帮助。
# 8 个模块区，统一三列；功能名是主标题、指令是次要信息；改模块/指令时同步更新 HELP_TEXT。
SECTION_WIKI = {
    "title": "WIKI 查询", "avatar": "100100",
    "color": "#E3C36B",
    "kind": "grid",
    "cols": 3,
    "items": [
        {"t": "从者 / 礼装 / 御主衣服", "k": "fgo&lt;名称&gt;", "i": "search", "on": True},
        {"t": "从者卡精查", "k": "fgo从者 [职阶] [星级] &lt;名称&gt;", "i": "user-round", "on": True},
        {"t": "礼装 / 御主礼装", "k": "fgo礼装 / fgo御主衣服 &lt;名称&gt;", "i": "shirt", "on": True},
        {"t": "资料细分卡", "k": "fgo从者技能/宝具/追加技能/职阶技能", "i": "file-text", "on": True},
        {"t": "从者立绘", "k": "fgo立绘 &lt;名称/编号&gt;", "i": "image", "on": True},
        {"t": "待强化 / 强化详情", "k": "fgo待强化 / fgo强化 &lt;从者&gt;", "i": "hammer", "on": True},
        {"t": "特性查询", "k": "fgo特性 / fgo从者特性 &lt;特性&gt; [职阶]", "i": "sparkles", "on": True},
        {"t": "特攻查询", "k": "fgo特攻 / fgo从者特攻 &lt;类别&gt; [职阶]", "i": "swords", "on": True},
        {"t": "特攻对象", "k": "fgo从者特攻对象 &lt;从者&gt; [类别]", "i": "target", "on": True},
        {"t": "素材掉落 / 刷本", "k": "fgo素材 &lt;素材名&gt; [常驻/活动/全部]", "i": "map", "on": True},
        {"t": "从者素材需求", "k": "fgo从者素材 &lt;从者&gt; / fgo&lt;从者&gt;素材", "i": "file-text", "on": True},
        {"t": "抽卡期望", "k": "fgo抽卡期望 [四星]", "i": "chart-column", "on": True},
        {"t": "羁绊加成", "k": "fgo羁绊加成 &lt;名称&gt;", "i": "heart-handshake", "on": True},
        {"t": "羁绊户口", "k": "fgo羁绊户口 [职阶/户口数/从者]", "i": "users", "on": True},
        {"t": "别名管理", "k": "fgo别名 &lt;名称&gt;", "i": "tags", "on": True},
    ],
}

SECTION_GACHA = {
    "title": "卡池 / 活动", "avatar": "302000",
    "color": "#7FB8E8",
    "kind": "grid",
    "cols": 3,
    "items": [
        {"t": "官网活动日历", "k": "fgo活动 / fgo日历", "i": "calendar-days", "on": True},
        {"t": "卡池一览", "k": "fgo卡池 [词]", "i": "dices", "on": True},
    ],
}

SECTION_TEAMS = {
    "title": "Chaldea 阵容", "avatar": "202600",
    "color": "#E3C36B",
    "kind": "grid",
    "cols": 3,
    "items": [
        {"t": "共享阵容", "k": "fgo阵容 [活动/关卡] [N]", "i": "users-round", "on": True},
        {"t": "常驻戴冠战", "k": "fgo阵容 狂冠/ex1冠", "i": "crown", "on": True},
        {"t": "关卡配置卡", "k": "fgo阵容配置 / fgo阵容敌方配置", "i": "map", "on": True},
        {"t": "操作流程", "k": "fgo阵容 N操作", "i": "workflow", "on": True},
    ],
}

SECTION_ACCOUNT = {
    "title": "个人数据", "avatar": "402700",
    "color": "#7FB8E8",
    "kind": "grid",
    "cols": 3,
    "items": [
        {"t": "御主档案", "k": "fgo档案 / fgo我的档案", "i": "id-card", "on": True},
        {"t": "周常进度", "k": "fgo周常", "i": "calendar-check", "on": True},
        {"t": "从者图鉴", "k": "fgo我的图鉴 [职阶]", "i": "book-open", "on": True},
        {"t": "我的羁绊", "k": "fgo我的羁绊 [职阶] [全部]", "i": "link", "on": True},
        {"t": "百级从者", "k": "fgo我的从者 / fgo我的百级从者", "i": "star", "on": True},
        {"t": "我的道具", "k": "fgo我的道具", "i": "archive", "on": True},
        {"t": "从者素材规划", "k": "fgo从者素材规划 &lt;从者&gt;", "i": "scroll-text", "on": True},
        {"t": "我的通关", "k": "fgo我的通关 / 我的副本 / 我的free本", "i": "scroll-text", "on": True},
        {"t": "从者硬币", "k": "fgo我的硬币", "i": "coins", "on": True},
    ],
}

SECTION_GACHA_HISTORY = {
    "title": "抽卡记录", "avatar": "504500",
    "color": "#E3C36B",
    "kind": "grid",
    "cols": 3,
    "items": [
        {"t": "最近抽卡记录", "k": "fgo抽卡记录", "i": "scroll-text", "on": True},
        {"t": "抽卡明细", "k": "fgo抽卡明细", "i": "receipt-text", "on": True},
        {"t": "全部抽卡记录", "k": "fgo全部抽卡记录", "i": "archive", "on": True},
        {"t": "抽卡时间轴", "k": "fgo抽卡时间轴", "i": "chart-column", "on": True},
        {"t": "本群抽卡排行", "k": "fgo抽卡排行", "i": "trophy", "on": True},
    ],
}

SECTION_SUMMARY_FUN = {
    "title": "数据汇总 / 趣味", "avatar": "601800",
    "color": "#7FB8E8",
    "kind": "grid",
    "cols": 3,
    "items": [
        {"t": "御主旅程", "k": "fgo旅程记录", "i": "route", "on": True},
        {"t": "年终总结", "k": "fgo年终总结", "i": "party-popper", "on": True},
        {"t": "今日老婆", "k": "fgo今日老婆", "i": "heart", "on": True},
    ],
}

SECTION_LOGIN_IMPORT = {
    "title": "登录 / 导入", "avatar": "702400",
    "color": "#E3C36B",
    "kind": "grid",
    "cols": 3,
    "items": [
        {"t": "抓包导入", "k": "fgo导入 / fgo导入帮助", "i": "file-input", "on": True},
        {"t": "扫码登录", "k": "fgo登录 → fgo确认", "i": "qr-code", "on": True},
        {"t": "增量刷新", "k": "fgo刷新", "i": "refresh-cw", "on": True},
        {"t": "解绑登出", "k": "fgo登出", "i": "log-out", "on": True},
    ],
}

SECTION_SETTINGS_OPS = {
    "title": "设置 / 运维", "avatar": "100200",
    "color": "#7FB8E8",
    "kind": "grid",
    "cols": 3,
    "items": [
        {"t": "偏好设置", "k": "fgo设置", "i": "settings", "on": True},
        {"t": "修改设置", "k": "fgo设置 &lt;项&gt; &lt;值&gt;", "i": "sliders-horizontal", "on": True},
        {"t": "抽卡记录开关", "k": "fgo设置抽卡记录 &lt;开/关&gt;", "i": "toggle-left", "on": True},
        {"t": "素材预热", "k": "fgo下载资源", "i": "download", "on": True},
        {"t": "黑名单管理", "k": "fgo拉黑/fgo解黑/fgo黑名单", "i": "ban", "on": True},
        {"t": "自检诊断", "k": "fgo诊断", "i": "stethoscope", "on": True},
        {"t": "链路 / 公告测试", "k": "fgo测试 / fgo公告测试", "i": "megaphone", "on": True},
    ],
}

FOOTER = {
    "l1": "数据来源　fgo-wiki・Atlas Academy API・Mooncell・Chaldea・游戏登录快照・游戏官网",
    "l2": "版权所有　TYPE-MOON / FGO PROJECT",
    "r1": "DESIGN BY MILA",
    "r2": "DARK-CHALDEA FRAME ／ HELP v1",
}


REGIONS = ("CN", "JP")


def _counts_by_region() -> dict:
    """从者/礼装/活动/卡池 的「国服已实装 / 最新」计数。

    从者已改单行表，用 cn_released 投影；礼装/活动/卡池仍按 region 行，
    统计时按 id 去重（同一礼装可能同时有 CN+JP 两行）。
    """
    out = {r: {"servants": 0, "ce": 0, "events": 0, "gacha": 0} for r in REGIONS}
    queries = {
        ("CN", "servants"): "SELECT COUNT(*) FROM servant_entities WHERE cn_released=1",
        ("JP", "servants"): "SELECT COUNT(*) FROM servant_entities",
        ("CN", "ce"): "SELECT COUNT(*) FROM craft_essences WHERE cn_released=1",
        ("JP", "ce"): "SELECT COUNT(*) FROM craft_essences",
        ("CN", "events"): "SELECT COUNT(*) FROM events WHERE region='CN'",
        ("JP", "events"): "SELECT COUNT(*) FROM events WHERE region='JP'",
        ("CN", "gacha"): "SELECT COUNT(*) FROM gacha WHERE region='CN'",
        ("JP", "gacha"): "SELECT COUNT(*) FROM gacha WHERE region='JP'",
    }
    try:
        con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        try:
            for (r, key), sql in queries.items():
                out[r][key] = con.execute(sql).fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error:
        pass
    return out


def _stats_html(model: dict) -> str:
    """四张数字卡：国服已实装 / 最新 的从者与礼装（按 id 去重）。"""
    cnt = model["region_counts"]
    cards = "".join(
        f'<div class="st"><i>{lb}</i><b>{cnt[reg][key]:,}</b></div>'
        for lb, reg, key in model["stats"])
    return f'<div class="stats">{cards}</div>'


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
        "stats": [("国服已实装 从者", "CN", "servants"), ("最新 从者", "JP", "servants"),
                  ("国服已实装 礼装", "CN", "ce"), ("最新 礼装", "JP", "ce")],
        "region_counts": region_counts,
        "sections": [
            SECTION_WIKI,
            SECTION_GACHA,
            SECTION_TEAMS,
            SECTION_ACCOUNT,
            SECTION_GACHA_HISTORY,
            SECTION_SUMMARY_FUN,
            SECTION_LOGIN_IMPORT,
            SECTION_SETTINGS_OPS,
        ],
        "footer": FOOTER,
    }


# ---------------------------------------------------------------- HTML 投影

_ACCENTS = {
    "#E3C36B": ("rgba(201,162,39,.10)", "rgba(201,162,39,.26)"),
    "#7FB8E8": ("rgba(127,184,232,.10)", "rgba(127,184,232,.25)"),
}


def _accent_style(color: str = "") -> str:
    if not color:
        return ""
    soft, line = _ACCENTS.get(color, _ACCENTS["#E3C36B"])
    return f' style="--ac:{color};--ac-soft:{soft};--ac-line:{line}"'


def _sec_head(title: str, color: str = "", avatar: str = "") -> str:
    style = _accent_style(color)
    av = (f'<div class="avatar"><img src="../assets/help_avatars/{avatar}.png"></div>'
          if avatar else "")
    return (
        f'<div class="sec-h"{style}>{av}<div class="t">{title}</div>'
        f'<div class="hline"></div></div>'
    )


GRID_CONTENT_W = 1080 - 2 * 48          # 卡片内容宽（左右各 48 内边距）
GRID_GAP = 18                           # 三列列距


def _grid_rows(n: int, cols: int) -> list[int]:
    """把 n 项分成尽量均匀的若干行，避免最后一行只剩 1 个孤项（如 4 → 2+2）。"""
    if n <= 0:
        return []
    rows = (n + cols - 1) // cols
    base, rem = divmod(n, rows)
    return [base + (1 if i < rem else 0) for i in range(rows)]


def _grid_html(items: list[dict], cols: int = 3) -> str:
    """网格卡片：可用的不标状态（都已上线），未开放才挂「施工中」。"""
    cell_w = (GRID_CONTENT_W - (cols - 1) * GRID_GAP) // cols
    out = []
    idx = 0
    for sz in _grid_rows(len(items), cols):
        chunk = items[idx:idx + sz]
        idx += sz
        cells = "".join(
            '<div class="gi%s" style="width:%dpx;flex:0 0 %dpx">'
            '<div class="ico"><img src="../assets/help_icons/%s.png"></div><div class="gx">'
            '<div class="gt">%s</div><div class="gk">%s</div></div>%s</div>'
            % (" on" if it.get("on") else "", cell_w, cell_w, it.get("i", ""),
               it.get("t", ""), it["k"],
               ""
               if it.get("on")
               else f'<div class="go">{it.get("badge") or "施 工 中"}</div>')
            for it in chunk
        )
        out.append(f'<div class="grid">{cells}</div>')
    return "".join(out)


def _section_html(sec: dict) -> str:
    kind = sec["kind"]
    head = _sec_head(sec["title"], sec.get("color", ""), sec.get("avatar", ""))
    if kind == "grid":
        style = _accent_style(sec.get("color", "#E3C36B"))
        return (head + f'<div class="mod"{style}>'
                + _grid_html(sec["items"], cols=sec.get("cols", 3)) + '</div>')
    if kind == "rows":
        rows = "".join(
            f'<div class="row"><div class="k">{r["k"]}</div>'
            f'<div class="d">{r["d"]}</div>'
            + (f'<div class="e">例　<b>{r["e"]}</b></div>' if r.get("e") else "")
            + "</div>"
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
        "HERO_TAG": HERO_TAG,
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


# ---------------------------------------------------------------- 顶部插画

HERO_NAME = "help_hero.png"


HERO_W, HERO_H = 1080, 400        # 满宽横幅
HERO_TAG = "gen1"          # 改横幅设计时改这个版本号，渲染缓存会自动失效
HERO_ART_URL = "https://static.atlasacademy.io/JP/CharaGraph/9408990/9408990a.png"   # 礼装「迦勒底之人」
HERO_CACHE = f"help_banner_{HERO_TAG}.png"


def _design_banner() -> bytes:
    """程序化生成横幅：深蓝底 + 金色星轨 + 光晕，无版权素材。

    想换成真人设图时，把图片放到 ``assets/help_banner.png``（1080×400 左右），
    hero_bytes() 会优先用它，不再走这里。
    """
    import io
    import math
    import random

    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

    W, H = HERO_W, HERO_H
    img = Image.new("RGB", (W, H), (10, 16, 28))
    d = ImageDraw.Draw(img, "RGBA")

    # 1) 竖向渐变底
    top, bot = (27, 42, 68), (10, 17, 29)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)],
               fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))

    # 2) 左下金色光晕
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for r, a in ((380, 26), (300, 30), (220, 34), (150, 40)):
        gd.ellipse([140 - r, H - 40 - r, 140 + r, H - 40 + r],
                   fill=(227, 195, 107, a))
    glow = glow.filter(ImageFilter.GaussianBlur(60))
    img = Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")

    # 2b) 右侧迦勒底纹章水印（低透明度，压在魔法阵下面）
    try:
        from PIL import Image as _Im

        emblem_path = PKG / "assets" / "emblem.png"
        if emblem_path.is_file():
            em = _Im.open(emblem_path).convert("RGBA")
            side = int(H * 0.64)
            em = em.resize((side, int(em.height * side / em.width)), _Im.LANCZOS)
            em.putalpha(em.getchannel("A").point(lambda v: int(v * 0.10)))
            img = Image.alpha_composite(img.convert("RGBA"),
                                        Image.new("RGBA", (W, H), (0, 0, 0, 0))).convert("RGBA")
            img.alpha_composite(em, (W - em.width - 54, int((H - em.height) / 2)))
            img = img.convert("RGB")
            d = ImageDraw.Draw(img, "RGBA")
    except Exception:
        pass

    # 3) 右侧魔法阵：同心圆 + 刻度
    cx, cy = W - 54 - int(H * 0.32), int(H * 0.50)
    for rad, a in ((172, 40), (146, 28), (104, 22), (64, 16)):
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad],
                  outline=(201, 162, 39, a), width=2)
    for i in range(24):
        ang = i * math.pi / 12
        r1, r2 = 104, 146
        d.line([(cx + r1 * math.cos(ang), cy + r1 * math.sin(ang)),
                (cx + r2 * math.cos(ang), cy + r2 * math.sin(ang))],
               fill=(201, 162, 39, 26), width=1)

    # 4) 星点 + 四芒星
    rnd = random.Random(20261202)
    for _ in range(110):
        x, y = rnd.randrange(W), rnd.randrange(int(H * 0.92))
        a = rnd.randint(30, 120)
        r = 1 if rnd.random() < 0.8 else 2
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 245, 214, a))
    for _ in range(7):
        x, y = rnd.randrange(40, W - 40), rnd.randrange(20, int(H * 0.7))
        ln = rnd.choice((7, 9, 12))
        d.line([(x - ln, y), (x + ln, y)], fill=(255, 240, 200, 150), width=1)
        d.line([(x, y - ln), (x, y + ln)], fill=(255, 240, 200, 150), width=1)

    # 5) 斜向光带
    beam = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(beam)
    bd.polygon([(W * 0.42, H), (W * 0.62, H), (W * 0.95, 0), (W * 0.78, 0)],
               fill=(227, 195, 107, 16))
    img = Image.alpha_composite(img.convert("RGBA"),
                                beam.filter(ImageFilter.GaussianBlur(26))).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")

    # 6) 左侧压暗，保证标题可读；底部压暗，和卡片主体自然衔接
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sp = shade.load()
    for y in range(H):
        ty = max(0.0, (y - H * 0.55) / (H * 0.45)) if y > H * 0.55 else 0.0
        for x in range(W):
            lx = max(0.0, 1.0 - x / (W * 0.66))
            sp[x, y] = (4, 8, 16, int(190 * lx * lx + 150 * ty))
    out = Image.alpha_composite(img.convert("RGBA"), shade)

    # 7) 顶部圆角
    r = 21
    corner = Image.new("L", (W, H), 255)
    cpx = corner.load()
    for y in range(r):
        for x in range(W):
            dx = r - x if x < r else (x - (W - 1 - r) if x > W - 1 - r else None)
            if dx is None:
                continue
            dy = r - y
            if dx * dx + dy * dy > r * r:
                cpx[x, y] = 0
    out.putalpha(Image.composite(out.getchannel("A"), Image.new("L", (W, H), 0), corner))
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


def hero_bytes() -> bytes | None:
    """横幅：优先用本地 assets/help_banner.png，其次程序化生成，最后才用网络图。"""
    cached = cache_dir() / HERO_CACHE
    if cached.is_file():
        return cached.read_bytes()
    try:
        local = PKG / "assets" / "help_banner.png"
        if local.is_file():
            cached.write_bytes(local.read_bytes())
            return local.read_bytes()
        data = _design_banner()
        cached.write_bytes(data)
        return data
    except Exception:
        return None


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

    hero = hero_bytes()
    extra = None
    if hero:                     # 两种 key 都塞进去，渲染器按哪个匹配都能取到
        extra = {"help_banner.png": hero, "../assets/help_banner.png": hero}
    png = await render.render_png(html, TEMPLATE.parent, quality=quality,
                                  extra_images=extra)
    try:
        path.write_bytes(png)
        for stale in path.parent.glob("help_*.img"):
            if stale.name != path.name:
                stale.unlink(missing_ok=True)
    except Exception:
        pass
    return png
