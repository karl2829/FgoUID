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
SUB = "FGO 查询插件　·　指令即查　·　数据来自 fgo-wiki 离线快照"
PILL = "运行中"

# 四块结构（改命令就改这里，HTML 与将来的 PIL 共用）
SECTION_WIKI = {
    "title": "WIKI 查询",
    "en": "W I K I",
    "color": "#E3C36B",
    "kind": "grid",
    "cols": 2,
    "items": [
        {"k": "fgo&lt;名称&gt;", "d": "从者／礼装／御主衣服／别名，一个入口全查", "on": True},
        {"k": "fgo立绘 &lt;名称/编号&gt;", "d": "从者 4 张原始立绘 2×2 拼图", "on": True},
        {"k": "fgo特性 / fgo从者特性 &lt;特性&gt; [职阶]", "d": "特性索引 / 持有某特性的从者（也可 fgo&lt;特性&gt;特性从者；最多 100 位）", "on": True},
        {"k": "fgo特攻 / fgo从者特攻 &lt;类别&gt; [职阶]", "d": "特攻索引 / 拥有某类特攻的从者（按职阶）", "on": True},
        {"k": "fgo从者特攻对象 &lt;从者&gt; [类别]", "d": "某从者的全部特攻组合对象（万物只文字提示）", "on": True},
        {"k": "fgo别名 &lt;名称&gt;", "d": "反查叫法；加「添加／删除」改自定义别名", "on": True},
        {"k": "fgo羁绊加成 &lt;名称&gt;", "d": "羁绊加成礼装 ↔ 达标从者速查", "on": True},
        {"k": "fgo卡池 ／ fgo活动", "d": "近期卡池一览、活动日历（含日服前瞻）", "on": True},
    ],
}

SECTION_TEAMS = {
    "title": "Chaldea 阵容",
    "en": "C H A L D E A",
    "color": "#7FB8E8",
    "kind": "grid",
    "cols": 2,
    "items": [
        {"k": "fgo阵容", "d": "当前活动最高难度周回阵容推荐", "on": True},
        {"k": "fgo阵容 &lt;活动／关卡&gt;", "d": "指定活动名或关卡名", "on": True},
        {"k": "fgo阵容 4", "d": "一次显示几队（3~5，默认 3）", "on": True},
        {"k": "fgo阵容 ex1冠 / ex2冠", "d": "额外职阶Ⅰ/Ⅱ 戴冠战", "on": True},
        {"k": "fgo阵容配置 / 敌方配置", "d": "独立关卡配置卡：编队限制 / 敌方 / 掉落（日服 Atlas 数据）", "on": True},
    ],
}

SECTION_ACCOUNT = {
    "title": "个人数据",
    "en": "A C C O U N T",
    "color": "#E3C36B",
    "kind": "grid",
    "cols": 3,
    "items": [
        {"k": "fgo导入", "d": "上传抓包建档，不扫码", "on": True},
        {"k": "fgo抽卡记录", "d": "核实周期汇总 / 最近明细", "on": True},
        {"k": "fgo抽卡明细", "d": "逐池抽数 / 是否计入统计", "on": True},
        {"k": "fgo年抽卡记录", "d": "当年五星 / 卡池 / 出货率", "on": True},
        {"k": "fgo全部抽卡记录", "d": "全部五星时间线 / 卡池 TOP10", "on": True},
        {"k": "fgo抽卡时间轴", "d": "近 12 月五星与抽数", "on": True},
        {"k": "fgo抽卡排行", "d": "本群出率排行（欧/非）", "on": True},
        {"k": "fgo档案", "d": "资源 / 图鉴 / 助战 / 通关", "on": True},
        {"k": "fgo旅程记录", "d": "起点 / 从者 / 主线 / 冠位", "on": True},
        {"k": "fgo我的图鉴", "d": "按实装倒序，可筛职阶", "on": True},
        {"k": "fgo我的羁绊 [职阶] [全部]", "d": "羁绊 10 及以上，按等级分行", "on": True},
        {"k": "fgo我的从者", "d": "百级及以上，120 / 101–119 / 100 分节", "on": True},
        {"k": "fgo我的百级从者", "d": "同 fgo我的从者", "on": True},
        {"k": "fgo羁绊户口 [职阶/户口数]", "d": "尺/EX1/EX2 等特殊筛选；数字筛户口，默认 15 组", "on": True},
        {"k": "fgo我的硬币", "d": "从者币排行与单查", "on": True},
        {"k": "fgo登录", "d": "扫码绑定", "on": True},
        {"k": "fgo刷新", "d": "免扫码增量更新", "on": True},
        {"k": "fgo登出", "d": "解绑并删除数据", "on": True},
        {"k": "fgo周常", "d": "御主任务 / 圣晶片", "on": True},
    ],
}

SECTION_FUN = {
    "title": "趣味",
    "en": "F U N",
    "color": "#7FB8E8",
    "kind": "grid",
    "cols": 2,
    "items": [
        {"k": "fgo今日老婆", "d": "每天一位，最近 3 天不重复", "on": True},
        {"k": "fgo年终总结", "d": "年度抽卡回顾（12 月 27 日 ~ 次年 1 月 15 日，受终章进度影响）", "on": True},
    ],
}

SECTION_SETTINGS = {
    "title": "设置",
    "en": "S E T T I N G S",
    "color": "#E3C36B",
    "kind": "grid",
    "cols": 2,
    "items": [
        {"k": "fgo设置", "d": "出图／语言／画质／技能／数据进度／限频／公告／抽卡记录", "on": True},
        {"k": "fgo设置 &lt;项&gt; &lt;值&gt;", "d": "例：fgo设置 画质 高清 ／ fgo设置 出图 关", "on": True},
        {"k": "fgo下载资源", "d": "后台预热立绘／图标", "on": True},
        {"k": "fgo问题 &lt;描述&gt;", "d": "反馈问题；管理员加「列表」看全部", "on": True},
        {"k": "fgo拉黑 &lt;QQ&gt;", "d": "管理员：拉黑／解除／列表", "on": True},
        {"k": "fgo诊断", "d": "数据／素材／渲染／账号状态自检", "on": True},
    ],
}

FOOTER = {
    "l1": "数据来源　fgo-wiki · Atlas Academy API · Mooncell · Chaldea · 游戏登录快照 · 游戏官网",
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
            SECTION_TEAMS,
            SECTION_ACCOUNT,
            SECTION_FUN,
            SECTION_SETTINGS,
        ],
        "footer": FOOTER,
    }


# ---------------------------------------------------------------- HTML 投影

def _sec_head(title: str, en: str, status: str = "", color: str = "") -> str:
    tag = f'<span class="wip">{status}</span>' if status else ""
    style = f' style="--ac:{color}"' if color else ""
    return (
        f'<div class="sec-h"{style}><div class="bar"></div>'
        f'<div class="t">{title}</div>{tag}<div class="line"></div><div class="n">{en}</div></div>'
    )


GRID_CONTENT_W = 1080 - 2 * 48          # 卡片内容宽（左右各 48 内边距）
GRID_GAP = 12


def _grid_html(items: list[dict], cols: int = 3) -> str:
    """网格卡片：可用的不标状态（都已上线），未开放才挂「施工中」。"""
    cell_w = (GRID_CONTENT_W - (cols - 1) * GRID_GAP) // cols
    out = []
    for i in range(0, len(items), cols):
        cells = "".join(
            '<div class="gi%s" style="width:%dpx;flex:0 0 %dpx">'
            '<div class="gk">%s</div><div class="gd">%s</div>%s</div>'
            % (" on" if it.get("on") else "", cell_w, cell_w, it["k"], it["d"],
               ""
               if it.get("on")
               else f'<div class="go">{it.get("badge") or "施 工 中"}</div>')
            for it in items[i:i + cols]
        )
        out.append(f'<div class="grid">{cells}</div>')
    return "".join(out)


def _section_html(sec: dict) -> str:
    kind = sec["kind"]
    head = _sec_head(sec["title"], sec["en"], sec.get("status", ""), sec.get("color", ""))
    if kind == "grid":
        return head + _grid_html(sec["items"], cols=sec.get("cols", 3))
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
