"""FGOUID — FGO 查询插件（GsCore 指令版）"""

import asyncio
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.segment import MessageSegment
from gsuid_core.sv import SV, Plugins

from .core import aliases as alias_store
from .core import import_meta, import_stage
from .core import news as news_mod
from .core import search as searcher
from .core.card import render_cards
from .core.ce_card import get_ce_png, load_details_for
from .core import chaldea
from .core.gacha_card import prewarm_banners
from .core.fun import format_waifu, today_waifu
from .core.help_card import get_help_png
from .core.mystic_card import get_mystic_png
from .core.settings import (
    all_of,
    format_settings,
    hist_on,
    set_hist,
    image_on,
    parse_bool,
    parse_quality,
    parse_region,
    parse_skill,
    put,
    region_of,
    quality_of,
    scope_of,
    skill_of,
)


def candidate_text(rows, name: str, limit: int = 8) -> str:
    """重名从者：列候选 + 教用户怎么用职阶/星级精确查。"""
    lines = [f"「{name}」有 {len(rows)} 位，用「职阶 + 名称」区分："]
    for r in rows[:limit]:
        klass = (r["servant_class"] or "").lower()
        cn = CLASS_CN.get(klass, klass)
        stars = "★" * int(r["rarity"] or 0)
        star_n = int(r["rarity"] or 0)
        lines.append(f"· {klass.capitalize()}（{cn}）{stars} → fgo从者 {cn} {star_n}星 {r['name']}")
    if len(rows) > limit:
        lines.append(f"……还有 {len(rows) - limit} 位，加关键词再查")
    lines.append("提示：职阶后面也能加星级，例如 fgo从者 剑 5星 阿尔托莉雅·潘德拉贡")
    return "\n".join(lines)


def lang_of(ev: Event) -> str:
    """当前会话的显示语言（zh / jp）。"""
    return str(all_of(scope_of(ev)).get("lang") or "zh")
from .core.admin import admin_only, is_admin
from .core.prewarm import (
    cached_mb as prewarm_cached_mb,
    estimate_minutes as prewarm_estimate,
    is_done as prewarm_done,
    missing as prewarm_missing,
    run_all as prewarm_run_all,
    status as prewarm_status,
)

from .core.db import (
    CLASS_CN,
    find_ces,
    find_mystic_codes,
    find_servants,
    format_mystic,
    parse_servant_query,
    format_ce,
    format_gacha,
    format_servant,
    official_calendar,
    search_official_events,
    search_official_gacha,
)

Plugins(name="FGOUID", force_prefix=["fgo"], allow_empty_prefix=False)

sv = SV("FGO查询")

from .core import blacklist as blacklist_mod  # noqa: E402
from .core import servant_detail  # noqa: E402

blacklist_mod.bind(sv)   # 黑名单直接写进 GsCore 的 SV 配置

# 预渲染兜底图：pytakumi 不可用 / 渲染失败时发这个（构建期生成，随仓库分发）
HELP_IMG = Path(__file__).resolve().parent / "assets" / "help.png"

IMPORT_HELP_TEXT = (
    "【fgo导入 抓包导入步骤】\n"
    "前提：私聊机器人操作；群聊不支持文件；抓包文件含账号数据，不要发群里或公共网盘。\n"
    "1. 抓包：用 Reqable / Charles 抓取游戏请求（HTTPS）。\n"
    "2. 找请求：找 ac.php 里带 _key=toplogin 的 POST 请求。\n"
    "   不要选 /message 接口，也不要复制请求 URL 或 curl 命令。\n"
    "3. 存响应：复制/导出这条请求的 Response 响应正文，保存为 .txt / .json / .php。\n"
    "   带不带 HTTP 响应头都行；国服 URL 编码 + base64 机器人会自动解码。\n"
    "4. 先私聊发文件：把文件私聊发给机器人，等待回复「已收到文件」。\n"
    "5. 再发导入指令：收到提示后发送 fgo导入。\n"
    "   苹果服发 fgo导入 苹果；渠道服发 fgo导入 渠道；安卓服可不写区服。\n"
    "   文件 5 分钟内有效，只使用你最后发送的一份；成功会发送「全部抽卡记录」卡片。\n"
    "其他方式：fgo导入 <响应直链> 或少量时直接贴 JSON。\n"
    "失败不覆盖已有档案；更省事可用 fgo登录 → 扫码 → fgo确认。\n"
    "常见失败：抓了 /message 接口、发了请求 URL/curl，或发了 gacha_draw_history 等非 topLogin 响应。"
)

HELP_TEXT = (
    "【FGOUID 指令】\n"
    "— WIKI 查询 —\n"
    "fgo<名称> / fgo从者 / fgo礼装 / fgo御主衣服\n"
    "fgo特性 / fgo特攻 / fgo立绘 / fgo素材 [常驻/活动/全部] / fgo待强化 / fgo强化\n"
    "fgo羁绊加成 / fgo羁绊户口 / fgo别名\n"
    "— 阵容 / 个人 / 抽卡 —\n"
    "fgo阵容 [活动/关卡] [N] / fgo阵容配置 / fgo阵容 N操作\n"
    "fgo档案 / fgo周常 / fgo我的图鉴 / fgo我的羁绊 / fgo我的从者 / fgo我的百级从者 / fgo我的硬币\n"
    "fgo抽卡记录 / fgo抽卡明细 / fgo全部抽卡记录 / fgo抽卡时间轴 / fgo抽卡排行\n"
    "fgo旅程记录 / fgo年终总结 / fgo今日老婆\n"
    "— 登录 / 设置 —\n"
    "fgo导入 / fgo导入帮助 / fgo登录 → fgo确认 / fgo刷新 / fgo登出\n"
    "fgo活动 / fgo日历 / fgo卡池 / fgo设置 / fgo下载资源 / fgo诊断 / fgo测试"
)


@sv.on_fullmatch("测试", block=True)
async def fgo_ping(bot: Bot, ev: Event):
    await bot.send("FGOUID 插件链路正常 ✅")


@sv.on_fullmatch("", block=True)
async def fgo_bare(bot: Bot, ev: Event):
    return await fgo_help(bot, ev)


@sv.on_fullmatch("帮助", block=True)
async def fgo_help(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    if not image_on(ev):
        return await bot.send(HELP_TEXT)
    # 三级降级：服务器端渲染 → 仓库内预渲染图 → 纯文字
    try:
        png = await get_help_png(quality_of(ev))
    except Exception as e:
        logger.warning(f"[FGOUID] 帮助图渲染失败，降级：{e}")
        png = None
    if png:
        return await bot.send(MessageSegment.image(png))
    if HELP_IMG.is_file():
        return await bot.send(MessageSegment.image(HELP_IMG))
    await bot.send(HELP_TEXT)


# 让 FGOUID 出现在 core帮助 的「插件帮助一览」里
try:
    from PIL import Image

    from gsuid_core.help.utils import register_help

    _emblem = Path(__file__).resolve().parent / "assets" / "emblem.png"
    register_help(
        "FGOUID",
        "fgo帮助",
        Image.open(_emblem) if _emblem.is_file() else None,
    )
except Exception as e:  # 老版本 core 没有 register_help 时静默跳过
    logger.debug(f"[FGOUID] register_help 跳过：{e}")


_REGION_SUFFIX = re.compile(r"\s+(日服|国服|最新|日|国)$")


def _split_region(text: str) -> tuple[str, str | None]:
    """拆出末尾的「日 / 国」区服后缀：fgo摩根 日 → (摩根, JP)。"""
    t = (text or "").strip()
    m = _REGION_SUFFIX.search(t)
    if not m:
        return t, None
    return t[:m.start()].strip(), ("JP" if ("日" in m.group(1) or "最新" in m.group(1)) else "CN")


async def send_servant_card(bot: Bot, ev: Event, row, set_no: int = 1,
                            region: str | None = None) -> None:
    """发从者卡；多套技能/宝具时只出指定套，出图关闭或失败回落文字。"""
    if not image_on(ev):
        return await bot.send(format_servant(row))
    try:
        pngs = await render_cards(row["id"], lang=lang_of(ev), quality=quality_of(ev),
                                  skill=skill_of(ev), set_no=set_no,
                                  region=region or region_of(ev))
    except Exception as e:
        logger.warning(f"[FGOUID] 从者卡渲染失败，降级文字：{e}")
        pngs = []
    if pngs:
        await bot.send([MessageSegment.image(p) for p in pngs])
        _maybe_tip_prewarm(bot, row["id"])
        return
    await bot.send(format_servant(row))


async def _send_servant_detail(bot: Bot, ev: Event, row, mode: str,
                               set_no: int = 1, region: str | None = None) -> None:
    """发一张资料细分卡；出图关闭/失败回落文字。"""
    from .core import servant_detail, servant_detail_card

    built = servant_detail.build(str(row["id"]), mode, set_no, region)
    if built.get("missing"):
        return await bot.send(f"没有找到「{row['name']}」的{servant_detail.MODES.get(mode, '资料')}。")
    if image_on(ev):
        try:
            png = await servant_detail_card.get_png(built, quality_of(ev))
        except Exception as e:
            logger.warning(f"[FGOUID] 从者资料卡渲染失败，降级文字：{e}")
            png = None
        if png:
            return await bot.send(MessageSegment.image(png))
    await bot.send(servant_detail.format_text(built))


async def _send_servant_art(bot: Bot, ev: Event, row, region: str | None = None) -> None:
    """发从者立绘 2×2 卡；出图失败/关闭时降级为 4 个立绘链接。"""
    from .core import servant_art, servant_art_card

    built = servant_art.build(str(row["id"]), region)
    if built.get("missing"):
        return await bot.send(f"没有找到「{row['name']}」的立绘数据。")
    if image_on(ev):
        try:
            png = await asyncio.wait_for(servant_art_card.get_png(built, quality_of(ev)), timeout=60)
        except Exception as e:
            logger.warning(f"[FGOUID] 立绘卡渲染失败，降级文字：{e}")
            png = None
        if png:
            return await bot.send(MessageSegment.image(png))
    await bot.send(servant_art.format_text(built))


async def _send_art_arg(bot: Bot, ev: Event, arg: str,
                        region: str | None = None) -> None:
    if not arg:
        return await bot.send("用法：fgo立绘 <从者名/别名/编号>　例如 fgo立绘 摩根")
    rows = find_servants(arg)
    if not rows:
        return await bot.send(f"未找到从者：{arg}")
    if len(rows) > 1:
        shown = parse_servant_query(arg)[0] or arg
        return await bot.send(candidate_text(rows, shown))
    await _send_servant_art(bot, ev, rows[0], region)


async def _send_trait_index_card(bot: Bot, ev: Event) -> None:
    from .core import trait, trait_card

    items = trait.index()
    if not items:
        return await bot.send("尚未同步特性数据。")
    hidden = trait.hidden_count()
    total_servants = trait.total_servants()
    if image_on(ev):
        try:
            png = await trait_card.get_index_png(
                items, total_servants, hidden, quality_of(ev))
        except Exception as e:
            logger.warning(f"[FGOUID] 特性索引卡渲染失败，降级文字：{e}")
            png = None
        if png:
            return await bot.send(MessageSegment.image(png))
    await bot.send(trait.format_index(items, hidden, total_servants))


async def _send_trait_members_card(bot: Bot, ev: Event, item: dict,
                                   cls_key: str | None = None,
                                   cls_label: str | None = None) -> None:
    from .core import trait, trait_card

    if not item:
        return await bot.send("未找到特性。")
    if image_on(ev):
        try:
            png = await trait_card.get_members_png(
                item, quality_of(ev), cls_key, cls_label)
        except Exception as e:
            logger.warning(f"[FGOUID] 从者特性卡渲染失败，降级文字：{e}")
            png = None
        if png:
            return await bot.send(MessageSegment.image(png))
    await bot.send(trait.format_members(item, cls_key, cls_label))


async def _send_trait_members_arg(bot: Bot, ev: Event, arg: str,
                                  cls_key: str | None = None,
                                  cls_label: str | None = None) -> None:
    from .core import trait

    arg = (arg or "").strip()
    if not arg:
        return await bot.send(
            "用法：fgo从者特性 <特性名> [职阶/分组]　"
            "例如 fgo从者特性 兽科 常规七骑")
    item = trait.find(arg)
    if not item:
        return await bot.send(
            f"未收录特性「{arg}」。\n"
            "查特性：fgo特性\n"
            "查持有写法：fgo从者特性 <特性> [职阶] / fgo<特性>特性从者 [职阶]")
    await _send_trait_members_card(bot, ev, item, cls_key, cls_label)


async def _send_trait_arg(bot: Bot, ev: Event, arg: str) -> None:
    from .core.parsing import parse_class_filter, split_class_filter

    rest, cls_key, cls_label = split_class_filter(arg)
    if not rest or (not cls_key and parse_class_filter(arg)):
        return await bot.send(
            "用法：fgo从者特性 <特性名> [职阶/分组]　"
            "例如 fgo从者特性 兽科 常规七骑")
    await _send_trait_members_arg(bot, ev, rest, cls_key, cls_label)


async def _send_tokou_index_card(bot: Bot, ev: Event) -> None:
    from .core import tokou, tokou_card

    entries = tokou.categories()
    if not entries:
        return await bot.send("尚未同步特攻数据。")
    if image_on(ev):
        try:
            png = await tokou_card.get_index_png(entries, quality_of(ev))
        except Exception as e:
            logger.warning(f"[FGOUID] 特攻索引卡渲染失败，降级文字：{e}")
            png = None
        if png:
            return await bot.send(MessageSegment.image(png))
    await bot.send(tokou.format_index(entries))


async def _send_tokou_category_card(bot: Bot, ev: Event, category: dict,
                                    cls_key: str | None = None,
                                    cls_label: str | None = None) -> None:
    from .core import tokou, tokou_card

    items = category.get("servants") or []
    if image_on(ev):
        try:
            png = await tokou_card.get_list_png(
                items, quality_of(ev), cls_key, cls_label,
                category_name=category.get("name"))
        except Exception as e:
            logger.warning(f"[FGOUID] 特攻类别卡渲染失败，降级文字：{e}")
            png = None
        if png:
            return await bot.send(MessageSegment.image(png))
    await bot.send(tokou.format_category_list(category, cls_key, cls_label))


async def _send_tokou_category_arg(bot: Bot, ev: Event, arg: str) -> None:
    from .core import tokou
    from .core.parsing import split_class_filter

    rest, cls_key, cls_label = split_class_filter((arg or "").strip())
    if not rest:
        return await bot.send(
            "用法：fgo从者特攻 <特攻类别> [职阶]　"
            "例如 fgo从者特攻 魔性 / fgo从者特攻 万物 狂")
    cat = tokou.find_category(rest)
    if not cat:
        return await bot.send(
            f"未找到特攻类别「{rest}」。\n"
            "查特攻索引：fgo特攻\n"
            "查某从者特攻对象：fgo从者特攻对象 <从者> [类别]")
    await _send_tokou_category_card(bot, ev, cat, cls_key, cls_label)


async def _send_tokou_object_card(bot: Bot, ev: Event, row,
                                  category: dict | None = None) -> None:
    from .core import tokou, tokou_card

    model = tokou.for_servant(str(row["id"]))
    if not model:
        return await bot.send(f"「{row['name']}」没有技能/宝具特攻。")
    item = model.get("item") or {}
    sv = model.get("servant") or {}
    name = item.get("name") or sv.get("name") or row.get("name") or ""
    if item.get("universal"):
        return await bot.send(f"{name}是万物特攻从者")
    combos = tokou.combo_groups(model, category=category)
    if combos.get("error") == "not_for_servant":
        return await bot.send(
            f"{name}没有「{(category or {}).get('name', '')}」特攻。")
    if image_on(ev) and (combos.get("groups") or combos.get("notes")):
        try:
            png = await tokou_card.get_target_png(
                model, quality_of(ev), category=category)
        except Exception as e:
            logger.warning(f"[FGOUID] 从者特攻对象卡渲染失败，降级文字：{e}")
            png = None
        if png:
            return await bot.send(MessageSegment.image(png))
    await bot.send(tokou.format_targets(model, category=category))


async def _send_tokou_object_arg(bot: Bot, ev: Event, arg: str) -> None:
    from .core import tokou

    raw = (arg or "").strip()
    if not raw:
        return await bot.send(
            "用法：fgo从者特攻对象 <从者> [特攻类别]　"
            "例如 fgo从者特攻对象 迦摩 / fgo从者特攻对象 阿尔托莉雅·卡斯特 混沌")
    rows = []
    category = None
    name_query = raw
    tokens = raw.split()
    if len(tokens) >= 2:
        cat = tokou.find_category(tokens[-1])
        if cat:
            rest = " ".join(tokens[:-1])
            rows = find_servants(rest)
            if rows:
                category = cat
                name_query = rest
    if not rows:
        rows = find_servants(raw)
    if not rows:
        return await bot.send(f"未找到从者：{raw}（可用「职阶 + 名称」区分重名）")
    if len(rows) > 1:
        # 同名候选全是万物特攻（如迦摩 Avenger/Assassin）时直接文字提示；
        # 否则仍列候选让用户用职阶/编号区分。
        models = [tokou.for_servant(str(r["id"])) or {} for r in rows]
        if models and all((m.get("item") or {}).get("universal") for m in models):
            return await bot.send(f"{name_query}是万物特攻从者")
        shown = parse_servant_query(raw)[0] or raw
        return await bot.send(candidate_text(rows, shown))
    await _send_tokou_object_card(bot, ev, rows[0], category)


async def _send_detail_arg(bot: Bot, ev: Event, arg: str, mode: str,
                           set_no: int = 1, region: str | None = None,
                           silent: bool = False) -> None:
    if not arg:
        cmd = {"skills": "fgo从者技能", "np": "fgo从者宝具",
               "append": "fgo从者追加技能", "class": "fgo从者职阶技能"}[mode]
        return await bot.send(f"用法：{cmd} <从者名/编号>　例如 {cmd} 摩根")
    rows = find_servants(arg)
    if not rows:
        if silent:
            return
        return await bot.send(f"未找到从者：{arg}（可用「职阶 + 名称」区分重名）")
    if len(rows) > 1:
        return await bot.send(candidate_text(rows, parse_servant_query(arg)[0] or arg))
    if mode == "class" and int(set_no or 1) != 1:
        return await bot.send("职阶技能没有套号。\n用法：fgo从者职阶技能 <从者名/编号>")
    await _send_servant_detail(bot, ev, rows[0], mode, set_no, region)


async def send_mystic_card(bot: Bot, ev: Event, row) -> None:
    """御主衣服卡；出图关闭 / 渲染失败时回落文字。"""
    if not image_on(ev):
        return await bot.send(format_mystic(row))
    try:
        png = await asyncio.wait_for(get_mystic_png(row, quality_of(ev)), timeout=40)
    except asyncio.TimeoutError:
        logger.info("[FGOUID] 御主衣服卡首次渲染超时，先发文字版")
        return await bot.send(format_mystic(row) + "\n（首次生成要下图，稍后再发一次就有图了）")
    except Exception as e:
        logger.warning(f"[FGOUID] 御主衣服卡渲染失败，降级文字：{e}")
        png = None
    if png:
        return await bot.send(MessageSegment.image(png))
    await bot.send(format_mystic(row))


async def send_ce_card(bot: Bot, ev: Event, row) -> None:
    """发礼装卡；没有卡面数据 / 出图关闭 / 渲染失败时回落文字。"""
    if not image_on(ev):
        return await bot.send(format_ce(row))
    try:
        png = await asyncio.wait_for(
            get_ce_png(dict(row), load_details_for(row), lang_of(ev), quality_of(ev)), timeout=45)
    except asyncio.TimeoutError:
        logger.info("[FGOUID] 礼装卡首次渲染超时，先发文字版")
        return await bot.send(format_ce(row) + "\n（礼装卡首次生成要下图，稍后再发一次就有图了）")
    except Exception as e:
        logger.warning(f"[FGOUID] 礼装卡渲染失败，降级文字：{e}")
        png = None
    if png:
        return await bot.send(MessageSegment.image(png))
    await bot.send(format_ce(row))


def _qq_targets(ev: Event, text: str) -> list[str]:
    """从 @ 和文本里拾取 QQ 号。"""
    out: list[str] = []
    at = getattr(ev, "at", None)
    if isinstance(at, (list, tuple)):
        for x in at:
            q = str(x or "").strip()
            if q.isdigit():
                out.append(q)
    elif isinstance(at, str) and at.strip().isdigit():
        out.append(at.strip())
    for tok in re.split(r"[\s,，、]+", text or ""):
        tok = tok.strip().lstrip("@")
        if tok.isdigit() and 5 <= len(tok) <= 12:
            out.append(tok)
    seen, uniq = set(), []
    for q in out:
        if q not in seen:
            seen.add(q)
            uniq.append(q)
    return uniq


# ---------------------------------------------------------------- 回复频率限制
# 按 scope（群/私聊）滑动窗口计数，超了只回一次「慢点」，窗口内不刷屏。
_RATE_HITS: dict[str, list[float]] = {}
_RATE_WARNED: dict[str, float] = {}


def _rate_limited(bot: Bot, ev: Event) -> bool:
    """超过每分钟上限就回一句并返回 True（调用方直接 return）。"""
    scope = scope_of(ev)
    try:
        limit = int(all_of(scope).get("rate") or 0)
    except Exception:
        limit = 0
    if limit <= 0:
        return False
    if not limit:
        return False
    import time as _t

    now = _t.time()
    hits = [t for t in _RATE_HITS.get(scope, []) if now - t < 60]
    if len(hits) < limit:
        hits.append(now)
        _RATE_HITS[scope] = hits
        return False
    _RATE_HITS[scope] = hits
    last = _RATE_WARNED.get(scope, 0)
    if now - last > 30:              # 半分钟最多提示一次
        _RATE_WARNED[scope] = now
        wait = int(60 - (now - hits[0])) + 1
        asyncio.create_task(bot.send(
            f"慢点，{limit} 次/分钟的额度用完了，约 {wait} 秒后再试\n"
            "（额度可调：管理员发 fgo设置 限频 <次数>，0 为不限）"))
    return True


@sv.on_command(("拉黑", "屏蔽"), block=True)
async def fgo_block(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能用这个指令（GsCore 配置里的 masters）")
    raw = (ev.text or "").strip()
    act, _, rest = raw.partition(" ")
    if act in ("解除", "解黑", "移除", "删"):
        ev2 = ev
        ev2.text = rest
        return await fgo_unblock(bot, ev2)
    if act in ("列表", "名单", "list"):
        return await fgo_block_list(bot, ev)
    targets = _qq_targets(ev, ev.text or "")
    if not targets:
        return await bot.send("用法：fgo拉黑 <QQ号>　｜　fgo拉黑 解除 <QQ>　｜　fgo拉黑 列表")
    ok, skipped = [], []
    for q in targets:
        r = blacklist_mod.add(q)
        (ok if r == "ok" else skipped).append((q, r))
    lines = []
    if ok:
        lines.append(f"已拉黑 {len(ok)} 个：" + "、".join(q for q, _ in ok))
        lines.append("他们之后发 fgo 指令不会得到任何回复")
    for q, r in skipped:
        lines.append({"exists": f"{q} 已经在黑名单里了",
                      "admin": f"{q} 是机器人管理员，不能拉黑",
                      "bad": f"{q} 不是有效 QQ 号",
                      "fail": f"{q} 写入失败（可能是 GsCore 配置不可写）"}.get(r, f"{q} 失败"))
    await bot.send("\n".join(lines))


@sv.on_command(("解黑", "解除屏蔽"), block=True)
async def fgo_unblock(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能用这个指令（GsCore 配置里的 masters）")
    targets = _qq_targets(ev, ev.text or "")
    if not targets:
        return await bot.send("用法：fgo解黑 <QQ号>")
    done, missing = [], []
    for q in targets:
        (done if blacklist_mod.remove(q) == "ok" else missing).append(q)
    lines = []
    if done:
        lines.append("已解除：" + "、".join(done))
    if missing:
        lines.append("不在名单里：" + "、".join(missing))
    await bot.send("\n".join(lines))


@sv.on_command(("黑名单", "拉黑列表"), block=True)
async def fgo_block_list(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能看这个（GsCore 配置里的 masters）")
    await bot.send(blacklist_mod.describe())


@sv.on_command(("添加白名单", "加白名单", "加入白名单", "加白"), block=True)
async def fgo_allow_add(bot: Bot, ev: Event):
    """把 QQ 加进「记住我」白名单（管理员）。"""
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能用这个指令（GsCore 配置里的 masters）")
    from .core import self_login

    raw = (ev.text or "").strip()
    if raw in ("", "列表", "名单", "list"):
        return await bot.send(self_login.describe_allow())
    targets = _qq_targets(ev, raw)
    if not targets:
        return await bot.send("用法：fgo添加白名单 <QQ号>　｜　fgo删除白名单 <QQ>　｜　fgo白名单列表")
    ok, skipped = [], []
    for q in targets:
        r = self_login.allow_add(q)
        if r == "ok":
            ok.append(q)
        else:
            skipped.append((q, r))
    lines = []
    if ok:
        lines.append(f"已加入白名单 {len(ok)} 个：" + "、".join(ok))
        lines.append("他们发 fgo确认 记住我 时会记住 access_key")
    for q, r in skipped:
        lines.append({"exists": f"{q} 已经在白名单里了",
                      "env": f"{q} 已在环境变量白名单里",
                      "bad": f"{q} 不是有效 QQ 号",
                      "fail": f"{q} 写入失败（数据目录不可写？）"}.get(r, f"{q} 失败"))
    await bot.send("\n".join(lines))


@sv.on_command(("删除白名单", "移除白名单", "取消白名单", "解白"), block=True)
async def fgo_allow_remove(bot: Bot, ev: Event):
    """把 QQ 移出「记住我」白名单（管理员）。"""
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能用这个指令（GsCore 配置里的 masters）")
    from .core import self_login

    targets = _qq_targets(ev, ev.text or "")
    if not targets:
        return await bot.send("用法：fgo删除白名单 <QQ号>　｜　fgo白名单列表")
    done, skipped = [], []
    for q in targets:
        r = self_login.allow_remove(q)
        if r == "ok":
            done.append(q)
        else:
            skipped.append((q, r))
    lines = []
    if done:
        lines.append("已移出白名单：" + "、".join(done))
    for q, r in skipped:
        lines.append({"env": f"{q} 在环境变量白名单里，指令删不掉（改 FGOUID_REMEMBER_UIDS）",
                      "missing": f"{q} 不在白名单里",
                      "bad": f"{q} 不是有效 QQ 号",
                      "fail": f"{q} 写入失败（数据目录不可写？）"}.get(r, f"{q} 失败"))
    await bot.send("\n".join(lines))


@sv.on_command(("白名单列表", "记住列表", "记住白名单"), block=True)
async def fgo_allow_list(bot: Bot, ev: Event):
    """看「记住我」白名单（管理员）。"""
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能用这个指令（GsCore 配置里的 masters）")
    from .core import self_login

    await bot.send(self_login.describe_allow())


@sv.on_command("从者", block=True)
async def fgo_servant(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    name = (ev.text or "").strip()
    name, region = _split_region(name)
    # fgo从者特性 / fgo从者特攻 / fgo从者特攻对象：由既有「从者」指令承接
    if name.startswith("特性"):
        return await _send_trait_arg(bot, ev, name[len("特性"):])
    if name.startswith("特攻对象"):
        return await _send_tokou_object_arg(bot, ev, name[len("特攻对象"):])
    if name.startswith("特攻"):
        return await _send_tokou_category_arg(bot, ev, name[len("特攻"):])
    # 从者资料细分卡：fgo从者技能 / fgo从者宝具 / fgo从者追加技能
    detail = servant_detail.parse_query(name)
    if detail is not None:
        mode, arg, dset, ok = detail
        if not ok:
            if mode == "class":
                return await bot.send(
                    "职阶技能没有套号。\n用法：fgo从者职阶技能 <从者名/编号>")
            return
        return await _send_detail_arg(bot, ev, arg, mode, dset, region)
    # 从者尾部「立绘」：fgo从者 摩根 立绘 / fgo从者 002 立绘
    if name.endswith("立绘") and len(name) > 2:
        base = name[:-2].strip(" 　·・,，。")
        if base:
            return await _send_art_arg(bot, ev, base, region)
    # 末尾数字 = 第几套技能/宝具：fgo从者 所长 2
    set_no = 1
    m_set = re.search(r"\s(\d{1,2})$", name)
    if m_set:
        set_no = max(1, min(int(m_set.group(1)), 9))
        name = name[:m_set.start()].strip()
    # fgo从者币 / fgo从者币 <名字> 转给硬币查询
    if name.startswith("币"):
        return await _coins_impl(bot, ev, name[1:].strip())
    # fgo从者羁绊户口 [职阶] 转给羁绊户口
    if name.startswith("羁绊户口"):
        return await _bond_rank_impl(bot, ev, name[len("羁绊户口"):].strip())
    if not name:
        return await bot.send("用法：fgo从者 <名称>，例如 fgo从者 摩根")
    rows = find_servants(name)
    if not rows:
        return await bot.send(f"未找到从者：{name}（可用「职阶 + 名称」区分重名，如 fgo从者 剑 伊吹童子）")
    if len(rows) > 1:
        shown = parse_servant_query(name)[0] or name
        return await bot.send(candidate_text(rows, shown))
    await send_servant_card(bot, ev, rows[0], set_no=set_no, region=region)


@sv.on_command(("素材", "刷素材"), block=True)
async def fgo_material_drop(bot: Bot, ev: Event):
    """fgo素材 <素材名> [常驻|活动|全部]：日服副本掉落 Top 5（CN 素材名/地点优先）。"""
    if _rate_limited(bot, ev):
        return
    from .core import material_drop, material_drop_card

    arg = (ev.text or "").strip()
    scope_words = {
        "常驻": "permanent", "自由": "permanent", "常驻自由本": "permanent",
        "活动": "event", "活动本": "event", "全部": "all",
    }
    scope = "permanent"
    parts = arg.split(None, 1)
    if len(parts) == 2 and parts[0] in scope_words:
        scope = scope_words[parts[0]]
        arg = parts[1].strip()
    else:
        m_scope = re.match(
            r"^(.*?)\s+(常驻|自由|常驻自由本|活动|活动本|全部)$", arg)
        if m_scope and m_scope.group(1).strip():
            arg = m_scope.group(1).strip()
            scope = scope_words[m_scope.group(2)]
    if not arg:
        return await bot.send(
            "用法：fgo素材 <素材名> [常驻|活动|全部]\n"
            "例如：fgo素材 龙之牙 / fgo素材 龙之牙 活动 / fgo素材 龙之牙 全部")

    try:
        matches = material_drop.find_materials(arg)
        if not matches:
            unfarmable = material_drop.find_materials(arg, include_unfarmable=True)
            if unfarmable:
                names = []
                for it in unfarmable[:5]:
                    nm = str(it.get("name") or "")
                    if nm and nm not in names:
                        names.append(nm)
                extra = "" if names == [str(arg).strip()] else (
                    f"（{'、'.join(names)}）" if names else "")
                return await bot.send(
                    f"「{arg}」{extra}不是可刷取素材，不提供副本查询。\n"
                    "当前只支持可通过常驻副本（自由本/白纸化/常驻戴冠战）"
                    "或当前/未来日服活动本刷取的素材；圣晶石、圣杯、传承结晶等不可刷取道具会被排除。")
            return await bot.send(
                f"未找到素材「{arg}」。用法：fgo素材 <素材名> [常驻|活动|全部]\n"
                "支持国服素材名与日服素材名。")
    except material_drop.MaterialDropError as e:
        return await bot.send(f"素材掉落数据暂不可用：{e}")
    if len(matches) > 1:
        lines = [f"「{arg}」命中 {len(matches)} 个素材，请写全名："]
        for it in matches[:8]:
            jp = f"（{it['name_jp']}）" if it.get("name_jp") and it["name_jp"] != it["name"] else ""
            lines.append(f"· {it['name']}{jp}")
        if len(matches) > 8:
            lines.append(f"……还有 {len(matches) - 8} 个，加关键词再查")
        return await bot.send("\n".join(lines))

    try:
        model = material_drop.load_model(int(matches[0]["id"]), scope=scope)
        if scope == "permanent" and model is not None and not model["rows"]:
            try:
                ev_model = material_drop.load_model(int(matches[0]["id"]), scope="event")
            except material_drop.MaterialDropError:
                ev_model = None
            if ev_model and ev_model["rows"]:
                return await bot.send(
                    f"「{model['item']['name']}」在常驻副本暂无可用样本，"
                    f"但日服当前/未来活动本有 {ev_model['total_rows']} 条掉落样本；"
                    f"可改用：fgo素材 {arg} 活动 或 fgo素材 {arg} 全部")
    except material_drop.MaterialDropError as e:
        return await bot.send(f"素材掉落数据暂不可用：{e}")
    if model is None:
        return await bot.send(f"未找到素材：{arg}")
    if image_on(ev):
        try:
            png = await asyncio.wait_for(
                material_drop_card.get_png(model, quality_of(ev)), timeout=120)
            if png:
                await bot.send(MessageSegment.image(png))
                return
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[FGOUID] 素材掉落下图失败，回退文字：{e}")
    await bot.send(material_drop_card.format_text(model))


@sv.on_command("立绘", block=True)
async def fgo_art(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    arg = (ev.text or "").strip()
    arg, region = _split_region(arg)
    await _send_art_arg(bot, ev, arg, region)


@sv.on_fullmatch("特性", block=True)
async def fgo_trait_index(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    await _send_trait_index_card(bot, ev)


@sv.on_command("特攻", block=True)
async def fgo_tokou_list(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    arg = (ev.text or "").strip()
    if arg:
        return await bot.send(
            "用法：fgo特攻（查看特攻索引，不带参数）\n"
            "查某类特攻从者：fgo从者特攻 <类别> [职阶]\n"
            "查某从者特攻对象：fgo从者特攻对象 <从者> [类别]")
    await _send_tokou_index_card(bot, ev)


@sv.on_command("礼装", block=True)
async def fgo_ce(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    name = (ev.text or "").strip()
    if not name:
        return await bot.send("用法：fgo礼装 <名称>，例如 fgo礼装 宝石翁")
    rows = find_ces(name)
    if not rows:
        return await bot.send(f"未找到礼装：{name}")
    if len(rows) > 1:
        lines = [f"「{name}」有 {len(rows)} 张礼装："]
        lines += [f"· {searcher.describe_hit('ce', r)}" for r in rows[:8]]
        lines.append("加关键词再查，或者直接发 fgo<更完整的名称>")
        return await bot.send("\n".join(lines))
    await send_ce_card(bot, ev, rows[0])


@sv.on_command("御主衣服", block=True)
async def fgo_mystic(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    name = (ev.text or "").strip()
    if not name:
        return await bot.send("用法：fgo御主衣服 <名称>，例如 fgo御主衣服 决战用迦勒底制服")
    rows = find_mystic_codes(name)
    if not rows:
        return await bot.send(f"未找到御主衣服：{name}")
    if len(rows) > 1:
        lines = [f"「{name}」有 {len(rows)} 件御主衣服："]
        lines += [f"· {searcher.describe_hit('mystic', r)}" for r in rows[:8]]
        lines.append("加关键词再查，或者直接发 fgo<更完整的名称>")
        return await bot.send("\n".join(lines))
    await send_mystic_card(bot, ev, rows[0])


@sv.on_command("活动", block=True)
async def fgo_event(bot: Bot, ev: Event):
    """fgo活动 = fgo日历：都出官网公告日历（同一结果）。"""
    if _rate_limited(bot, ev):
        return
    return await fgo_calendar(bot, ev)


@sv.on_command("卡池", block=True)
async def fgo_gacha(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    kw = (ev.text or "").strip()
    rows = search_official_gacha(kw, limit=10)
    if not image_on(ev):
        return await bot.send(format_gacha(rows))
    try:
        # 首屏要下横幅（~150KB/张），给个上限，超时先发文字，缓存会留给下一次
        from .core.gacha_card import get_gacha_timeline_png

        png = await asyncio.wait_for(
            get_gacha_timeline_png(rows, kw, quality_of(ev)), timeout=25)
    except asyncio.TimeoutError:
        logger.info("[FGOUID] 卡池卡首次渲染超时，先发文字版")
        return await bot.send(format_gacha(rows) + "\n（卡池卡首次生成要下图，稍后再发一次就有图了）")
    except Exception as e:
        logger.warning(f"[FGOUID] 卡池卡渲染失败，降级文字：{e}")
        png = None
    if png:
        return await bot.send(MessageSegment.image(png))
    await bot.send(format_gacha(rows))


# ---------------------------------------------------------------- Chaldea 阵容

_TEAMS_STATE: dict[str, dict] = {}
TEAMS_TTL = 1800
TEAMS_PER_PAGE = 4
TEAMS_MIN, TEAMS_MAX = 1, 8
TEAMS_MAX_PAGES = 3        # 关卡浏览：最多 3 页
TEAMS_FILTER_PAGES = 2     # 按从者筛：最多 2 页
PAGE_NEXT = ("下一页", "下页", "翻页", "next", "+1")
PAGE_PREV = ("上一页", "上页", "prev", "-1")
NUM_CN = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮"


def _teams_text(model: dict) -> str:
    """没有图（或出图关闭）时的文字版。"""
    head = f"【{model['name']}】"
    if model.get("ap"):
        head += f" {model['ap']}AP"
    tags = []
    if model.get("filtered"):
        tags.append(f"只看 {model.get('svt_name')}")
    if int(model.get("page") or 1) > 1:
        tags.append(f"第 {model.get('page')} 页")
    lines = [head + ("　" + "　".join(tags) if tags else ""),
             f"共享 {model.get('total') or 0} 队　关卡 {model['qid']}/{model['phase']}"]
    if model.get("empty"):
        lines.append(model["empty"])
        return "\n".join(lines)
    for t in model.get("teams") or []:
        seats = " ｜ ".join(
            f"{s['name']} 宝{s['np']} Lv{s['lv']}"
            + (f" 追{'/'.join(str(x) for x in s['append'])}" if any(s.get("append") or []) else "")
            + "".join(f" +{c['name']}" for c in (s.get("ces") or []))
            for s in t.get("seats") or [])
        mc = (t.get("mc") or {}).get("name") or "—"
        lines.append(f"{NUM_CN[t['idx'] - 1]} 👍{t['up']}　{seats}　｜ {mc}")
    rng = "/".join(str(t["idx"]) for t in model["teams"])
    lines.append(f"看操作：fgo阵容 {rng}（或 fgo阵容 1操作）")

    return "\n".join(lines)


async def _teams_ops(bot: Bot, ev: Event, idx: int):
    st = _TEAMS_STATE.get(str(ev.user_id))
    if not st or time.time() - st["ts"] > TEAMS_TTL:
        return await bot.send("先发 fgo阵容 查一次，再回 1/2/3 看那一队的操作顺序（30 分钟内有效）")
    model = st["model"]
    team = next((x for x in model.get("teams") or [] if x["idx"] == idx), None)
    if team is None:
        rng = "/".join(str(x["idx"]) for x in model.get("teams") or [])
        return await bot.send(f"没有第 {idx} 队，这次查到的是 {rng}")
    from .core import chaldea, teams_action

    if image_on(ev):
        try:
            png = await asyncio.wait_for(
                teams_action.get_png(model, team, quality_of(ev)), timeout=90)
            if png:
                await bot.send(MessageSegment.image(png))
                return
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[FGOUID] 阵容操作图渲染失败，回退文字：{e}")
    quest = {}
    try:
        quest = await asyncio.to_thread(
            chaldea.quest_battle, int(model.get("qid") or 0), model.get("phase"), "CN")
    except Exception:
        pass
    am = await asyncio.to_thread(teams_action.build_action_model, model, team, quest)
    await bot.send(teams_action.format_text(am))


async def _teams_query(bot: Bot, ev: Event, qid: int | None, phase: int | None = None,
                       svt_ids: tuple = (), offset: int = 0, max_pages: int | None = None,
                       next_event: bool = False, preview: bool = False,
                       per_page: int | None = None):
    from .core import chaldea, teams_ui

    per_page = max(TEAMS_MIN, min(int(per_page or TEAMS_PER_PAGE), TEAMS_MAX))
    limit = 1
    try:
        model = await asyncio.wait_for(
            asyncio.to_thread(chaldea.build, qid, phase, per_page, "CN", offset,
                              svt_ids, next_event, preview),
            timeout=90)
    except asyncio.TimeoutError:
        return await bot.send("阵容接口响应太慢，稍后再试一次（数据会缓存，第二次快很多）")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[FGOUID] 阵容查询失败：{e}")
        return await bot.send(f"阵容查询失败：{e}\n（Chaldea 是社区接口，偶尔会抽风）")

    if not model.get("teams"):
        if offset:
            return await bot.send("没有更多阵容了（已经到底）")
        if svt_ids and model.get("name"):
            return await bot.send(f"{model['name']} 里暂时没有用过 {model.get('svt_name')} 的共享阵容")
        return await bot.send(model.get("empty") or "这个关卡还没有人上传阵容")

    page = int(model.get("page") or 1)
    model["pages"] = limit
    _TEAMS_STATE[str(ev.user_id)] = {
        "ts": time.time(), "qid": model["qid"], "phase": model["phase"],
        "svt": tuple(svt_ids), "page": page, "max_pages": limit, "model": model,
        "per_page": per_page,
        "next": next_event, "preview": preview or bool(model.get("preview")),
    }

    if image_on(ev):
        png = await teams_ui.get_png(model, quality_of(ev))
        if png:
            await bot.send(MessageSegment.image(png))
            return
    await bot.send(_teams_text(model))


async def _teams_turn(bot: Bot, ev: Event, delta: int):
    st = _TEAMS_STATE.get(str(ev.user_id))
    if not st or time.time() - st["ts"] > TEAMS_TTL:
        return await bot.send("先发 fgo阵容 查一次，再用 fgo阵容 下一页 翻页（30 分钟内有效）")
    page = int(st["page"]) + delta

    per = int(st.get("per_page") or TEAMS_PER_PAGE)
    return await _teams_query(bot, ev, st["qid"], st["phase"], st["svt"],
                              0, 1, st.get("next", False), st.get("preview", False),
                              per_page=per)


def _split_quest_servant(arg: str) -> tuple[str, tuple]:
    """「术冠 伊什塔尔」这种两段式：后面是从者名就拆出来。"""
    from .core.db import find_servants

    parts = arg.split()
    if len(parts) < 2:
        return arg, ()
    # 职阶词（如「终章击退战 骑」的「骑」）不是从者名：不能被模糊搜索
    # 命中「骑士迪昂」而把活动+职阶拆成「活动 + 从者」，否则排期变体会丢失。
    from .core import chaldea as _ch
    from .core import parsing as _parsing

    if _parsing.parse_class_filter(parts[-1]) is not None:
        return arg, ()
    svts = find_servants(parts[-1])
    names = {r["name"] for r in svts} if svts else set()
    if len(names) == 1:
        head = " ".join(parts[:-1]).strip()
        if head:
            return head, tuple(int(r["id"]) for r in svts)
    return arg, ()


async def _teams_for(bot: Bot, ev: Event, qpart: str, svt_ids: tuple = (),
                     per_page: int | None = None):
    """把「关卡/活动关键词」解析成关卡再查阵容；解析不了返回 False。"""

    spec = chaldea.parse_quest_spec(qpart)
    if spec:
        await _teams_query(bot, ev, spec[0], spec[1], svt_ids, per_page=per_page)
        return True

    from .core import chaldea as _ch
    sched_hit = _ch.match_schedule(qpart)
    if sched_hit:
        if sched_hit.get("qid"):
            await _teams_query(bot, ev, int(sched_hit["qid"]), None, svt_ids, per_page=per_page)
            return True
        qpart = sched_hit.get("query") or qpart

    rows = chaldea.search_quests(qpart)
    if rows:
        wars = {int(r["war_id"] or 0) for r in rows}
        if len(wars) == 1 and len(rows) > 1:
            best = max(rows, key=lambda r: int(r["id"]))
            await _teams_query(bot, ev, int(best["id"]), None, svt_ids, per_page=per_page)
            return True
        if len(rows) > 1:
            lines = [f"「{qpart}」命中 {len(rows)} 个关卡，挑一个发 fgo阵容 <关卡ID>："]
            for r in rows[:8]:
                where = chaldea.flat(r["war"] or r["type"] or "")
                lines.append(f"· {r['id']}　{chaldea.flat(r['name'])[:26]}　（{where[:16]}）")
            await bot.send("\n".join(lines))
            return True
        await _teams_query(bot, ev, int(rows[0]["id"]), None, svt_ids)
        return True

    # 冠位副本一直开放：剑冠/杀冠/术冠 这类词直接定位对应职阶
    gq = chaldea.grand_quest(qpart)
    if gq:
        await _teams_query(bot, ev, int(gq["qid"]), None, svt_ids,
                           preview=bool(gq.get("preview")))
        return True

    # 国服还没有的活动（未来活动名）→ 走日服前瞻
    nxt = chaldea.search_next_quests(qpart)
    if nxt:
        await _teams_query(bot, ev, int(nxt["qid"]), None, svt_ids, preview=True)
        return True
    if sched_hit:
        await bot.send(f"「{sched_hit['name']}」已排期，但当前还没有可用的关卡数据/ID；"
                       f"等上游数据同步后这条指令会自动生效，也可用 fgo阵容 <关卡ID> 先查。")
        return True
    return False


async def _teams_quest_config(bot: Bot, ev: Event, arg: str, kind: str = "配置"):
    """`fgo阵容配置` / `fgo阵容敌方配置`：独立关卡配置卡（JP Atlas 数据）。"""
    from .core import chaldea, quest_config_card

    qid = None
    phase = None
    if arg:
        spec = chaldea.parse_quest_spec(arg)
        if spec:
            qid, phase = spec
        else:
            hit = chaldea.match_schedule(arg)
            if hit and hit.get("qid"):
                qid = int(hit["qid"])
            elif hit and isinstance((hit.get("entry") or {}).get("variants"), dict) \
                    and (hit.get("entry") or {}).get("variants"):
                variants = (hit.get("entry") or {}).get("variants") or {}
                keys = "/".join(str(k) for k in variants)
                return await bot.send(
                    f"「{hit.get('name')}」分职阶，请用 fgo阵容{kind} {arg} <职阶> 查询（{keys}）")
            if qid is None:
                rows = chaldea.search_quests(arg)
                if rows:
                    if len(rows) == 1:
                        qid = int(rows[0]["id"])
                    else:
                        wars = {int(r["war_id"] or 0) for r in rows}
                        if len(wars) == 1:
                            qid = max(int(r["id"]) for r in rows)
                        else:
                            lines = [f"「{arg}」命中 {len(rows)} 个关卡，请用 fgo阵容{kind} <关卡ID>："]
                            for r in rows[:8]:
                                where = chaldea.flat(r["war"] or r["type"] or "")
                                lines.append(f"· {r['id']}　{chaldea.flat(r['name'])[:26]}　（{where[:16]}）")
                            await bot.send("\n".join(lines))
                            return
                else:
                    gq = await asyncio.to_thread(chaldea.grand_quest, arg)
                    if gq:
                        qid = int(gq["qid"])
                    else:
                        nxt = await asyncio.to_thread(chaldea.search_next_quests, arg)
                        if nxt:
                            qid = int(nxt["qid"])
                        else:
                            return await bot.send(
                                f"没找到关卡「{arg}」。用法：fgo阵容{kind} <活动/关卡/关卡ID>\n"
                                f"例：fgo阵容{kind} 终章击退战 狂")
    else:
        st = _TEAMS_STATE.get(str(ev.user_id))
        if st and time.time() - st["ts"] <= TEAMS_TTL:
            qid, phase = st.get("qid"), st.get("phase")
        else:
            cur = await asyncio.to_thread(chaldea.current_quest, "JP")
            if not cur or not cur.get("qid"):
                msg = (cur or {}).get("message") or "没找到当前关卡"
                return await bot.send(msg + f"\n用法：fgo阵容{kind} <活动/关卡/关卡ID>")
            qid = int(cur["qid"])

    if not qid:
        return await bot.send(f"没找到关卡。用法：fgo阵容{kind} <活动/关卡/关卡ID>")
    if not image_on(ev):
        try:
            model = await asyncio.to_thread(quest_config_card.load_model, int(qid), phase)
            await bot.send(quest_config_card.format_text(model))
        except Exception as e:  # noqa: BLE001
            await bot.send(f"关卡配置获取失败：{e}")
        return
    try:
        png = await asyncio.wait_for(
            quest_config_card.get_png(int(qid), phase, quality_of(ev)), timeout=120)
        if png:
            await bot.send(MessageSegment.image(png))
            return
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[FGOUID] 关卡配置图渲染失败，回退文字：{e}")
    try:
        model = await asyncio.to_thread(quest_config_card.load_model, int(qid), phase)
        await bot.send(quest_config_card.format_text(model))
    except Exception as e:  # noqa: BLE001
        await bot.send(f"关卡配置获取失败：{e}")


@sv.on_command(("阵容", "配队", "队伍"), block=True)
async def fgo_teams(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    """Chaldea 玩家共享阵容：默认取当前活动最高难度周回本的前 3 队。"""

    arg = (ev.text or "").strip()

    # ⓪ 关卡配置 / 敌方配置：fgo阵容配置 / fgo阵容敌方配置（可带关卡参数）
    from .core import quest_config_card as _qcard

    cfg_kind, cfg_arg = _qcard.parse_command_arg(arg)
    if cfg_kind:
        return await _teams_quest_config(bot, ev, cfg_arg, cfg_kind)

    # ① 查某队操作：fgo阵容 2操作 / fgo阵容 2详细操作
    m_ops = re.search(r"(\d{1,2})\s*(?:详细)?操作", arg)
    if m_ops:
        return await _teams_ops(bot, ev, int(m_ops.group(1)))

    # ② 数量：结尾的数字 1~8 = 显示几队（默认 4）
    per_page = None
    m_num = re.search(r"(?:^|\s)(\d{1,2})\s*$", arg)
    if m_num and TEAMS_MIN <= int(m_num.group(1)) <= TEAMS_MAX:
        per_page = int(m_num.group(1))
        arg = arg[:m_num.start()].strip()

    # ③ 追问：单个数字（1~2、6~15）= 看第 N 队的操作
    if arg.isdigit() and 1 <= int(arg) <= 15 and len(arg) <= 2:
        return await _teams_ops(bot, ev, int(arg))

    # ④ 没给关卡 → 当前活动最高难度
    if not arg:
        return await _teams_query(bot, ev, None, per_page=per_page)

    # ④ 口语化的「最高难度」也认（90++/90+/最高）
    if arg in ("最高难度", "最高", "顶配", "90++", "90+", "90+++", "90"):
        return await _teams_query(bot, ev, None, per_page=per_page)

    # ⑤ 先拆「关卡 + 从者」两段式（术冠 伊什塔尔）
    qpart, paired = _split_quest_servant(arg)
    if paired:
        if await _teams_for(bot, ev, qpart, paired, per_page=per_page):
            return
        # 拆错了（比如「弓 5星 伊什塔尔」）：整串再当从者查询试一次
        from .core.db import find_servants as _fs

        svts = _fs(arg)
        if svts and len({r["name"] for r in svts}) == 1:
            return await _teams_query(bot, ev, None, per_page=per_page,
                                      svt_ids=tuple(int(r["id"]) for r in svts))
        return await bot.send(f"没找到关卡「{qpart}」，试试 fgo阵容 弓冠 或 fgo阵容 94150847")

    # ⑥ 先按从者名筛（从者在当前活动最高难度里出现过）
    from .core.db import find_servants

    svts = find_servants(arg)
    exact = [r for r in svts if str(r["name"]) == arg]   # 名字完全一致就先只用这几条
    if exact:
        svts = exact
    if svts:
        names = {r["name"] for r in svts}
        if len(names) == 1:
            return await _teams_query(bot, ev, None, per_page=per_page,
                                      svt_ids=tuple(int(r["id"]) for r in svts))
        lines = [f"「{arg}」命中 {len(svts)} 位从者，加职阶或星级再试："]
        for r in svts[:8]:
            lines.append(f"· {r['name']}　{r['servant_class']} {r['rarity']}★")
        lines.append("例：fgo阵容 弓 5星 伊什塔尔")
        return await bot.send("\n".join(lines))

    # ⑦ 关卡名 / 活动名（含国服还没有的，走日服前瞻）
    if await _teams_for(bot, ev, arg, per_page=per_page):
        return
    await bot.send(
        f"没找到「{arg}」对应的关卡或从者。\n"
        "用法：fgo阵容（当前活动）／fgo阵容 弓冠／fgo阵容 94150847／"
        "fgo阵容 伊什塔尔／fgo阵容 术冠 伊什塔尔\n"
        "数量：fgo阵容 4 ／ fgo阵容 术冠 伊什塔尔 5（3~5 队，默认 3）")


@sv.on_command("冠位下一页", block=True)
async def fgo_teams_next(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    return await _teams_turn(bot, ev, 1)


@sv.on_fullmatch(("今日老公", "今日老公", "老公"), block=True)
async def fgo_husband(bot: Bot, ev: Event):
    return await _waifu_impl(bot, ev, kind="husband")


@sv.on_fullmatch(("今日老婆", "今日老婆", "老婆"), block=True)
async def fgo_waifu(bot: Bot, ev: Event):
    return await _waifu_impl(bot, ev, kind="wife")


async def _waifu_impl(bot: Bot, ev: Event, kind: str = "wife"):
    if _rate_limited(bot, ev):
        return
    pick = today_waifu(ev.user_id, kind=kind)
    if pick is None:
        return await bot.send("数据还没同步好，稍后再试")
    if not image_on(ev):
        return await bot.send(format_waifu(pick))
    # 先出专门的「今日老婆」卡（粉色 + 立绘 + 召唤语），失败再回落到从者卡
    try:
        from .core.waifu_card import get_waifu_png

        png = await asyncio.wait_for(get_waifu_png(pick, quality_of(ev)), timeout=45)
        if png:
            return await bot.send(MessageSegment.image(png))
    except Exception as e:
        logger.warning(f"[FGOUID] 今日老婆卡渲染失败，回落从者卡：{e}")
    try:
        pngs = await render_cards(pick["id"], lang=lang_of(ev), quality=quality_of(ev),
                                  skill=skill_of(ev))
    except Exception as e:
        logger.warning(f"[FGOUID] 今日老婆卡渲染失败，降级文字：{e}")
        pngs = []
    if pngs:
        # 带一行说明，不然和普通从者卡看不出区别
        cap = (f"🎴 今日老婆 · {pick['date']}\n"
               f"{pick['name']}　{'★' * int(pick.get('rarity') or 0)}　"
               f"{CLASS_CN.get(str(pick.get('servant_class')).lower(), '')}"
               f"　｜　从 {pick['pool']} 位里抽的，最近 3 天不重复")
        return await bot.send([MessageSegment.text(cap + "\n"),
                               *[MessageSegment.image(p) for p in pngs]])
    await bot.send(format_waifu(pick))


# 统一入口：fgo设置 <项> <值>（旧的单指令已下线）
SETTING_ITEMS = {
    "语言": "lang", "lang": "lang",
    "画质": "quality", "quality": "quality",
    "技能": "skill", "skill": "skill",
    "限频": "rate", "频率": "rate", "rate": "rate",
    "公告": "notice", "notice": "notice",
    "抽卡记录": "hist", "记录": "hist", "hist": "hist",
    "数据区服": "region", "数据进度": "region", "进度": "region",
    "区服": "region", "region": "region",
}


@sv.on_command("设置", block=True)
@admin_only
async def fgo_settings(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    arg = (ev.text or "").strip()
    if arg:
        return await _settings_dispatch(bot, ev, arg)
    try:
        from .core.settings_card import get_settings_png

        png = await get_settings_png(ev, quality_of(ev))
        if png:
            return await bot.send(MessageSegment.image(png))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[FGOUID] 设置卡渲染失败，降级文字：{e}")
    await bot.send(format_settings(ev))


async def _settings_dispatch(bot: Bot, ev: Event, arg: str):
    """把「fgo设置 <项> <值>」转给对应的子处理函数（旧单指令共用同一套实现）。"""
    import copy

    item, _, val = arg.partition(" ")
    key = SETTING_ITEMS.get(item.strip().lower())
    if not key:
        items = "语言 / 画质 / 技能 / 数据进度 / 限频 / 公告 / 抽卡记录"
        return await bot.send(f"用法：fgo设置 <项> <值>\n可选：{items}\n"
                              f"例：[b]fgo设置 画质 高清[/b]　[b]fgo设置 数据进度 最新[/b]")
    ev2 = copy.copy(ev)
    ev2.text = val.strip()
    handler = {
        "lang": fgo_set_lang, "quality": fgo_set_quality,
        "skill": fgo_set_skill, "rate": fgo_set_rate, "notice": fgo_set_notice,
        "hist": fgo_set_hist, "region": fgo_set_region,
    }[key]
    return await handler(bot, ev2)


@sv.on_command("设置抽卡记录", block=True)
@admin_only
async def fgo_set_hist(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    arg = (ev.text or "").strip()
    val = parse_bool(arg)
    if val is None:
        return await bot.send("用法：fgo设置抽卡记录 开 / 关\n"
                              "开会把每次登录拉到的 60 天逐抽记录永久累积，"
                              "用于 2026 记录、抽卡时间轴等；关掉后不同步也不再整理（默认开）")
    set_hist(val)
    if val:
        return await bot.send("抽卡记录保留：已开启 ✅ 下次登录开始累积；"
                              "后台整理任务会在下次重启后启动")
    return await bot.send("抽卡记录保留：已关闭 ✅ 按老规则照常拉取和存盘，"
                          "但不做断档重置、也不起后台整理任务（数据会一直累积不清理）")


async def fgo_set_region(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    arg = (ev.text or "").strip()
    want = parse_region(arg)
    if not want:
        return await bot.send("用法：fgo设置 数据进度 国服/最新")
    put(scope_of(ev), "region", want)
    return await bot.send(f"数据进度已设为「{'最新（含未实装）' if want == 'JP' else '国服（只看已实装）'}」。"
                          f"查从者时也可临时加「最新 / 国服」：fgo摩根 最新")


async def fgo_set_lang(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    arg = (ev.text or "").strip()
    if arg in ("中", "中文", "zh"):
        want = "zh"
    elif arg in ("日", "日文", "jp", "ja"):
        want = "jp"
    else:
        return await bot.send("用法：fgo设置 语言 中/日")
    cur = all_of(scope_of(ev))
    if want == cur.get("lang"):
        return await bot.send(f"语言已经是{'中文' if want == 'zh' else '日文'}了")
    put(scope_of(ev), "lang", want)
    if want == "jp":
        await bot.send("语言已切换为日文 ✅ 从者卡/礼装卡的名称改成日文主显、中文小字（帮助卡与卡池仍中文）")
    else:
        await bot.send("语言已切换为中文 ✅")


async def fgo_set_quality(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    arg = (ev.text or "").strip()
    val = parse_quality(arg)
    if val is None:
        return await bot.send("用法：fgo设置画质 高清 / 标准 / 省流\n"
                              "高清（PNG 1.3MB）· 标准（WebP 360KB）· 省流（小图 WebP 200KB）")
    put(scope_of(ev), "quality", val)
    tip = {"hd": "高清：PNG，最清晰", "std": "标准：WebP，体积约 1/3.6，手机上看不出差别",
           "lite": "省流：分辨率降到 1.5 倍，体积约 1/6"}[val]
    await bot.send(f"画质已切换为{tip} ✅")


async def fgo_set_skill(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    arg = (ev.text or "").strip()
    val = parse_skill(arg)
    if val is None:
        return await bot.send("用法：fgo设置 技能 精简/完整\n"
                              "精简＝只显示 Lv.1/6/10 三格（默认，卡矮约 25%）· 完整＝十级全列")
    put(scope_of(ev), "skill", val)
    tip = "精简：只显示技能本断点 Lv.1/6/10" if val == "compact" else "完整：显示 Lv.1–10 全部数值"
    await bot.send(f"技能数值已切换为{tip} ✅")


@sv.on_command(("图鉴", "从者图鉴", "我的图鉴"), block=True)
async def fgo_collection(bot: Bot, ev: Event):
    """从者图鉴：默认五星，可加 4星 / 全部；按图鉴编号倒序（实装时间从新到旧）。"""
    if _rate_limited(bot, ev):
        return
    from .core.collection_card import CLS_WORDS, collect, get_png, text as coll_text

    arg = (ev.text or "").strip().lower()
    if any(k in arg for k in ("全部", "所有", "all")):
        return await bot.send(
            "图鉴不支持「全部」——数据量太大，太长没法看。\n"
            "用法：fgo我的图鉴（五星）／fgo我的图鉴 四星／fgo我的图鉴 五星 弓／fgo我的图鉴 四星 术")
    mode = "4" if any(k in arg for k in ("4星", "四星", "4★", "四")) else "5"
    cls = ""
    for word, key in CLS_WORDS.items():
        if word in arg:
            cls = key
            break
    # 去掉星数/职阶词后还剩东西 → 说明指令写错了
    rest = arg
    for word in ("5星", "五星", "5★", "4星", "四星", "4★", "五", "四", "星"):
        rest = rest.replace(word, "")
    for word in CLS_WORDS:
        rest = rest.replace(word, "")
    if rest.strip():
        return await bot.send(
            "用法：fgo我的图鉴（五星）／fgo我的图鉴 四星／fgo我的图鉴 五星 弓／fgo我的图鉴 四星 术\n"
            "职阶可写：剑 弓 枪 骑 术 杀 狂 裁 仇 月癌 AE 降临 伪装 盾 兽")

    model = await asyncio.to_thread(collect, ev.user_id, mode, cls)
    if not model["total"]:
        return await bot.send("图鉴数据为空，请先 fgo登录 同步。")
    if not image_on(ev):
        return await bot.send(coll_text(model))
    png = await get_png(model, quality_of(ev))
    if png:
        return await bot.send(MessageSegment.image(png))
    await bot.send(coll_text(model))


# 后台任务要留引用，否则可能被 GC 掉
_bg_tasks: set[asyncio.Task] = set()


_PREWARM_TASK: "asyncio.Task | None" = None


async def _prewarm_job(bot: Bot, tiers: tuple, budget: int) -> None:
    """后台连续下载热点素材，完成后汇报一条结果。"""
    try:
        r = await prewarm_run_all(tiers=tiers, time_budget=budget)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[FGOUID] 素材下载中断：{e}")
        try:
            await bot.send(f"素材下载中断：{e}")
        except Exception:
            pass
        return
    st = r["status"]
    mins = r["elapsed"] / 60
    lines = [f"素材下载完成：成功 {r['ok']} 个文件，失败 {r['failed']} 个，用时约 {mins:.0f} 分钟。"]
    if r.get("downgraded"):
        lines.append("（下载过程中遇到 CDN 限流，已自动降低并发并等待重试）")
    if st["files_pending"]:
        lines.append(f"还剩 {st['files_pending']} 个文件"
                     f"（约 {st['bytes_remaining'] / 1024 / 1024:.0f}MB），再发 fgo下载资源 继续。")
    else:
        lines.append(f"热点素材已全部就绪（{st['files_total']} 个文件）。")
    lines.append(f"缓存 {prewarm_cached_mb()}MB。")
    for _ in range(2):
        try:
            await bot.send("\n".join(lines))
            return
        except Exception:
            pass


_TIP_SENT: set[str] = set()


def _maybe_tip_prewarm(bot, servant_id) -> None:
    """这骑素材还没预热过、且确实缺文件 → 补一句「下次慢就发 fgo下载资源」。"""
    sid = str(servant_id)
    try:
        if prewarm_done(sid) or not prewarm_missing(sid):
            return
    except Exception:
        return
    if sid in _TIP_SENT:          # 同一骑只提醒一次，免得刷屏
        return
    _TIP_SENT.add(sid)
    if len(_TIP_SENT) > 400:
        _TIP_SENT.clear()
    asyncio.create_task(bot.send(
        "（这骑的素材是临时下的，第一次会慢；想后面都快就发 fgo下载资源 后台预热）"))


_BOND_STATE: dict[str, dict] = {}
BOND_TTL = 600


def _bond_set(scope: str, model: dict) -> None:
    _BOND_STATE[scope] = {"ce_no": model["ce"]["ce_no"], "all": model["show_all"],
                          "page": model["page"], "cls": model.get("only_cls") or "",
                          "ts": time.time()}


async def _bond_send(bot, ev, ce_no: str, page: int = 0, show_all: bool = False,
                     only_cls=""):
    """出羁绊加成卡；ce_no 为空时按职阶反查。出不了图回落文字。"""
    scope = scope_of(ev)
    if image_on(ev):
        try:
            from .core.bond_card import get_bond_png, get_class_png

            if ce_no:
                got = await asyncio.wait_for(
                    get_bond_png(ce_no, page, show_all, quality_of(ev), only_cls),
                    timeout=45)
            else:
                got = await asyncio.wait_for(
                    get_class_png(only_cls, page, quality_of(ev)), timeout=60)
            if got:
                png, model = got
                _BOND_STATE[scope] = {"ce_no": "" if not ce_no else ce_no,
                                      "all": show_all, "page": model["page"],
                                      "cls": only_cls, "ts": time.time()}
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 羁绊加成卡渲染失败，降级文字：{e}")
    await _bond_text(bot, ev, ce_no, show_all, only_cls)


async def _bond_text(bot, ev, ce_no: str, show_all: bool = False, only_cls=""):
    from .core.bond_card import CLS_ORDER
    from .core.db import bond_bonus_by_class, bond_bonus_one, bond_bonus_servants

    want = {only_cls} if isinstance(only_cls, str) else set(only_cls or ())

    if not ce_no:                       # 按职阶反查
        rows = bond_bonus_by_class(only_cls)
        if not rows:
            return await bot.send("这个职阶没有可用的羁绊加成礼装")
        label = only_cls if isinstance(only_cls, str) else " / ".join(only_cls)
        out = [f"{label} 能用的羁绊加成礼装："]
        seen = set()
        for r in rows:
            if r["ce_no"] in seen:
                continue
            seen.add(r["ce_no"])
            names = [x["svt_name"] for x in rows if x["ce_no"] == r["ce_no"]]
            out.append(f"· No.{r['ce_no']} {r['ce_name']}　{r['cond']}　{r['mx']}"
                       f"　{len(names)} 名：{'、'.join(names[:8])}"
                       + (f" 等" if len(names) > 8 else ""))
        return await bot.send("\n".join(out))

    ce = bond_bonus_one(ce_no)
    if not ce:
        return await bot.send("没找到这张礼装")
    svts = bond_bonus_servants(ce_no)
    if want:
        svts = [r for r in svts if r["cls"] in want]
    if not show_all:
        svts = [r for r in svts if int(r["rarity"] or 0) >= 4]
    cond_txt = str(ce["cond"] or "")
    if cond_txt:
        try:
            from .core.db import svt_cond_form_label
            for r in svts:
                lab = svt_cond_form_label(r["svt_id"], cond_txt, str(r.get("name") or ""))
                if lab:
                    r["form_label"] = lab
        except Exception:
            pass
    head = (f"No.{ce['ce_no']}　{ce['name']}\n"
            f"条件：{ce['cond']}　加成：{ce['base']} → {ce['mx']}（满破）"
            f"　达标 {ce['total']} 名" + ("　·　日服限定" if ce["server"] == "日服" else ""))
    by: dict[str, list] = {}
    for r in svts:
        by.setdefault(r["cls"], []).append(r)
    parts = []
    for cls in sorted(by, key=lambda c: CLS_ORDER.index(c) if c in CLS_ORDER else 99):
        rows = by[cls]
        names = "、".join(
            f"{r['name']}{'*' if r['jp'] else ''}"
            + (f"（{r['form_label']}）" if r.get("form_label") else "")
            for r in rows[:5])
        more = f" 等 {len(rows)} 名" if len(rows) > 5 else ""
        parts.append(f"[{cls}] {names}{more}")
    await bot.send(head + "\n\n" + "\n".join(parts))


from .core.parsing import (  # noqa: E402  参数解析抽到 core/parsing.py，便于单测
    NORMAL7,
    alias_parse as _alias_parse,
    bond_ce_lookup as _bond_ce_lookup,
    bond_parse as _bond_parse,
)

async def _bond_rank_impl(bot: Bot, ev: Event, arg: str = ""):
    """按「能吃几张羁绊加成礼装」给从者排序；带职阶就是该职阶全量。"""
    from .core import bond_rank, bond_rank_card

    # 空 = 默认展示前 15 组；数字 = 户口数量；职阶/EX1/EX2 可加数量
    cls_key, count, top, err = bond_rank.parse_query(arg)
    if err:
        return await bot.send(err)

    model = bond_rank.rank_grouped(cls_key, top=top, count=count)
    if not model["groups"]:
        what = f"{model['cls_cn']} · " if model.get("cls_cn") else ""
        what += f"{count} 户口" if count is not None else "户口"
        return await bot.send(f"没有符合条件的从者（{what}）")

    if image_on(ev):
        png = await bond_rank_card.get_png(model, quality_of(ev))
        if png:
            return await bot.send(MessageSegment.image(png))

    jp_txt = f"（含日服 {model['jp_total']} 位）" if model.get("jp_total") else ""
    label = (f"{model['cls_cn']} · {count} 户口" if model.get("count") is not None
             and model.get("cls_cn") else
             (f"{count} 户口" if model.get("count") is not None else
              (model["cls_cn"] or "户口最多")))
    lines = [f"【羁绊户口】{label}"
             f"　{model['total_groups']} 种组合 / {model['total_svts']} 位{jp_txt}"]
    for g in model["groups"]:
        ces = "、".join(c["name"] for c in g["ces"][:5])
        who = "、".join(
            s["name"] + (f"（{s['form_label']}）" if s.get("form_label") else "")
            + ("（日服）" if s.get("jp") else "")
            for s in g["svts"][:8])
        lines.append(f"{g['count']} 户口　{ces}\n　　{len(g['svts'])} 位：{who}")
    await bot.send("\n".join(lines))


@sv.on_command(("羁绊户口", "户口"), block=True)
async def fgo_bond_rank_cmd(bot: Bot, ev: Event):
    """羁绊户口：按「能吃几张羁绊加成礼装」分组（新名字；旧的 fgo从者羁绊户口 仍走 从者 路由）。"""
    if _rate_limited(bot, ev):
        return
    await _bond_rank_impl(bot, ev, (ev.text or "").strip())


@sv.on_command(("羁绊加成", "羁绊加成礼装"), block=True)
async def fgo_bond_bonus(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from .core.db import (bond_bonus_for_svt, bond_bonus_list, bond_bonus_one,
                          bond_bonus_servants, find_servants)

    scope = scope_of(ev)
    arg = (ev.text or "").strip()

    # 翻页
    if arg in ("下一页", "下页", "next"):
        st = _BOND_STATE.get(scope)
        if not st or time.time() - st["ts"] > BOND_TTL:
            return await bot.send("先查一张礼装吧：fgo羁绊加成 献给幸福的新娘")
        st["ts"] = time.time()
        return await _bond_send(bot, ev, st["ce_no"], st["page"] + 1,
                                st.get("all", False), st.get("cls", ""))

    name, cls, show_all = _bond_parse(arg)

    # 无参数：列出全部限定条件礼装
    if not name and not cls:
        rows = bond_bonus_list()
        if not rows:
            return await bot.send("羁绊加成礼装数据还没同步（跑 tools/sync_bond_bonus.py）")
        lines = ["羁绊加成礼装（按从者特性生效，满破 +20%）："]
        for r in rows:
            tag = "（日服）" if r["server"] == "日服" else ""
            lines.append(f"· No.{r['ce_no']}　{r['name']}　{r['cond']}　{r['total']} 名{tag}")
        lines.append("查详情：fgo羁绊加成 献给幸福的新娘 剑")
        lines.append("按职阶反查（戴冠战用）：fgo羁绊加成 术")
        lines.append("特殊职阶：fgo羁绊加成 献给幸福的新娘 ex")
        return await bot.send("\n".join(lines))

    # ① 只给职阶：反查这个职阶下所有生效的羁绊加成礼装
    if not name and cls:
        return await _bond_send(bot, ev, "", 0, True, cls)

    # ② 礼装 → 达标从者（默认常规七骑 + 5★/4★，ex 看特殊职阶）
    ce = _bond_ce_lookup(name, scope)
    if ce:
        return await _bond_send(bot, ev, ce["ce_no"], 0,
                                show_all or bool(cls), cls or NORMAL7)

    # ② 从者 → 能吃到哪些
    svts = find_servants(name or arg)
    exact = [r for r in svts if str(r["name"]) == (name or arg)]
    if exact:
        svts = exact
    if svts:
        names = {r["name"] for r in svts}
        if len(names) > 1:
            lines = [f"「{name or arg}」命中 {len(names)} 位从者，写全名再试："]
            lines += [f"· {r['name']}　{CLASS_CN.get(str(r['servant_class']).lower(), '')}"
                      f" {r['rarity']}★" for r in svts[:8]]
            return await bot.send("\n".join(lines))
        row = svts[0]
        ces = bond_bonus_for_svt(row["id"])
        if not ces:
            return await bot.send(f"「{row['name']}」吃不到限定条件型羁绊加成礼装")
        lines = [f"{row['name']} 能吃到："]
        for c in ces:
            lines.append(f"· No.{c['ce_no']}　{c['name']}　{c['cond']}　{c['mx']}")
        lines.append("（指条件限定礼装；无条件的通用礼装对谁都生效）")
        return await bot.send("\n".join(lines))

    return await bot.send(
        f"没找到「{name or arg}」。\n"
        "用法：fgo羁绊加成 献给幸福的新娘　/　加职阶 fgo羁绊加成 献给幸福的新娘 剑\n"
        "　　　加「全部」看三星以下：fgo羁绊加成 献给幸福的新娘 全部")


@sv.on_command(("羁绊礼装从者", "羁绊礼装"), block=True)
async def fgo_bond_ce(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from .core.db import bond_ce_of, bond_ce_owner, find_ce, find_servants

    arg = (ev.text or "").strip()
    if not arg:
        return await bot.send(
            "用法：fgo羁绊礼装从者 <礼装名或从者名>\n"
            "· 查礼装 → 归属从者：fgo羁绊礼装从者 星之王冠\n"
            "· 查从者 → 羁绊礼装：fgo羁绊礼装从者 阿尔托莉雅")

    # ① 先当从者：列他的羁绊礼装（同名不同职阶按职阶/编号区分）
    svts = find_servants(arg)
    exact = [r for r in svts if str(r["name"]) == arg]   # 名字完全一致就先只用这几条
    if exact:
        svts = exact
    if svts:
        names = {r["name"] for r in svts}
        if len(names) > 1:
            lines = [f"「{arg}」命中 {len(names)} 位从者，写全名或加职阶再试："]
            for r in svts[:8]:
                lines.append(f"· {r['name']}　{CLASS_CN.get(str(r['servant_class']).lower(), '')}"
                             f" {r['rarity']}★")
            return await bot.send("\n".join(lines))
        row = svts[0]
        ces = bond_ce_of(row["id"])
        if not ces:
            return await bot.send(f"「{row['name']}」还没有羁绊礼装（羁绊礼装随羁绊等级开放）")
        lines = [f"{row['name']} 的羁绊礼装："]
        for c in ces:
            lines.append(f"· No.{c['ce_id']}　{c['name']}")
        lines.append(f"想看效果直接发 fgo{ces[0]['name']}")
        return await bot.send("\n".join(lines))

    # ② 再当礼装：查归属从者
    ce = find_ce(arg)
    owner = bond_ce_owner(ce["id"]) if ce else ""
    if owner:
        rows = [r for r in find_servants(owner) if str(r["id"]) == owner] or find_servants(owner)
        name = rows[0]["name"] if rows else f"svtId {owner}"
        cls = CLASS_CN.get(str(rows[0]["servant_class"]).lower(), "") if rows else ""
        return await bot.send(
            f"「{ce['name']}」是 {name}{('（' + cls + '）') if cls else ''} 的羁绊礼装")
    if ce:
        return await bot.send(f"「{ce['name']}」不是羁绊礼装，没有归属从者")
    return await bot.send(f"没找到「{arg}」对应的从者或礼装")


_CLS_FULL = {
    "saber": "剑士", "archer": "弓兵", "lancer": "枪兵", "rider": "骑兵",
    "caster": "魔术师", "assassin": "暗杀者", "berserker": "狂战士",
    "shielder": "盾兵", "ruler": "裁定者", "avenger": "复仇者",
    "alterego": "他人格", "mooncancer": "月之癌", "foreigner": "降临者",
    "pretender": "伪装者", "beast": "兽",
}
_CLS_ORDER = ["saber", "archer", "lancer", "rider", "caster", "assassin",
              "berserker", "shielder", "ruler", "avenger", "alterego",
              "mooncancer", "foreigner", "pretender", "beast"]


@sv.on_command(("待强化", "强化列表", "强化待办"), block=True)
async def fgo_strengthen_list(bot: Bot, ev: Event):
    """日服已开强化本、国服还没开的从者列表（数据来自 fgo-wiki 契约）。"""
    if _rate_limited(bot, ev):
        return
    if image_on(ev):
        try:
            from .core import strengthen_card

            model = strengthen_card.build()
            if model.get("total"):
                png = await strengthen_card.get_strengthen_png(model, quality_of(ev))
                if png:
                    return await bot.send(MessageSegment.image(png))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[FGOUID] 待强化卡渲染失败，降级文字：{e}")
    from .core.db import _conn

    con = _conn()
    try:
        rows = con.execute(
            "SELECT svt_name_cn, cls, rarity FROM svt_strengthening GROUP BY svt_id"
        ).fetchall()
    finally:
        con.close()
    if not rows:
        return await bot.send("目前没有「日服已强化、国服未开」的从者。")
    by_cls: dict[str, list[tuple[str, int]]] = {}
    for name, cls, rarity in rows:
        by_cls.setdefault(str(cls or ""), []).append((str(name or ""), int(rarity or 0)))
    lines = [f"【待强化】共 {len(rows)} 位（日服已开强化，国服尚未实装）", ""]
    for cls in _CLS_ORDER:
        items = by_cls.get(cls) or []
        if not items:
            continue
        items.sort(key=lambda x: -x[1])
        lines.append(f"· {_CLS_FULL.get(cls, cls)}（{len(items)}）："
                     + "、".join(n for n, _ in items))
    lines += ["", "查细则：fgo强化 <从者名/别名>（如 fgo强化 特斯拉）"]
    await bot.send("\n".join(lines))


@sv.on_command(("强化", "强化详情"), block=True)
async def fgo_strengthen_detail(bot: Bot, ev: Event):
    """某个从者的待强化细则：技能/宝具、国服当前效果、日服强化后效果、强化本。"""
    if _rate_limited(bot, ev):
        return
    q, _region = _split_region((ev.text or "").strip())
    if not q:
        return await bot.send("用法：fgo强化 <从者名/别名>，例如 fgo强化 特斯拉")
    rows = find_servants(q)
    if not rows:
        return await bot.send(f"未找到从者：{q}")
    if len(rows) > 1:
        # 同名多职阶时，只要其中一位有待强化就直接用它，免去报职阶
        from .core.db import _conn as _c0

        con0 = _c0()
        try:
            hit = [str(r["id"]) for r in rows if con0.execute(
                "SELECT 1 FROM svt_strengthening WHERE svt_id = ? LIMIT 1",
                (str(r["id"]),)).fetchone()]
        finally:
            con0.close()
        if len(hit) == 1:
            rows = [r for r in rows if str(r["id"]) == hit[0]]
        else:
            shown = parse_servant_query(q)[0] or q
            return await bot.send(candidate_text(rows, shown))
    sid = str(rows[0]["id"])
    from .core.db import _conn

    con = _conn()
    try:
        ent = con.execute(
            "SELECT svt_name_cn, svt_name_jp, cls, rarity FROM svt_strengthening"
            " WHERE svt_id = ? LIMIT 1", (sid,)).fetchone()
        items = con.execute(
            "SELECT kind, num, name_cn, name_jp, quest_id, detail_cn, detail_jp,"
            " quest_name, opened_date FROM svt_strengthening WHERE svt_id = ?"
            " ORDER BY kind, num", (sid,)).fetchall()
        qnames = {}
        if items:
            qids = [int(i[4]) for i in items if int(i[4] or 0)]
            if qids:
                for r in con.execute(
                        "SELECT id, name FROM quest_names WHERE id IN (%s)"
                        % ",".join("?" * len(qids)), qids):
                    qnames[int(r[0])] = str(r[1] or "")
    finally:
        con.close()
    if not items:
        return await bot.send(f"{rows[0].get('name') or q} 目前没有待强化（或国服已实装强化）。")
    name = ent[0] if ent else (rows[0].get("name") or q)
    lines = [f"【{name}】待强化 {len(items)} 项（日服已开、国服未开）"]
    for kind, num, ncn, njp, qid, dcn, djp, qname, qdate in items:
        label = "技能" if str(kind) == "skill" else "宝具"
        qid = int(qid or 0)
        qn = qname or qnames.get(qid)
        when = f"（{qdate} 开放）" if qdate else ""
        lines.append("")
        lines.append(f"· {label}{num}：{ncn} → {njp or ncn}")
        lines.append(f"  强化本：{qn or (f'#{qid}' if qid else '未知')}{when}")
        if dcn:
            lines.append(f"  国服：{dcn}")
        if djp:
            lines.append(f"  日服：{djp}")
    lines += ["", f"看日服卡：fgo{rows[0]['name'] or q} 日"]
    await bot.send("\n".join(lines))


@sv.on_command(("问题", "反馈", "bug"), block=True)
async def fgo_feedback(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from .core import feedback

    arg = (ev.text or "").strip()
    if arg.startswith(("列表", "list")):
        return await _feedback_list(bot, ev)
    module, text = feedback.parse(arg)

    # 只发 fgo问题：给格式说明
    if not text:
        if module and module != "其他":
            return await bot.send(
                f"收到模块「{module}」，但还没写问题描述。\n"
                f"补一句就行：fgo问题 {module} <你遇到的情况>")
        return await bot.send(feedback.format_prompt())

    if len(text) < 4:
        return await bot.send("描述太短了，多写几个字我才能定位问题：\n"
                              f"fgo问题 {module} <发生了什么 / 你发的什么指令>")

    no = feedback.add(ev, module, text)
    await bot.send(
        f"已记录 #{no}：模块「{module}」\n"
        f"{text[:120]}{'…' if len(text) > 120 else ''}\n"
        "修好会在群里说。补充信息直接再发一条 fgo问题 就行")


async def _feedback_list(bot: Bot, ev: Event):
    from .core import feedback

    if not feedback.is_admin(ev.user_id):
        return await bot.send("只有管理员能看反馈列表")
    rows = feedback.recent(20)
    if not rows:
        return await bot.send("还没有收到反馈")
    lines = [f"最近 {len(rows)} 条反馈（共 {feedback.count()} 条）："]
    for r in rows:
        t = time.strftime("%m-%d %H:%M", time.localtime(int(r.get("ts") or 0)))
        lines.append(f"#{r.get('no')} {t} [{r.get('module')}] {str(r.get('text'))[:60]}")
    lines.append("原始记录：data/FGOUID/feedback.jsonl")
    await bot.send("\n".join(lines))


@sv.on_command(("问题列表", "反馈列表"), block=True)
async def fgo_feedback_list(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    await _feedback_list(bot, ev)


async def fgo_set_rate(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    arg = (ev.text or "").strip()
    if not arg.isdigit():
        cur = all_of(scope_of(ev)).get("rate", 12)
        return await bot.send(
            f"当前限频：{cur} 次/分钟（0 = 不限）\n"
            "用法：fgo设置 限频 <次数>，例如 fgo设置 限频 20 / fgo设置 限频 0")
    n = max(0, min(int(arg), 120))
    put(scope_of(ev), "rate", n)
    if n == 0:
        return await bot.send("已关闭限频（本群/私聊不限次数）✅")
    await bot.send(f"已限制为每分钟 {n} 次 ✅（超了会回一句「慢点」）")


@sv.on_command("下载资源", block=True)
async def fgo_prewarm(bot: Bot, ev: Event):
    """按热点优先级在后台连续下载素材（仅管理员），完成后汇报。"""
    if _rate_limited(bot, ev):
        return
    if not is_admin(ev):
        return await bot.send("仅管理员可触发素材下载（GsCore masters）。")
    global _PREWARM_TASK
    arg = (ev.text or "").strip()
    full = arg in ("全部", "all")
    tiers = (0, 1, 2, 3, 4) if full else (0, 1, 2)
    budget = 180 * 60 if full else 90 * 60
    if arg.isdigit():                      # 自定义时间预算（分钟）
        budget = max(1, min(int(arg), 240)) * 60
    st = prewarm_status(tiers)
    if st["files_pending"] <= 0:
        return await bot.send(f"热点素材已经全部下完了（{st['files_total']} 个文件）。")
    if _PREWARM_TASK and not _PREWARM_TASK.done():
        return await bot.send(f"后台下载进行中：{st['files_done']}/{st['files_total']}，"
                              "完成后会汇报。")
    est = prewarm_estimate(st["bytes_remaining"], st["bps"])
    _PREWARM_TASK = asyncio.create_task(_prewarm_job(bot, tiers, budget))
    _bg_tasks.add(_PREWARM_TASK)
    _PREWARM_TASK.add_done_callback(_bg_tasks.discard)
    mb = st["bytes_remaining"] / 1024 / 1024
    scope = "全部素材" if full else "热点素材（头像 → 五星全部立绘 → 技能图标）"
    await bot.send(f"开始后台下载{scope}：{st['files_pending']} 个文件 / 约 {mb:.0f}MB，"
                   f"图片数据量大，预计约 {est} 分钟。\n下载完成后汇报结果。")


# 启动时静默预热接下来几期的卡池横幅：首图慢主要慢在下这 150KB/张的图
async def _startup_prewarm() -> None:
    try:
        await prewarm_banners(12)
    except Exception as e:
        logger.debug(f"[FGOUID] 卡池横幅预热跳过：{e}")


try:
    from gsuid_core.server import on_core_start

    @on_core_start(priority=30)
    async def _fgouid_core_start() -> None:
        asyncio.create_task(_startup_prewarm())
        _register_jobs()
except Exception as e:  # 老版本 core 没有这个钩子就跳过
    logger.debug(f"[FGOUID] on_core_start 不可用：{e}")


# ---------------------------------------------------------------- 别名 / 统一检索
TYPE_WORDS = {
    "从者": "servant", "servant": "servant",
    "礼装": "ce", "ce": "ce", "概念礼装": "ce",
    "御主衣服": "mystic", "mystic": "mystic", "魔术礼装": "mystic", "衣服": "mystic",
}

# 「fgo<词>」这种裸查询要避开的内置指令，否则会跟专门的命令抢
KNOWN_SUBCOMMANDS = (
    "确认", "继续", "登录确认", "登出", "解绑", "刷新", "增量", "登陆", "登陆确认",
    "从者", "礼装", "活动", "卡池", "御主衣服", "素材", "刷素材", "测试", "帮助", "导入", "导入帮助",
    "导入教程", "导入说明", "今日老婆", "老婆",
    "每日一抽", "一抽", "抽卡", "图鉴", "下载资源", "设置", "别名", "羁绊", "立绘",
    "特性", "特攻",
    "最近抽卡记录", "最近召唤记录", "抽卡明细", "召唤明细",
    "年抽卡记录", "年度抽卡记录", "当年抽卡记录",
    "我的羁绊", "羁绊户口", "我的从者", "我的百级从者", "我的硬币", "我的图鉴",
)


def _entity_rows(etype: str, rows) -> str:
    """跨类型/多候选时列候选。"""
    lines = []
    for etype_one, rows_one in rows:
        for r in rows_one[:5]:
            lines.append(f"· {searcher.describe_hit(etype_one, r)} → {searcher.hint_for(etype_one, r)}")
        if len(rows_one) > 5:
            lines.append(f"  （{searcher.TYPE_CN.get(etype_one, etype_one)}还有 {len(rows_one) - 5} 条，加关键词再查）")
    return "\n".join(lines)


async def _reply_matches(bot: Bot, ev: Event, query: str, matches,
                         set_no: int = 1, region: str | None = None) -> None:
    if len(matches) == 1:
        etype, rows = matches[0]
        if etype == "servant":
            if len(rows) > 1:
                shown = parse_servant_query(query)[0] or query
                return await bot.send(candidate_text(rows, shown))
            return await send_servant_card(bot, ev, rows[0], set_no=set_no, region=region)
        if etype == "ce":
            if len(rows) > 1:
                lines = [f"「{query}」有 {len(rows)} 张礼装："]
                lines += [f"· {searcher.describe_hit('ce', r)} → {searcher.hint_for('ce', r)}" for r in rows[:8]]
                return await bot.send("\n".join(lines))
            return await send_ce_card(bot, ev, rows[0])
        if len(rows) > 1:
            lines = [f"「{query}」有 {len(rows)} 件御主衣服："]
            lines += [f"· {searcher.describe_hit('mystic', r)} → {searcher.hint_for('mystic', r)}" for r in rows[:8]]
            return await bot.send("\n".join(lines))
        return await send_mystic_card(bot, ev, rows[0])

    total = sum(len(r) for _, r in matches)
    types = "、".join(searcher.TYPE_CN.get(t, t) for t, _ in matches)
    head = f"「{query}」匹配到 {total} 条（{types}），用指令收窄："
    await bot.send(head + "\n" + _entity_rows("", matches))


async def _alias_query(bot: Bot, ev: Event, name: str):
    """某个条目有哪些叫法（卡片）。别名库全机器人共用。"""
    from .core import alias_card
    from .core import aliases as alias_store

    name = (name or "").strip(" 　·・,，。")
    if not name:
        return await bot.send("用法：fgo<名称>别名，比如 fgoC呆别名 / fgo奥伯龙别名")
    # 别名查询只认名称/别名，不查图鉴编号（fgo别名 215 按别名找两仪式）
    matches = searcher.resolve(name, scope_of(ev), allow_cno=False)
    if not matches:
        return await bot.send(
            f"没找到「{name}」\n"
            "· 先确认名字对不对：fgo从者 <名称>\n"
            "· 加别名：fgo别名 添加 <名称> <叫法>")
    total = sum(len(rows) for _, rows in matches)
    if total > 1:
        lines = [f"「{name}」有 {total} 个候选，写清楚一点再看别名："]
        lines += [f"· {searcher.describe_hit(t, r)}" for t, rows in matches for r in rows[:5]]
        return await bot.send("\n".join(lines))

    etype, rows = matches[0]
    row = rows[0]
    items = alias_store.for_target(etype, row["id"])
    model = alias_card.model_for(etype, row, items)

    if image_on(ev):
        png = await alias_card.get_alias_png(model, quality_of(ev))
        if png:
            return await bot.send(MessageSegment.image(png))
    builtin = model.get("builtin") or []
    if not items and not builtin:
        return await bot.send(
            f"「{model['name']}」还没有叫法。\n"
            f"给它起一个：fgo别名 添加 {model['name']} <叫法>")
    lines = [f"「{model['name']}」的叫法："]
    if builtin:
        lines.append("内置　" + "、".join(builtin))
    if items:
        lines.append("大家加的　" + "、".join(str(i.get("alias") or "") for i in items))
    await bot.send("\n".join(lines))


@sv.on_prefix("", block=False)
async def fgo_any(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    """fgo<任意词>：从者（含用户别名）/ 礼装 / 御主衣服 统一检索。

    内置指令（fgo从者、fgo活动…）有各自的 handler，这里遇到就跳过，
    避免同一条消息被回两遍。
    """
    text = (ev.text or "").strip()
    if not text:
        return
    # 抽卡记录的各种词序（fgo抽卡全部记录 / fgo记录抽卡…）统一走记录卡
    if ("抽卡" in text or "召唤" in text) and "记录" in text:
        if "全部" in text:
            return await _send_summon_card(bot, ev, mode="all")
        m_year = re.search(r"(20\d{2})", text)
        if m_year:
            return await _send_summon_card(bot, ev, mode="year", year=int(m_year.group(1)))
        if "最近" not in text and "年" in text:
            return await _send_summon_card(bot, ev, mode="year")
        return await _send_recent_card(bot, ev)
    if text == "特性索引":
        return await bot.send(
            "旧指令已废弃，请用：fgo特性 / fgo从者特性 <特性> / fgo<特性>特性从者；"
            "fgo特攻 / fgo从者特攻 <类别> / fgo从者特攻对象 <从者> [类别]")
    if text.startswith(KNOWN_SUBCOMMANDS):
        return
    # 末尾数字 = 第几套技能/宝具（fgo所长 2）；只有从者卡用得到
    set_no = 1
    m_set = re.search(r"\s(\d{1,2})$", text)
    if m_set:
        set_no = max(1, min(int(m_set.group(1)), 9))
        text = text[:m_set.start()].strip()
    # 末尾「日 / 国」= 本次查询用日服/国服数据（fgo摩根 日）
    text, region = _split_region(text)
    # 去掉可能残留的空格/标点
    query = text.strip(" 　·・,，。")
    if not query:
        return
    # 特性反查：fgo<特性>特性从者（固定指令已在上面跳过）
    from .core import trait

    trait_req = trait.parse_query(query)
    if trait_req is not None:
        trait_arg, cls_key, cls_label = trait_req
        return await _send_trait_members_arg(bot, ev, trait_arg, cls_key, cls_label)
    # 旧自由查询写法只给迁移提示，不再出图
    if query.endswith("特攻对象"):
        return await bot.send("旧指令已废弃，请用：fgo从者特攻对象 <从者>")
    if query.endswith("从者"):
        return await bot.send(
            "旧指令已废弃，请用：fgo从者特性 <特性> 或 fgo<特性>特性从者")
    # fgoC呆别名 / fgo奥伯龙别名：查这个条目在机器人里的全部叫法
    if query.endswith("别名") and len(query) > 2:
        return await _alias_query(bot, ev, query[:-2])
    # fgo蓝呆技能 / fgo蓝呆宝具 / fgo蓝呆追加技能：简略式只认名称/别名
    detail_mode = ""
    for token, mode in servant_detail.DETAIL_MODES:
        if query.endswith(token) and len(query) > len(token):
            base = query[:-len(token)].strip(" 　·・,，。")
            if base:
                query, detail_mode = base, mode
                break
    art_mode = False
    if query.endswith("立绘") and len(query) > 2:
        base = query[:-2].strip(" 　·・,，。")
        if base:
            query, art_mode = base, True
    # 「名字 + 职阶」也认（fgo玉藻前 术）：拆出职阶后按职阶过滤
    cls_filter = ""
    m_cls = re.search(r"\s+([^\s]{1,4})$", query)
    if m_cls:
        # parse_servant_query 返回 (名字, 职阶, 星级)；把末尾的职阶词提到前面再解析
        _nm, _cls, _star = parse_servant_query(
            f"{m_cls.group(1)} {query[:m_cls.start()]}")
        if _cls and _nm:
            cls_filter, query = _cls, _nm
    scope = scope_of(ev)
    # 自由查询 fgo<词>：只认名称/别名，数字不当图鉴编号（fgo215 不查 No.215）
    matches = searcher.resolve(query, scope, allow_cno=False)
    # 「名字 + 职阶」的职阶过滤要在别名捷径之前做，否则 fgo玉藻前 术
    # 会被别名捷径直接放行成两条候选
    if cls_filter:
        matches = [(et, [r for r in rows
                         if str(r["servant_class"]).lower() == cls_filter]
                    if et == "servant" else rows)
                   for et, rows in matches]
        matches = [(et, rows) for et, rows in matches if rows]
    if detail_mode:
        matches = [(et, rows) for et, rows in matches if et == "servant"]
        if not matches:
            return
        rows = matches[0][1]
        if len(rows) > 1:
            return await bot.send(candidate_text(rows, parse_servant_query(query)[0] or query))
        return await _send_servant_detail(bot, ev, rows[0], detail_mode, set_no, region)
    if art_mode:
        matches = [(et, rows) for et, rows in matches if et == "servant"]
        if not matches:
            return
        rows = matches[0][1]
        if len(rows) > 1:
            return await bot.send(candidate_text(rows, parse_servant_query(query)[0] or query))
        return await _send_servant_art(bot, ev, rows[0], region)
    # 别名命中（「C呆」→ 阿尔托莉雅·卡斯特、「黑杯」→ 黑之圣杯）直接放行，
    # 自定义别名和内置别名表都算
    from .core.db import alias_targets

    if alias_store.find(scope, query) or alias_targets(query):
        # 套号要一起带过去，否则 fgo玛修 2 / fgo托勒密 2 永远出第 1 套
        return await _reply_matches(bot, ev, query, matches, set_no=set_no,
                                    region=region)
    # 只认「名称完全一致」或「名称以它开头」：包含匹配（%q%）会让
    # 「fgo你抽到摩根了吗」这种闲聊也命中，不符合「不匹配不响应」
    filtered = []
    for etype, rows in matches:
        if cls_filter and etype == "servant":
            rows = [r for r in rows
                    if str(r["servant_class"]).lower() == cls_filter]
        keep = [r for r in rows
                if (searcher.entity_name(etype, r) or "") in (query,)
                or (searcher.entity_name(etype, r) or "").startswith(query)]
        if keep:
            filtered.append((etype, keep))
    if not filtered:
        logger.debug(f"[FGOUID] 自由检索未命中，静默跳过：{query!r}")
        return
    await _reply_matches(bot, ev, query, filtered, set_no=set_no, region=region)


@sv.on_command("别名", block=True)
async def fgo_alias(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from .core.db import alias_targets, alias_total, entity_name_exists

    scope = scope_of(ev)
    action, rest = _alias_parse(ev.text or "")

    if action == "list":
        custom = alias_store.list_of(scope)
        head = (f"叫法库：内置 {alias_total():,} 条（玩家约定俗成的），"
                f"大家又加了 {len(custom)} 条")
        tip = ("· 查某个从者有哪些叫法：fgo别名 奥伯龙　（或 fgo奥伯龙别名）\n"
               "· 加叫法：fgo别名 添加 <名称> <叫法>\n"
               "· 删叫法：fgo别名 删除 <叫法>")
        return await bot.send(head + "\n" + tip + "\n\n" + alias_store.describe(custom))

    if action == "query":
        return await _alias_query(bot, ev, rest)

    if action == "del":
        alias = rest.strip()
        if not alias:
            return await bot.send("用法：fgo别名 删除 <叫法>")
        removed = alias_store.remove(scope, alias)
        if removed:
            return await bot.send(f"已删除别名「{removed['alias']}」")
        if alias_targets(alias):
            return await bot.send(
                f"「{alias}」是内置叫法（玩家约定俗成的），删不掉——"
                "删了大家对它就查不到了")
        return await bot.send(f"没找到别名「{alias}」")

    # ---- 添加 ----
    tokens = rest.split()
    if len(tokens) < 2:
        return await bot.send(
            "用法：fgo别名 添加 <名称> <叫法>\n"
            "例：fgo别名 添加 蓝呆 棉被王\n"
            "（名称可以是全名，也可以用它已有的叫法）")
    etype = None
    if tokens[0] in TYPE_WORDS and len(tokens) >= 3:
        etype = TYPE_WORDS[tokens[0]]
        tokens = tokens[1:]
    alias = tokens[-1]
    target = " ".join(tokens[:-1]).strip()

    matches = searcher.resolve(target, scope, allow_cno=False)
    if etype:
        matches = [(t, rows) for t, rows in matches if t == etype]
    if not matches:
        return await bot.send(f"没找到「{target}」，先在前面加上类型试试（从者/礼装/御主衣服）")
    total = sum(len(rows) for _, rows in matches)
    if total > 1:
        lines = [f"「{target}」有 {total} 个候选，请写清楚是哪一个（可在前面加类型）："]
        lines += [f"· {searcher.describe_hit(t, r)}" for t, rows in matches for r in rows[:5]]
        return await bot.send("\n".join(lines))

    etype_one, rows_one = matches[0]
    row = rows_one[0]
    name = searcher.entity_name(etype_one, row)
    eid = str(row["id"])

    # 内置叫法优先：已经指向同一条目的，不用重复加；指向别人才算冲突。
    # 同一从者在库里可能有多个 id（100100 / 900900 都叫阿尔托莉雅），按名字判等。
    def _same_target(other_t: str, other_i: str) -> bool:
        if other_t != etype_one:
            return False
        if str(other_i) == eid:
            return True
        try:
            from .core.db import load_entity

            a = load_entity(etype_one, eid)
            b = load_entity(etype_one, str(other_i))
            return bool(a and b and a.get("name") and a.get("name") == b.get("name"))
        except Exception:
            return False

    if entity_name_exists(alias):
        return await bot.send(f"「{alias}」是正式名，不能作为别名；直接发这个名字即可")

    builtin = alias_targets(alias)
    if builtin:
        if any(_same_target(t, i) for t, i in builtin):
            return await bot.send(
                f"「{alias}」本来就是{searcher.TYPE_CN[etype_one]}「{name}」的内置叫法，"
                "直接发就行")
        return await bot.send(
            f"「{alias}」已经被内置别名表指向别的条目了，换一个叫法吧")

    status = alias_store.add(scope, alias, etype_one, eid, name, by=ev.user_id)
    if status == "reserved":
        return await bot.send(f"「{alias}」是内置指令词，换一个吧")
    if status == "bad":
        return await bot.send("别名不能为空，且不超过 20 个字")
    if status == "exists":
        return await bot.send(f"「{alias}」已经指向 {searcher.TYPE_CN[etype_one]}「{name}」了")
    if status == "conflict":
        return await bot.send(
            f"「{alias}」已经被别的条目占用了，先发「fgo别名 删除 {alias}」再添加")
    return await bot.send(
        f"已记住：「{alias}」= {searcher.TYPE_CN[etype_one]}「{name}」✅\n"
        f"以后直接发 fgo{alias} 就行（全机器人共用，谁加的大家都能用）")


# ---------------------------------------------------------------- 官网公告 / 日历
NOTICE_TASK = "FGO维护公告"
NOTICE_HOURS = range(8, 23)          # 白天 8-23 点之间每小时扫一次
HIST_TIDY_HOUR = 4                   # 每天 4 点整理详细抽卡记录
_SYNCING_UIDS: set[str] = set()      # 正在同步的用户：整理任务跳过，避免并发覆盖


async def _notice_push_once() -> int:
    """扫一次官网：入库 + 推未发过的维护公告。返回推送条数。"""
    try:
        from gsuid_core.subscribe import gs_subscribe
    except Exception as e:
        logger.warning(f"[FGOUID] 公告订阅不可用：{e}")
        return 0

    subs = await gs_subscribe.get_subscribe(NOTICE_TASK)
    if not subs:
        return 0

    res = await asyncio.to_thread(news_mod.sync, 3)
    pending = news_mod.pending_maintenance()
    if not pending:
        return 0

    sent = 0
    delivered: list[str] = []
    for item in pending:
        when = item.get("start_at") or (item.get("ctime") or "")[:10]
        png = None
        try:
            from .core.news_card import get_news_png

            png = await asyncio.wait_for(get_news_png(item, "std"), timeout=25)
        except Exception as e:
            logger.warning(f"[FGOUID] 公告卡渲染失败，改发文字：{e}")
        caption = f"【FGO 维护公告】{item['title']}" + (f"\n维护日：{when}" if when else "")
        ok = False
        for sub in subs:
            try:
                if png:                       # 正常只发图，文字说明没人看
                    ret = await sub.send(MessageSegment.image(png))
                else:                         # 出图失败才退化成一句话
                    ret = await sub.send(caption)
                if ret == -1:                    # 机器人不在线，Subscribe.send 返回 -1
                    logger.warning(f"[FGOUID] 推送失败：bot {sub.bot_id} 未连接（组 {sub.group_id}）")
                    continue
                sent += 1
                ok = True
            except Exception as e:
                logger.warning(f"[FGOUID] 公告推送失败：{e}")
        if ok:
            delivered.append(item["id"])
        else:
            logger.warning(f"[FGOUID] 公告「{item['title'][:20]}」未送达任何订阅，下个小时重试")

    news_mod.mark_pushed(delivered)
    logger.info(f"[FGOUID] 维护公告已推送 {len(pending)} 条 → {len(subs)} 个订阅")
    return sent


def _register_jobs() -> None:
    """用 Core 的 APScheduler 注册定时任务（比手写 while+sleep 更稳，可在控制台看到）。"""
    try:
        from gsuid_core.aps import scheduler
    except Exception as e:  # 老版本 core 没有 aps 就用退路
        logger.warning(f"[FGOUID] APScheduler 不可用，定时任务未注册：{e}")
        return

    hours = ",".join(str(h) for h in NOTICE_HOURS)
    try:
        scheduler.add_job(
            _notice_tick, "cron", hour=hours, minute=0,
            id="FGOUID_notice", replace_existing=True,
            max_instances=1, coalesce=True, misfire_grace_time=300,
        )
        logger.info(f"[FGOUID] 已注册定时任务：公告检查（{hours} 点整点）")
    except Exception as e:
        logger.warning(f"[FGOUID] 公告任务注册失败：{e}")

    if hist_on():
        try:
            scheduler.add_job(
                _tidy_all_hist, "cron", hour=HIST_TIDY_HOUR, minute=0,
                id="FGOUID_hist_tidy", replace_existing=True,
                max_instances=1, coalesce=True, misfire_grace_time=1800,
            )
            logger.info(f"[FGOUID] 已注册定时任务：抽卡记录整理（每天 {HIST_TIDY_HOUR} 点）")
        except Exception as e:
            logger.warning(f"[FGOUID] 整理任务注册失败：{e}")
    else:
        logger.info("[FGOUID] 抽卡记录保留已关闭，不注册整理任务")


async def _tidy_all_hist() -> None:
    """整理所有用户的详细抽卡记录（去重、清理过期、更新起止时间、裁年度快照）。"""
    from .core import hist_store, userprofile

    try:
        total = 0
        for item in userprofile.list_all():
            account = item.get("account") or item["uid"]
            if account in _SYNCING_UIDS:
                logger.info(f"[FGOUID] 抽卡记录整理跳过 {account}：正在同步")
                continue
            meta = userprofile.load_meta(account) or {}
            sync = meta.get("sync") or {}
            hist = sync.get("hist") or {}
            if not hist:
                continue
            full = {pid: rows for pid, rows in hist.items()}
            out, info = hist_store.tidy(full)
            sync["hist"] = out
            # 裁剪后卡行可能变少：把完整性基线重设到裁剪后的状态，避免误报缺口
            base = dict(sync.get("hist_base") or {})
            nums_now = sync.get("nums") or {}
            for pid, rows in out.items():
                b = base.get(pid)
                if b and hist_store.pool_cards(rows) < int(b.get("cards") or 0):
                    base[pid] = {"num": int(nums_now.get(pid) or 0),
                                 "cards": hist_store.pool_cards(rows)}
            base = {k: v for k, v in base.items() if k in out or k in nums_now}
            sync["hist_base"] = base
            sync.pop("hist_range", None)
            sync["hist_range"] = {"start": info["start"], "end": info["end"],
                                  "pools": info["pools"], "rows": info["rows"],
                                  "incomplete": bool(sync.get("hist_gaps")),
                                  "at": int(time.time())}
            # 年度聚合：已结束的年份生成一份快照（先生成、后裁剪的顺序见下）
            from .core import recent_record as _recent

            year_agg = dict(meta.get("year_agg") or {})
            cur_year = int(time.strftime("%Y"))
            years = set()
            for rows in full.values():
                for r in rows:
                    y = _recent.year_of(hist_store._row_key(r)[2])
                    if y:
                        years.add(y)
            for y in sorted(years):
                if 0 < y < cur_year and str(y) not in year_agg:
                    try:
                        year_agg[str(y)] = _recent.year_summary(
                            {"sync": {**sync, "hist": full}}, y)
                    except Exception as e:
                        logger.warning(f"[FGOUID] 年度聚合失败 {account} {y}：{e}")
            for k in sorted(year_agg)[:-3]:
                year_agg.pop(k, None)
            meta["year_agg"] = year_agg
            meta["sync"] = sync
            snap_meta = {"snapshots": meta.get("snapshots") or {},
                         "snapshots_at": meta.get("snapshots_at") or {}}
            snaps = sorted(snap_meta["snapshots"])
            if len(snaps) > 3:
                for old_year in snaps[:-3]:
                    snap_meta["snapshots"].pop(old_year, None)
                    snap_meta["snapshots_at"].pop(old_year, None)
            userprofile.update_meta(account, {"sync": sync, "year_agg": year_agg, **snap_meta})
            total += info["rows"]
            logger.info(f"[FGOUID] 抽卡记录整理 {account}：{hist_store.describe(info)}"
                        + (f"（清理 {info['dropped']} 条）" if info.get("dropped") else ""))
        logger.info(f"[FGOUID] 抽卡记录整理完成，共 {total} 条")
    except Exception as e:
        logger.warning(f"[FGOUID] 抽卡记录整理失败：{e}")


async def _notice_tick() -> None:
    """整点检查一次公告（是否在推送时段由调度器控制）。"""
    try:
        await _notice_push_once()
    except Exception as e:
        logger.warning(f"[FGOUID] 公告任务异常：{e}")


def _fmt_span(item: dict) -> str:
    start = item.get("start_at") or ""
    end = item.get("end_at") or ""
    if start and end:
        return f"{start[5:]} ~ {end[5:]}"
    if start:
        return f"{start[5:]} 起"
    return "时间待定"


def calendar_text(limit: int = 12) -> str:
    items = [i for i in official_calendar(limit) if i.get("start_at")]
    if not items:
        return "日历还是空的：fgo.db 里还没有带时间的官网活动公告（更新插件后生效）"
    today = date.today().isoformat()
    lines = [f"【FGO 日历】进行中 / 即将开始（{len(items)} 项）"]
    for it in items:
        tag = "进行中" if (it["start_at"] <= today and (not it["end_at"] or it["end_at"] >= today)) else "即将"
        if it["start_at"] > today:
            tag = "即将"
        title = re.sub(r"[「」『』【】]", "", it["title"]).strip("！! ").strip()
        title = re.sub(r"^(限时|预告|公告)", "", title).strip()
        lines.append(f"· {_fmt_span(it)} ｜{tag}｜ {title[:38]}")
    lines.append("数据来自 FGO 官网公告（fgo.db），只读；更新插件后获取最新")
    return "\n".join(lines)


def _diagnostics(rep: dict) -> dict:
    """把各种候选计数量都存下来，方便和游戏内显示核对。"""
    from collections import Counter

    coll = rep.get("userSvtCollection") or []
    svt_rows = [r for r in coll if not str(r.get("svtId", "")).startswith("94")]
    ce_rows = [r for r in coll if str(r.get("svtId", "")).startswith("94")]
    usvt = rep.get("userSvt") or []
    ust = rep.get("userSvtStorage") or []
    ug = (rep.get("userGame") or [{}])[0] or {}
    return {
        "userSvt": len(usvt),
        "userSvt_uniq": len({str(r.get("svtId")) for r in usvt}),
        "storage": len(ust),
        "storage_uniq": len({str(r.get("svtId")) for r in ust}),
        "coll_svt": len(svt_rows),
        "coll_ce": len(ce_rows),
        "coll_svt_status": dict(Counter(str(r.get("status")) for r in svt_rows)),
        "coll_ce_status": dict(Counter(str(r.get("status")) for r in ce_rows)),
        "coll_getnum_pos": len([r for r in svt_rows if int(r.get("getNum") or 0) > 0]),
        "codes": len(rep.get("userCommandCode") or []),
        "code_coll": len(rep.get("userCommandCodeCollection") or []),
        "present": len(rep.get("userPresentBox") or []),
        "friendKeep": ug.get("friendKeep"),
        "friendKeepBase": ug.get("friendKeepBase"),
        "friendKeepAdjust": ug.get("friendKeepAdjust"),
        "svtKeep": ug.get("svtKeep"),
        "svtEquipKeep": ug.get("svtEquipKeep"),
        "board": [(str(r.get("classBoardBaseId")),
                   len(r.get("classBoardSquareIds") or []),
                   len(r.get("classBoardUnlockSquareIds") or []))
                  for r in (rep.get("userClassBoardSquare") or [])],
    }


def _extra_meta(rep: dict, pools: int = 0) -> dict:
    """同步时顺带算好日常/从者币，避免重复拉数据。"""
    from .core.daily import build_daily, servant_coins

    meta = {"pools": pools}
    try:
        meta["daily"] = build_daily(rep)
    except Exception:
        meta["daily"] = {}
    try:
        meta["coins"] = servant_coins(rep)
    except Exception:
        meta["coins"] = []
    # 持有从者（userSvt）的原始时间字段留档：这个表的 updatedAt 会变
    # （孔明就是 createdAt 2016-10-15 / updatedAt 2017-06-10），
    # 用来判断「某只在某个时间点是不是又被抽到过」
    try:
        usv = {}
        for r in rep.get("userSvt") or []:
            try:
                sid = int(r["svtId"])
            except (TypeError, ValueError, KeyError):
                continue
            row = {k: r.get(k) for k in
                   ("createdAt", "updatedAt", "lv", "exp", "treasureDeviceLv1",
                    "skillLv1", "skillLv2", "skillLv3", "limitCount")}
            old = usv.get(str(sid))
            if old:      # 满宝后多出的副本是独立一行：留最早时间、np 累加
                try:
                    if int(row.get("createdAt") or 0) > int(old.get("createdAt") or 0):
                        row["createdAt"] = old.get("createdAt")
                    row["treasureDeviceLv1"] = int(old.get("treasureDeviceLv1") or 1) + \
                        int(row.get("treasureDeviceLv1") or 1)
                except (TypeError, ValueError):
                    pass
            usv[str(sid)] = row
        meta["usv_raw"] = usv
    except Exception:
        pass
    # 从者羁绊等级（用户SvtCollection.friendshipRank）：「fgo我的羁绊」用。
    # 只存 >0 的，0 就是没养过；一次同步一份，几十 KB。
    try:
        bonds = {}
        for r in rep.get("userSvtCollection") or []:
            try:
                sid = int(r["svtId"])
                rank = int(r.get("friendshipRank") or 0)
            except (TypeError, ValueError, KeyError):
                continue
            if rank > 0:
                bonds[str(sid)] = rank
        meta["bonds"] = bonds
    except Exception:
        pass
    # 五星图鉴原始字段留档（用于和游戏内「获取时间」核对）
    try:
        raw = {}
        for r in rep.get("userSvtCollection") or []:
            try:
                sid = int(r["svtId"])
                if int(r.get("rarity") or 5) and max(int(r.get("totalGetNum") or 0),
                                                     int(r.get("getNum") or 0)) <= 0:
                    continue
            except (TypeError, ValueError, KeyError):
                continue
            raw[str(sid)] = {k: r.get(k) for k in
                             ("createdAt", "updatedAt", "getNum", "totalGetNum",
                              "treasureDeviceLv1", "isNew")}
        meta["coll_raw"] = raw
    except Exception:
        pass
    # 五星累计次数快照：每年存一份当年最后一次同步的 totalGetNum，
    # 下一年就能用「当前 - 上一年快照」精确算出新增几只
    try:
        if hist_on():                      # 关掉保留：不做快照
            from .core import snapshot as _snap

            _snap.update(meta, _snap.build(rep))
    except Exception:
        pass
    try:
        meta["diag"] = _diagnostics(rep)
        meta["diag"]["home_keys"] = list(_HOME_DEBUG)
    except Exception:
        meta["diag"] = {}
    return meta




_SESSIONS: dict[str, dict] = {}
_HOME_DEBUG: list = []


async def _sync_account(sess: dict, progress=None, usk: str | None = None
                        ) -> tuple[dict, dict, dict, str]:
    """登录/刷新共用：能增量就增量，返回 (rep, model, meta, latest_usk)。"""
    from .core import login as fgo_login_core, userprofile
    from .core.account_card import card_model

    rep, usk = await fgo_login_core.top_login(sess, usk)
    fgo_uid = int((rep.get("userGame") or [{}])[0].get("userId") or sess.get("sguid") or 0)
    region = str(sess.get("region") or "")
    account = userprofile.account_key(region, fgo_uid) if fgo_uid else ""
    if account:
        _SYNCING_UIDS.add(account)
    try:
        old = userprofile.load_meta(account) if account else {}
        sync_old = old.get("sync") or {}
        known_nums = sync_old.get("nums") or {}
        known_hist = sync_old.get("hist") or {}

        fresh: dict[str, list[dict]] = {}
        handled: set[int] = set()
        keep_hist = hist_on()                   # 关掉只是不落盘，照样拉来渲染「近期卡池」
        # 抓取成功/明确跳过的池才推进 seen；失败的池不推进，下次登录重试
        known_seen = dict(sync_old.get("hist_seen") or known_nums or {})
        # 旧逻辑会把没见过/没拉过的池记成 seen=0，冒充基线；0 不能当基线
        if int(sync_old.get("hist_seen_ver") or 0) < 3:
            known_seen = {k: v for k, v in known_seen.items() if int(v or 0) > 0}
        # 修旧 bug：seen 曾经用 int 键写、又拿字符串键去查，结果把整批池记成 0。
        # 0 不是有效基线（会被当成「抽数变了」反复重拉），这里按当前 num 还原。
        if int(sync_old.get("hist_seen_ver") or 0) < 4:
            live = {str(int(r["gachaId"])): int(r.get("num") or 0)
                    for r in (rep.get("userGacha") or [])}
            for gid, num in live.items():
                if int(known_seen.get(gid) or 0) == 0 and num > 0:
                    known_seen[gid] = num
        # 一次性回补：旧逻辑会把「卡池表没收录、被窗口过滤」的池也写进 hist_seen，
        # 导致补了名字也不重拉。这里把「没有 hist、又不在卡池表」的 seen 清掉重问一次。
        if int(sync_old.get("hist_seen_ver") or 0) < 3:
            try:
                from .core.db import _conn

                con = _conn()
                try:
                    raw_ids = {int(r[0]) for r in con.execute("SELECT id FROM gacha_names")}
                finally:
                    con.close()
                for gid in list(known_seen):
                    if gid not in known_hist and int(gid) not in raw_ids:
                        known_seen.pop(gid, None)
            except Exception:
                pass
        if known_hist:
            # 刷新 = 用户已经登录过，只需要补「现在还能抽的池」：
            # 关掉的池不可能再产生新记录，没必要每次把几百个历史池扫一遍。
            # 再并上「上次同步之后抽过的池」，覆盖刚关闭那一小段时间的尾巴。
            last_sync_at = int(sync_old.get("at") or 0)
            live = {int(r["gachaId"]): int(r.get("num") or 0)
                    for r in (rep.get("userGacha") or [])}
            open_ids = fgo_login_core.open_gacha_ids()
            recent = {int(r["gachaId"]) for r in (rep.get("userGacha") or [])
                      if int(r.get("num") or 0) > 0
                      and int(r.get("updatedAt") or 0) > last_sync_at}
            # 第三路：抽数和基线对不上的池（新抽的池哪怕卡池表没收录也能抓到）
            changed = fgo_login_core.changed_pools(rep, known_seen, known_hist)
            if len(changed) > 100:
                # 基线异常时别把几百个池全拉一遍，退回只补开放池 + 抽过的
                logger.warning(f"[FGOUID] 基线差分异常（{len(changed)} 个池），本次只补开放池")
                changed = set()
            if open_ids:
                todo = {g for g in (open_ids | recent | changed) if live.get(g, 0) > 0}
                logger.info(f"[FGOUID] 刷新：开放池 {len(open_ids)} 个，"
                            f"上次同步后抽过 {len(recent)} 个，抽数变化 {len(changed)} 个，"
                            f"本次取 {len(todo)} 个")
            else:
                # 卡池表不可用：退回按基线差分（少见）
                alive = fgo_login_core.pools_in_window(
                    [g for g, n in live.items() if n > 0],
                    int(time.time()) - 75 * 86400,
                    fgo_login_core._user_times(rep))
                todo = fgo_login_core.changed_pools(rep, known_seen, known_hist,
                                                    eligible=alive)
            if todo:
                fresh, usk, handled = await fgo_login_core.fetch_histories(
                    sess, rep, usk, only=todo, progress=progress)
        else:
            # 首次：边界由游戏返回的时间戳决定（探针池 / 已存历史），不写死天数
            cutoff = fgo_login_core.retention_cutoff(known_hist)
            fresh, usk, handled = await fgo_login_core.fetch_histories(
                sess, rep, usk, since=cutoff, progress=progress)

        from .core import hist_store

        nums = {str(int(r["gachaId"])): int(r.get("num") or 0)
                for r in (rep.get("userGacha") or [])}
        old_full = {pid: fgo_login_core.expand(rows) for pid, rows in known_hist.items()}
        now = int(time.time())
        gaps = list(sync_old.get("hist_gaps") or [])
        # 旧版本产生的「0 天缺口」是 seen=0 假基线造成的，不是真实断档
        if int(sync_old.get("hist_seen_ver") or 0) < 3:
            gaps = [g for g in gaps if int(g.get("days") or 0) > 0]
        base = dict(sync_old.get("hist_base") or {})
        seen = dict(known_seen)
        last_sync_at = int(sync_old.get("at") or 0)
        gap_days = max(0, (now - last_sync_at) // 86400) if last_sync_at else 0
        missing: dict[str, int] = {}
        if keep_hist:
            merged, hist_info = hist_store.merge_hist(old_full, fresh)
            missing = hist_store.missing_draws(known_seen, nums, fresh, last_sync_at)
            # 上次没见过、这次拉不到任何卡行的池：如果又隔了超过保留期，
            # 说明期间抽过但记录已经过期，按缺口计。
            if last_sync_at and gap_days > hist_store.GAP_DAYS:
                for pid in handled:
                    if pid in missing or known_seen.get(str(pid)) is not None:
                        continue
                    if int(nums.get(str(pid)) or 0) <= 0:
                        continue
                    if hist_store.pool_cards(fresh.get(str(pid)) or []) == 0:
                        missing[str(pid)] = int(nums.get(str(pid)) or 0)
            for pid in handled:
                # seen 一律用字符串键（nums 的键就是字符串），别再写成 int 键
                seen[str(pid)] = nums.get(str(pid), 0)
            for pid, rows in merged.items():
                if pid not in base:
                    # 首次抓到这个池：以当时 num/卡行作为完整性基线
                    cards_n = hist_store.pool_cards(rows)
                    base[pid] = {"num": nums.get(pid, 0), "cards": cards_n,
                                 "partial": cards_n < int(nums.get(pid) or 0)}
            if missing:
                gaps.append({"from": last_sync_at, "to": now, "days": gap_days,
                             "missing": sum(missing.values()), "pools": len(missing)})
                gaps = gaps[-12:]
                logger.info(f"[FGOUID] 抽卡记录缺口：{len(missing)} 个池、"
                            f"约 {sum(missing.values())} 抽没有记录（登录间隔 {gap_days} 天）")
            # 防御：并集合并绝不该让池子变少；真变少就取并集并告警
            if len(merged) < len(old_full):
                logger.warning(
                    f"[FGOUID] 抽卡记录异常收缩：{len(old_full)} → {len(merged)} 池，已按并集保留")
                union = dict(old_full)
                union.update(merged)
                merged = union
                hist_info["pools"] = len(merged)
                hist_info["rows"] = sum(len(v) for v in merged.values())
        else:
            # 关掉保留：退回加开关之前的老规则——照常拉、照常合并存盘，
            # 只是不做断档判断、不起后台整理任务
            merged = dict(old_full)
            merged.update(fresh)
            hist_info = {"action": "keep", "start": 0, "end": 0,
                         "pools": len(merged), "rows": sum(len(v) for v in merged.values()),
                         "gap_days": 0}
        incomplete = bool(gaps)

        model = card_model(rep, merged, "year", snapshots=(old.get("snapshots") or {}))
        nums = {str(int(r["gachaId"])): int(r.get("num") or 0)
                for r in (rep.get("userGacha") or [])}
        meta = _extra_meta(rep, len(merged))
        # 旅程记录：持有/百级要把灵基保管室并进来，主线要 userQuest；统一在同步时算好。
        try:
            from .core import journey as journey_mod

            model["journey"] = journey_mod.build(rep, model, meta)
        except Exception as e:
            logger.warning(f"[FGOUID] 旅程数据计算失败：{e}")
        # 留一份 userGacha 原始行（字段少、体积小）：卡池 id 没映射时，
        # 只能靠这里的字段（开池时间/类型）判断它是不是福袋
        gacha_raw = []
        try:
            gacha_raw = [
                {k: v for k, v in r.items() if k in
                 ("gachaId", "num", "tenNum", "freeDrawAt", "updatedAt", "createdAt",
                  "status", "openedAt", "closedAt", "gachaType", "type", "isDaily")}
                for r in (rep.get("userGacha") or [])
            ]
        except Exception:
            pass
        meta["sync"] = {
            "at": int(time.time()),
            "nums": nums,
            "hist": {pid: fgo_login_core.compact(rows) for pid, rows in merged.items()},
            "gacha_raw": gacha_raw,
            # 只读模式不覆盖已存的区间统计
            "hist_seen": seen if keep_hist else (sync_old.get("hist_seen") or {}),
            "hist_seen_ver": 4,
            "hist_base": base if keep_hist else (sync_old.get("hist_base") or {}),
            "hist_gaps": gaps if keep_hist else (sync_old.get("hist_gaps") or []),
            "hist_incomplete": incomplete if keep_hist
                               else bool(sync_old.get("hist_incomplete")),
            # 只读模式不覆盖已存的区间统计
            "hist_range": ({"start": hist_info["start"], "end": hist_info["end"],
                            "pools": hist_info["pools"], "rows": hist_info["rows"],
                            "action": hist_info["action"],
                        "gap_days": int((gaps[-1] or {}).get("days") or 0) if gaps else 0,
                            "incomplete": bool(gaps),
                            "at": int(time.time())}
                           if keep_hist else (sync_old.get("hist_range") or {})),
        }
        if not merged and not known_hist:
            logger.info("[FGOUID] 首次同步没取到逐抽记录：该账号近期没有抽卡，"
                        "或记录已超出游戏端 60 天保留期")
            model["_no_hist"] = True
        logger.info(f"[FGOUID] 同步完成：卡池 {len(merged)}，本次拉取 {len(fresh)}，"
                    f"记录 {hist_info['rows']} 条"
                    + (f"（{hist_info['action']}，断档只标记不删）" if keep_hist
                       else "（未启用断档判断）"))
        return rep, model, meta, usk
    finally:
        if account:
            _SYNCING_UIDS.discard(account)


@sv.on_fullmatch(("刷新", "增量"), block=True)
async def fgo_refresh(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    """用当前会话做增量同步，不重新扫码。"""
    from .core import profile_store

    account = profile_store.uid_of(ev.user_id)
    info = _load_session(ev.user_id)
    if not info or time.time() - info["at"] > SESSION_TTL:
        _SESSIONS.pop(ev.user_id, None)
        info = await _renew_self_session(ev.user_id, account)
        if not info:
            from .core import self_login

            hint = ("\n本机记住的授权自动续期没成功（可能过期了），"
                    "重新发 fgo登录 扫码即可；想清掉记录可以发 fgo登出。"
                    if self_login.available(ev.user_id) else "")
            return await bot.send(
                "登录会话已失效（约 1 小时），需要重新 fgo登录 一次。" + hint)

    sess = info["sess"]
    region = str(sess.get("region") or "")
    if not region and account and ":" in account:
        # 旧会话文件没写 region：至少沿用已绑定区服，别把区服档案写回裸 UID
        region = account.split(":", 1)[0]
        sess["region"] = region
    if account and ":" in account:
        bound_region = account.split(":", 1)[0]
        if region and bound_region != region:
            bound_cn = {"android": "安卓", "ios": "苹果", "uo": "渠道"}.get(
                bound_region, bound_region)
            region_cn = {"android": "安卓", "ios": "苹果", "uo": "渠道"}.get(region, region)
            return await bot.send(
                f"当前 QQ 绑定的是「{bound_cn}」账号，"
                f"但本次登录会话是「{region_cn}」。\n"
                "请重新 fgo登录 并用 fgo确认 指定区服；或先 fgo登出 再绑定。")

    first = not account      # 首次同步被中断过：没有档案，但授权还在
    await bot.send("开始首次同步…（首次约 1~3 分钟）" if first else "开始增量同步…")
    # 和登录同步一样放后台任务：首次/补池可能跑几分钟，
    # 挂在消息处理里一旦适配器断线或超时就会被取消（用户只看到「开始」没下文）
    _spawn_sync(_refresh_job(bot, ev, info, account, region, quality_of(ev)))


async def _refresh_job(bot: Bot, ev: Event, info: dict, account: str | None,
                       region: str, quality: str) -> None:
    """刷新同步（后台任务）：进度每 100 池报一次，与登录同步保持一致。"""
    from .core import profile_store, userprofile

    global _SYNC_QUEUE
    lock = _sync_lock()
    queued = lock.locked()
    if queued:
        await bot.send("当前有账号正在同步，排队中…轮到你就开始")
    _SYNC_QUEUE += 1
    await lock.acquire()
    _SYNC_QUEUE = max(_SYNC_QUEUE - 1, 0)
    try:
        if queued:
            await bot.send("轮到你了，开始同步…")
        last_note = 0

        async def _prog(done: int, total: int, got: int):
            nonlocal last_note
            if done == 0:
                logger.info(f"[FGOUID] 刷新：本次要补 {total} 个卡池")
                if total >= 10:
                    try:
                        await bot.send(f"本次要补 {total} 个卡池，可能要几分钟…")
                    except Exception:
                        pass
                return
            if done in (total,) or done % 100 == 0:
                logger.info(f"[FGOUID] 刷新进度 {done}/{total}，已取 {got} 个卡池")
            # 每 100 个池给用户报一次进度，避免「半天没动静」
            if total >= 100 and done - last_note >= 100:
                last_note = done
                try:
                    await bot.send(f"同步中… {done}/{total}（已取 {got} 个卡池）")
                except Exception:
                    pass

        rep, model, meta, latest_usk = await _sync_account(info["sess"], _prog, info.get("usk"))
        fgo_uid = int((rep.get("userGame") or [{}])[0].get("userId") or info["sess"]["sguid"])
        # 记住过授权的用户都在这里补游戏 UID；没记录的人调用是无害的空操作
        from .core import self_login

        self_login.set_game_uid(ev.user_id, fgo_uid)
        if not account:
            account = userprofile.account_key(region, fgo_uid)
            profile_store.bind(ev.user_id, fgo_uid, region)
        elif ":" not in account and region:
            # 旧版裸 UID 绑定：借本次已知区服升级
            account = userprofile.account_key(region, account)
            profile_store.bind(ev.user_id, fgo_uid, region)
        userprofile.save(account, model, meta)
        _save_session(ev.user_id, info["sess"], latest_usk)
        region_cn = {"android": "安卓", "ios": "苹果", "uo": "渠道"}.get(region, region)
        await bot.send(f"刷新完成（{region_cn}区）：{model['five_owned']} 骑五星 · {get_year_span(model)}")
        if image_on(ev):
            from .core.recent_record import build as _recent_build, text as _recent_text
            from .core.recent_record_card import get_png as _recent_png

            _meta = userprofile.load_meta(account) or meta
            _data = _recent_build(_meta, model, userprofile.split_account(account)[1])
            _saved_at = int((userprofile.info(account) or {}).get("saved_at") or 0)
            png = await _recent_png(_data, _saved_at, quality)
            if png:
                return await bot.send(MessageSegment.image(png))
            return await bot.send(_recent_text(_data))
    except asyncio.CancelledError:
        logger.warning("[FGOUID] 刷新同步被取消（连接中断？）")
        try:
            await bot.send("同步被中断了（连接波动）。数据没丢，再发一次 fgo刷新 可以继续。")
        except Exception:
            pass
        raise
    except Exception as e:
        logger.warning(f"[FGOUID] 刷新失败：{e}")
        if "SessionExpired" in type(e).__name__ or "resCode 88" in str(e):
            _drop_session(ev.user_id)
            from .core import self_login

            if self_login.available(ev.user_id):
                await bot.send("游戏把会话踢下线了，再发一次 fgo刷新 会自动续期。")
            else:
                await bot.send("登录会话失效了（游戏会定期踢下线），需要重新 fgo登录 一次。")
        else:
            await bot.send("刷新失败，稍后再试；一直失败就重新 fgo登录 一次。")
    finally:
        lock.release()


# ---------- 个人数据：扫码登录 ----------
_LOGIN_LOCK: dict[str, float] = {}
_LOGIN_TASKS: set[str] = set()
# 全局同步闸门：同一时刻只允许一个账号在同步（要占内存 + 几百次请求）
_SYNC_LOCK: asyncio.Lock | None = None
_SYNC_QUEUE = 0
QR_PENDING_LIMIT = 3          # 同时等待扫码的人数上限


def _sync_lock() -> asyncio.Lock:
    global _SYNC_LOCK
    if _SYNC_LOCK is None:
        _SYNC_LOCK = asyncio.Lock()
    return _SYNC_LOCK


_SYNC_TASKS: set = set()


def _spawn_sync(coro) -> None:
    """后台同步任务：保留引用，避免被 GC 中途回收。"""
    task = asyncio.create_task(coro)
    _SYNC_TASKS.add(task)
    task.add_done_callback(_SYNC_TASKS.discard)


_PENDING_CONFIRM: dict[str, float] = {}
CONFIRM_TTL = 300
LOGIN_COOLDOWN = 3600          # 1 小时只允许扫码登录 1 次
SESSION_TTL = 3300             # 会话可用 55 分钟


def _sess_file(qq: str):
    from .core import store

    d = store.data_dir() / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{qq}.json"


def _load_session(qq: str) -> dict | None:
    """内存优先，其次磁盘（重启后仍可用）。"""
    info = _SESSIONS.get(qq)
    if info:
        return info
    f = _sess_file(qq)
    if not f.is_file():
        return None
    try:
        import json as _json

        data = _json.loads(f.read_text())
        _SESSIONS[qq] = data
        return data
    except Exception:
        return None


def _drop_session(qq: str) -> None:
    """作废会话（内存 + 磁盘）。"""
    _SESSIONS.pop(qq, None)
    try:
        f = _sess_file(qq)
        if f.is_file():
            f.unlink()
    except Exception:
        pass


def _save_session(qq: str, sess: dict, usk: str | None = None) -> None:
    import json as _json

    info = {"sess": sess, "usk": usk, "at": time.time()}
    _SESSIONS[qq] = info
    try:
        f = _sess_file(qq)
        f.write_text(_json.dumps(info, ensure_ascii=False))
        f.chmod(0o600)
    except Exception:
        pass


def _session_left(qq: str) -> int:
    """当前会话还剩多少秒可用（0 表示没有）。"""
    info = _load_session(qq)
    if not info:
        return 0
    return max(0, int(SESSION_TTL - (time.time() - info["at"])))


def _bound_uid(account: str | int | None) -> int:
    """从 "区服:UID" / 裸 UID 里取出数字 UID。"""
    text = str(account or "")
    if ":" in text:
        text = text.split(":", 1)[1]
    return int(text) if text.isdigit() else 0


def _bound_region(account: str | int | None) -> str:
    """从 "区服:UID" 里取出区服；裸 UID 返回空串。"""
    text = str(account or "")
    return text.split(":", 1)[0] if ":" in text else ""


def self_login_remember_allowed(qq: str) -> bool:
    from .core import self_login

    return self_login.remember_allowed(qq)


def self_login_remember(qq: str, bili_uid: str, access_key: str,
                        uname: str, region: str) -> None:
    from .core import self_login

    self_login.remember(qq, bili_uid, access_key, uname, region)


async def _renew_self_session(qq: str, account: str | int | None) -> dict | None:
    """自用登录：本机存了 access_key 时，会话过期可免扫码续期；没配置返回 None。

    只有部署者用 tools/self_login.py 存过凭据才会生效，普通用户永远不会走到这里。
    """
    from .core import self_login

    if not self_login.available(qq):
        return None
    logger.info("[FGOUID] 会话过期，开始自动续期（管理员凭据）")
    sess = await asyncio.to_thread(
        self_login.renew, qq, _bound_uid(account) or None, _bound_region(account) or None)
    if not sess:
        logger.warning("[FGOUID] 自用登录：自动续期失败")
        return None
    _save_session(qq, sess)
    logger.info("[FGOUID] 自用登录：会话已自动续期")
    return _load_session(qq)


@sv.on_fullmatch(("登录", "登陆", "绑定", "授权"), block=True)
async def fgo_login(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from .core import profile_store

    qq = str(ev.user_id)
    if getattr(ev, "group_id", None):
        return await bot.send("扫码登录涉及账号授权，请私聊我再发送 fgo登录")
    left = _session_left(qq)
    if left > 60 and profile_store.uid_of(qq):
        return await bot.send(
            f"当前登录状态仍然有效（还能用 {left // 60} 分钟）。\n"
            "直接用 fgo刷新 就能更新数据，不需要重新扫码。")
    if left > 60:                      # 有会话但没绑定（比如刚登出过）→ 允许重扫
        _drop_session(qq)
    _PENDING_CONFIRM[qq] = time.time() + CONFIRM_TTL
    await bot.send(
        "扫码前先看两条：\n"
        "⚠ 会顶掉手机上正在运行的游戏，先关游戏再扫\n"
        "⚠ 只扫码你信任的机器人；更推荐使用 fgo导入 <链接>\n"
        "\n"
        "扫码授权只用一次，登录状态保留约 1 小时，数据只用于生成你的卡片\n"
        "\n"
        f"回复 fgo确认 继续（{CONFIRM_TTL // 60} 分钟内有效，每小时限 1 次）\n"
        "ios用户需要指定：fgo确认 苹果")


@sv.on_command(("确认", "继续", "登录确认", "登陆确认"), block=True)
async def fgo_login_confirm(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from .core import login as fgo_login_core
    from .core import profile_store, userprofile
    from .core.account_card import card_model, get_card_png
    from .core.qr import make_png

    qq = str(ev.user_id)
    if getattr(ev, "group_id", None):
        return await bot.send("请私聊我发送 fgo确认")
    exp = _PENDING_CONFIRM.pop(qq, 0)
    if not exp or time.time() > exp:
        return await bot.send("没有待确认的登录，请先发送 fgo登录")
    left = _session_left(qq)
    if left > 60:
        return await bot.send(
            f"当前登录状态仍然有效（还能用 {left // 60} 分钟），不用重新扫码。\n"
            "直接发送 fgo刷新 即可更新数据。")
    now = time.time()
    if qq in _LOGIN_TASKS:
        return await bot.send("上一次登录还没结束，稍等一下")
    if now - _LOGIN_LOCK.get(qq, 0) < LOGIN_COOLDOWN:
        wait = int((LOGIN_COOLDOWN - (now - _LOGIN_LOCK[qq])) // 60) + 1
        return await bot.send(
            f"扫码登录每小时只能 1 次，请 {wait} 分钟后再试。\n"
            "期间可以用 fgo刷新 更新数据。")
    if len(_LOGIN_TASKS) >= QR_PENDING_LIMIT:
        return await bot.send(f"现在有 {len(_LOGIN_TASKS)} 个账号在登录中，请稍后再试")

    try:
        ticket, url = await asyncio.to_thread(fgo_login_core.issue_qr)
    except Exception as e:
        logger.warning(f"[FGOUID] 创建二维码失败：{e}")
        return await bot.send("二维码创建失败，稍后再试")
    png = make_png(url)
    if not png:
        return await bot.send(f"缺少二维码依赖，请让管理员安装 qrcode。\n扫码地址：{url}")

    _LOGIN_TASKS.add(qq)
    await bot.send([MessageSegment.image(png),
                    MessageSegment.text(
                        "\n请用 B站App 扫码并确认授权（应用应显示「命运-冠位指定」）\n"
                        "二维码 3 分钟内有效；授权后会自动同步数据")])
    try:
        access_key = await _wait_scan(ticket, timeout=150)
        if not access_key:
            return await bot.send("二维码已失效，请重新发送 fgo登录")
        uid, nickname, access_key = access_key
        await bot.send("授权成功，正在登录游戏…")
        from .core.parsing import parse_region as _parse_region

        want = _parse_region(ev.text or "")
        order = tuple([want] + [r for r in ("android", "ios", "uo") if r != want]) \
            if want else ("android", "ios", "uo")
        sess, region, pools = await asyncio.to_thread(
            fgo_login_core.probe_region, access_key, uid, nickname, order)
        region_cn = {"android": "安卓", "ios": "苹果", "uo": "渠道"}.get(region, region)
        logger.info(f"[FGOUID] 登录区服：{region}（userGacha {pools} 个池，指定={want or '自动'}）")
        # 「记住我」：白名单里的 QQ（FGOUID_REMEMBER_UIDS）在 fgo确认 后带这三个字才记住
        if "记住我" in (ev.text or "") and self_login_remember_allowed(qq):
            self_login_remember(qq, uid, access_key, nickname, region)
            await bot.send(
                "已记住授权：约 30 天内免扫码；本机保存的是账号级授权，"
                "发 fgo登出 可清除。")
        if pools == 0:
            await bot.send(
                "⚠ 这个账号在这几个入口都没拿到抽卡记录。\n"
                "如果你安卓/苹果都有号，试试重新 fgo登录 后发「fgo确认 苹果」或「fgo确认 安卓」指定区服。")
        _save_session(qq, sess)
        # 同步放后台任务：首次同步要拉几百个卡池，2~3 分钟很正常，
        # 挂在消息处理任务里一旦适配器断线就会被取消（用户看到「同步半天没反应」）
        _spawn_sync(_login_sync_job(bot, ev, qq, sess, region_cn, quality_of(ev)))
    except Exception as e:
        logger.exception(f"[FGOUID] 登录流程失败：{e}")
        if "SessionExpired" in type(e).__name__ or "resCode 88" in str(e):
            _drop_session(qq)
            await bot.send("游戏会话没建立成功（可能被其它端顶掉），请重新 fgo登录。")
        else:
            await bot.send("登录过程中出错了，请稍后重试")
    finally:
        _LOGIN_TASKS.discard(qq)


async def _login_sync_job(bot: Bot, ev: Event, qq: str, sess: dict,
                          region_cn: str, quality: str) -> None:
    """登录后的同步：独立任务跑，避免被消息处理超时/断线取消。"""
    from .core import profile_store, userprofile
    from .core.account_card import get_card_png

    global _SYNC_QUEUE
    lock = _sync_lock()
    queued = lock.locked()
    if queued:
        pos = _SYNC_QUEUE + 1
        await bot.send(f"登录成功。当前有账号正在同步，你排第 {pos} 位，"
                       f"预计等待 {pos * 2} 分钟左右，轮到你我会直接发卡片")
    else:
        await bot.send("登录成功，开始同步抽卡数据（首次约 1~3 分钟）")
    _SYNC_QUEUE += 1
    await lock.acquire()
    _SYNC_QUEUE = max(_SYNC_QUEUE - 1, 0)
    try:
        if queued:
            await bot.send("轮到你了，开始同步…")

        last_note = 0

        async def _prog(done: int, total: int, got: int):
            nonlocal last_note
            if done in (total,) or done % 100 == 0:
                logger.info(f"[FGOUID] 同步进度 {done}/{total}，已取 {got} 个卡池")
            # 每 100 个池给用户报一次进度，避免「同步半天没动静」
            if total >= 100 and done - last_note >= 100:
                last_note = done
                try:
                    await bot.send(f"同步中… {done}/{total}（已取 {got} 个卡池）")
                except Exception:
                    pass

        rep, model, meta, latest_usk = await _sync_account(sess, _prog)
        fgo_uid = int((rep.get("userGame") or [{}])[0].get("userId") or sess["sguid"])
        from .core import self_login

        self_login.set_game_uid(qq, fgo_uid)
        region = str(sess.get("region") or "")
        account = userprofile.account_key(region, fgo_uid)
        userprofile.save(account, model, meta)
        profile_store.bind(qq, fgo_uid, region)
        _save_session(qq, sess, latest_usk)
        _LOGIN_LOCK[qq] = time.time()          # 全部成功后才计冷却
        await bot.send(f"同步完成（{region_cn}区）：{model['five_owned']} 骑五星 · "
                       f"已导出全部抽卡记录")
        if model.get("_no_hist"):
            await bot.send(
                "ℹ️ 这次没取到逐抽记录：游戏端只保留最近约 60 天的抽卡明细。\n"
                "五星总数、图鉴、出货率仍然准确。")
        # 登录后默认展示「全部抽卡记录」（按五星获得时间平铺）
        try:
            all_model = userprofile_load(account, "all") or model
        except Exception:
            all_model = model
        card = await get_card_png(all_model, quality)
        if card:
            await bot.send(MessageSegment.image(card))
    except asyncio.CancelledError:
        logger.warning(f"[FGOUID] 登录同步被取消（连接中断？）：qq={qq}")
        try:
            await bot.send("同步被中断了（连接波动）。数据没丢，发 fgo刷新 可以继续。")
        except Exception:
            pass
        raise
    except Exception as e:
        logger.exception(f"[FGOUID] 登录同步失败：{e}")
        if "SessionExpired" in type(e).__name__ or "resCode 88" in str(e):
            _drop_session(qq)
            await bot.send("游戏会话没建立成功（可能被其它端顶掉），请重新 fgo登录。")
        else:
            await bot.send("同步出错了，发 fgo刷新 可以重试；一直失败就重新 fgo登录。")
    finally:
        lock.release()
        _LOGIN_TASKS.discard(qq)


def get_year_span(model: dict) -> str:
    return f"{model.get('year', '')} 年记录"


async def _wait_scan(ticket: str, timeout: int = 150):
    """轮询扫码状态，成功返回 (uid, nickname, access_key)。"""
    from .core import login as fgo_login_core

    deadline = time.time() + timeout
    while time.time() < deadline:
        await asyncio.sleep(2)
        try:
            data = await asyncio.to_thread(fgo_login_core.poll_ticket, ticket)
        except Exception:
            continue
        code = str(data.get("code"))
        if code == "0":
            body = data.get("data") or {}
            key = body.get("access_key") or body.get("access_token")
            if key:
                return (str(body.get("uid") or ""), str(body.get("uname") or ""), str(key))
            return None
        if code == "710001":      # 二维码过期
            return None
    return None


@sv.on_fullmatch(("登出", "解绑"), block=True)
async def fgo_logout(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from .core import profile_store, userprofile

    qq = str(ev.user_id)
    uid = profile_store.uid_of(qq)
    if not uid:
        return await bot.send("你还没有绑定账号")
    profile_store.unbind(qq)
    try:
        userprofile.path_for(uid).unlink(missing_ok=True)
        # 区服键是从旧版裸 UID 迁移来的话，旧文件也一起删，避免登出后残留
        _region, _num = userprofile.split_account(uid)
        if _region:
            userprofile.path_for(_num).unlink(missing_ok=True)
    except Exception:
        pass
    # 会话、待确认、登录锁一并清掉，否则再 fgo登录 会被「当前登录状态仍然有效」挡住
    _drop_session(qq)
    try:
        from .core import self_login

        self_login.clear(qq)
    except Exception:
        pass
    _PENDING_CONFIRM.pop(qq, None)
    _LOGIN_TASKS.discard(qq)
    _LOGIN_LOCK.pop(qq, None)
    await bot.send("已解绑，本地数据已删除，登录会话也已作废。\n需要重新使用时再发 fgo登录。")


@sv.on_file("txt", block=False, prefix=False)
@sv.on_file("json", block=False, prefix=False)
@sv.on_file("TXT", block=False, prefix=False)
@sv.on_file("JSON", block=False, prefix=False)
@sv.on_file("php", block=False, prefix=False)
@sv.on_file("PHP", block=False, prefix=False)
async def fgo_import_file(bot: Bot, ev: Event):
    """私聊收到 .txt/.json/.php 抓包响应文件：只暂存，不发指令不自动建档。"""
    if str(ev.user_type) != "direct":
        return
    if _rate_limited(bot, ev):
        return
    if not ev.file or not ev.file_name:
        return
    entry = import_stage.stage_file(
        str(ev.user_id), str(ev.file), str(ev.file_name),
        file_type=str(ev.file_type or ""), scope="direct")
    safe_name = re.sub(r"[\r\n`]", "", str(entry.get("file_name") or ""))[:80]
    mins = max(1, import_stage.TTL // 60)
    await bot.send(
        f"已收到文件「{safe_name}」。\n"
        f"如需导入，请再私聊发送「fgo导入」或「fgo导入 苹果/安卓/渠道」"
        f"（{mins} 分钟内有效，不会自动建档；只使用你最后发送的文件）。")


@sv.on_command(("导入", "导入数据"), block=True)
async def fgo_import(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    """导入抓包/导出数据（A 路线）：不扫码也能出卡。"""
    # fgo导入帮助 / fgo导入教程 / fgo导入 帮助：返回抓包导入步骤
    _arg = (ev.text or "").strip()
    if _arg in ("帮助", "教程", "说明", "怎么用", "怎么导入", "步骤") or _arg.startswith(("帮助", "教程")):
        return await bot.send(IMPORT_HELP_TEXT)
    import urllib.request

    from .core import import_json, profile_store, userprofile
    from .core.account_card import card_model, get_card_png

    text = (ev.text or "").strip()
    m = re.search(r"https?://\S+", text)
    # 区服只从命令前缀里取，避免链接里恰好含 ios 之类
    from .core.parsing import parse_region as _platform_region

    region = _platform_region(text[:m.start()] if m else text)
    note_region = ""
    raw: bytes | None = None
    staged = None
    if not m and "{" not in text:
        # 私聊抓包文件：只有「fgo导入」/「fgo导入 <区服>」才消费暂存文件
        if str(ev.user_type) == "direct" and (not text or region):
            staged = import_stage.take_file(ev.user_id, scope="direct")
        if staged is None:
            file_hint = (
                "私聊也可以先发送 .txt/.json 抓包响应文件，再发 fgo导入 [苹果/安卓/渠道]。\n"
                if str(ev.user_type) == "direct" else "")
            return await bot.send(
                "用法：fgo导入 [苹果/安卓/渠道] <链接>\n"
                "链接指向抓包导出的 login 响应（base64 或已解码 JSON 都行）。\n"
                "也可以把 JSON 内容直接跟在命令后面。\n"
                + file_hint +
                "区服不写时按安卓官服建档；苹果/渠道请显式写。")
    try:
        if m:
            req = urllib.request.Request(m.group(0), headers={"User-Agent": "FGOUID/0.1"})
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
        elif "{" in text:
            # 允许 fgo导入 苹果 {...}：区服前缀已经解析，正文从第一个 { 开始
            raw = text[text.index("{"):].encode()
        else:
            raw = await asyncio.to_thread(import_stage.load_bytes, staged)
    except Exception as e:
        logger.warning(f"[FGOUID] 导入数据读取失败：{e}")
        if staged is not None:
            if isinstance(e, ValueError) and "上限" in str(e):
                return await bot.send(str(e))
            return await bot.send(
                "文件读取失败（可能 QQ 文件链接已过期或文件为空），请重新发送文件后再发 fgo导入。")
        return await bot.send("这份数据解析不了，请确认是召唤记录/login 的响应")
    try:
        rep = await asyncio.to_thread(import_json.parse, raw)
    except Exception as e:
        logger.warning(f"[FGOUID] 导入解析失败：{e}")
        if staged is not None:
            return await bot.send(
                "文件解析不了：需要 key=toplogin 的抓包响应正文（不是请求 URL / curl，"
                "也不是 gacha_draw_history 等其它接口响应）。请重新抓包后私聊发送文件，再发 fgo导入。")
        return await bot.send("这份数据解析不了，请确认是召唤记录/login 的响应")

    try:
        meta = _extra_meta(rep)
        # 导入也要补齐 sync 元数据和旅程模型，否则旅程/全部抽卡记录等缺数据
        meta["sync"] = import_meta.sync_meta(rep)
        model = card_model(rep, {}, "year", snapshots={})
        uid = int((rep.get("userGame") or [{}])[0].get("userId") or 0)
        if not uid:
            return await bot.send("数据里没有找到 UID")
        if not region:
            loaded = rep.get("region") or rep.get("server") or ""
            region = loaded if str(loaded) in ("android", "ios", "uo") else ""
        if not region:
            old = profile_store.uid_of(ev.user_id)
            if old and ":" in old:
                region = old.split(":", 1)[0]
        if not region:
            info = _load_session(ev.user_id)
            if info and time.time() - info["at"] <= SESSION_TTL:
                region = str((info.get("sess") or {}).get("region") or "")
        if region not in ("android", "ios", "uo"):
            region = "android"
            note_region = "未指定区服，先按「安卓官服」建档；苹果/渠道请写 fgo导入 苹果 / fgo导入 渠道 指定"
        account = userprofile.account_key(region, uid)
        meta["source"] = "import"
        # 旅程需要的 userQuest / userSvtStorage / 羁绊等只在本次 rep 里，保存前算好
        try:
            from .core import journey as journey_mod

            model["journey"] = journey_mod.build(rep, model, meta)
        except Exception as e:
            logger.warning(f"[FGOUID] 导入旅程数据计算失败：{e}")
        userprofile.save(account, model, meta)
        profile_store.bind(ev.user_id, uid, region)
    except Exception as e:
        logger.warning(f"[FGOUID] 导入建档失败：{e}")
        return await bot.send("数据解析成功，但建档失败")

    if note_region:
        await bot.send(note_region)
    region_cn = {"android": "安卓", "ios": "苹果", "uo": "渠道"}.get(region, region)
    await bot.send(f"导入成功：{model['name']} Lv.{model['lv']} · 五星 {model['five_owned']} 骑"
                   f"（{region_cn}区）")
    # 导入后默认展示「全部抽卡记录」（与扫码登录一致）
    try:
        all_model = userprofile_load(account, "all") or model
    except Exception:
        all_model = model
    if not image_on(ev):
        return await bot.send(_summon_text(all_model, "all"))
    png = await get_card_png(all_model, quality_of(ev))
    if png:
        return await bot.send(MessageSegment.image(png))
    await bot.send(_summon_text(all_model, "all"))


@sv.on_fullmatch(("日常", "状态", "待办", "周常", "月常"), block=True)
async def fgo_daily(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from .core import profile_store, userprofile
    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        info = _load_session(ev.user_id)
        if info and time.time() - info["at"] <= SESSION_TTL:
            # 授权还在但档案没落盘：多半是首次同步被中断（容器重启/断线）
            return await bot.send(
                "登录授权还在，但数据还没同步完（可能刚才连接中断了）。\n"
                "直接发 fgo刷新 继续，不用重新扫码。")
        return await bot.send(
            "这个指令要用到你自己的账号数据，现在还没有。\n"
            "· 扫码绑定：私聊发 fgo登录 → fgo确认（安卓/苹果都有号就发 fgo确认 苹果）\n"
            "· 或者导入抓包：fgo导入 <链接>")
    meta = userprofile.load_meta(uid)
    d = meta.get("daily") or {}
    if not d:
        return await bot.send("这份数据是旧版本同步的，缺少日常信息。请重新 fgo登录 或 fgo导入。")
    st, gr, bd = d["stats"], d["grail"], d["board"]
    lines = [f"{st['lv']} 级御主 · 日常状态", "──────────────"]
    if gr["month_left"] > 0:
        lines.append(f"圣杯铸造　⚠ 本月还剩 {gr['month_left']}/{gr['month_cap']} 次未铸造")
    else:
        lines.append(f"圣杯铸造　本月已铸满（{gr['month_used']}/{gr['month_cap']}），下月重置")
    lines.append(f"　　　　　每个 {gr['cost']} 从者币 · 持有 {gr['coins']:,}")
    lines.append(f"　　　　　累计已铸造 {gr['total_casts']} 个")
    wk = d.get("weekly") or {}
    if wk:
        left = wk["total"] - wk["done"]
        if left > 0:
            lines.append(f"周常任务　⚠ {wk['done']}/{wk['total']}，还差 {left} 条")
            for nm in wk["todo"][:3]:
                lines.append(f"　　　　　· {nm[:26]}")
        else:
            lines.append(f"周常任务　已完成 {wk['done']}/{wk['total']}")
    mo = d.get("monthly") or {}
    tk, dm = mo.get("ticket") or {}, mo.get("dream") or {}
    if tk:
        flag = "" if tk["got"] >= tk["cap"] else "⚠ "
        lines.append(f"呼符兑换　{flag}{tk['got']}/{tk['cap']}（魔力棱镜 20/张）")
    if dm:
        flag = "" if dm["got"] >= dm["cap"] else "⚠ "
        lines.append(f"梦火兑换　{flag}{dm['got']}/{dm['cap']}（稀有棱镜 3/个）")
    lines.append(f"礼物箱　　 {d['present']} 件待领")
    if bd["total"]:
        lines.append(f"职阶星图　 {bd['got']} / {bd['total']} 格（{bd['got'] / bd['total'] * 100:.0f}%）")
    lines.append("──────────────")
    lines.append(f"连续登录　 {st['seq_login']:,} 天")
    lines.append(f"累计登录　 {st['total_login']:,} 天")
    lines.append(f"队伍 COST　上限 {st['cost_max']}")
    lines.append(f"从者栏　　 {st['svt_keep']} · 礼装栏 {st['equip_keep']}")
    lines.append(f"好友　　　 {st['friends']}")
    if image_on(ev):
        from .core.daily_card import get_daily_png

        model = userprofile.load(uid) or {}
        png = await get_daily_png(d, model.get("name", ""), quality_of(ev),
                                  str(model.get("friend_code") or uid),
                                  int((meta.get("sync") or {}).get("at") or 0))
        if png:
            return await bot.send(MessageSegment.image(png))
    await bot.send("\n".join(lines))


async def _coins_impl(bot: Bot, ev: Event, arg: str | None):
    from .core import player_identity, profile_store, userprofile
    from .core.account_card import CLASS_CN
    from .core.coins_card import get_coins_png

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        info = _load_session(ev.user_id)
        if info and time.time() - info["at"] <= SESSION_TTL:
            # 授权还在但档案没落盘：多半是首次同步被中断（容器重启/断线）
            return await bot.send(
                "登录授权还在，但数据还没同步完（可能刚才连接中断了）。\n"
                "直接发 fgo刷新 继续，不用重新扫码。")
        return await bot.send(
            "这个指令要用到你自己的账号数据，现在还没有。\n"
            "· 扫码绑定：私聊发 fgo登录 → fgo确认（安卓/苹果都有号就发 fgo确认 苹果）\n"
            "· 或者导入抓包：fgo导入 <链接>")
    meta = userprofile.load_meta(uid) or {}
    rows = meta.get("coins") or []
    if not rows:
        return await bot.send("这份数据是旧版本同步的，缺少从者币。请重新 fgo登录 或 fgo刷新。")
    if "rarity" not in rows[0]:
        return await bot.send("从者币数据是旧格式，发一次 fgo刷新 就能更新。")
    saved_at = int((meta.get("sync") or {}).get("at") or 0)
    prof = userprofile.load(uid) or {}
    owner = player_identity.build(prof, uid)

    arg = arg if arg is not None else (ev.text or "").strip()
    alias = {"4": 4, "四星": 4, "4星": 4, "四": 4, "5": 5, "五星": 5, "5星": 5, "五": 5}

    # 指定稀有度
    if arg.lower() in alias:
        want = alias[arg.lower()]
        pool = [r for r in rows if r.get("rarity") == want]
        if not pool:
            return await bot.send(f"没有 {want}★ 的从者币记录。")
        if image_on(ev):
            png = await get_coins_png(pool[:20], want, quality_of(ev), saved_at, all_rows=pool, owner=owner)
            if png:
                return await bot.send(MessageSegment.image(png))
        body = "\n".join(f"{i:>2}. {r['name']}　{r['num']:,}"
                          for i, r in enumerate(pool[:30], 1))
        return await bot.send(f"从者币 · {want}★（{len(pool)} 骑）\n──────\n{body}")

    # 单个从者：复用从者查询的解析（职阶 / 星级 / 别名）
    if arg:
        from .core.db import find_servants

        by_sid = {r["svt_id"]: r for r in rows}
        svt_rows = find_servants(arg)
        hit = [by_sid[int(r["id"])] for r in svt_rows if int(r["id"]) in by_sid]
        if not svt_rows and not hit:
            hit = [r for r in rows if arg in r["name"]]
        if not svt_rows and not hit:
            return await bot.send(
                f"没有找到「{arg}」的从者币记录。\n"
                "用法：fgo我的硬币 ／ fgo我的硬币 四星 ／ fgo从者币 <职阶> <从者名>")
        if len(hit) > 1:
            lines = [f"「{arg}」命中 {len(hit)} 位，加职阶或星级区分："]
            for r in hit[:8]:
                cn = CLASS_CN.get(r.get("cls", ""), r.get("cls", ""))
                lines.append(f"· {cn} {r.get('rarity', 0)}★ {r['name']}　{r['num']:,} 枚"
                             f"　→ fgo从者币 {cn} {r.get('rarity', 0)}星 {r['name']}")
            return await bot.send("\n".join(lines))
        if not hit:
            return await bot.send(
                f"「{arg}」没有从者币记录（可能还没获得，或数据未同步）。")
        target = hit[0]
        same = [r for r in rows if r.get("rarity") == target.get("rarity")]
        rank = 1 + sum(1 for r in same if int(r["num"]) > int(target["num"]))
        target = dict(target)
        target["rank_text"] = f"{target.get('rarity', 0)}★ 中第 {rank} / {len(same)} 名"
        if image_on(ev):
            png = await get_coins_png([target], target.get("rarity", 0),
                                      quality_of(ev), saved_at, single=target, owner=owner)
            if png:
                return await bot.send(MessageSegment.image(png))
        return await bot.send(
            f"{CLASS_CN.get(target.get('cls'), target.get('cls'))} {target['name']}\n"
            f"{target['num']:,} 枚 · {target['rank_text']}")

    # 默认：五星前十
    five = [r for r in rows if r.get("rarity") == 5]
    if not five:
        return await bot.send("还没有五星从者币记录。")
    if image_on(ev):
        png = await get_coins_png(five[:20], 5, quality_of(ev), saved_at, all_rows=five, owner=owner)
        if png:
            return await bot.send(MessageSegment.image(png))
    body = "\n".join(f"{i:>2}. {r['name']}　{r['num']:,}" for i, r in enumerate(five[:30], 1))
    await bot.send(f"从者币 · 五星（{len(five)} 骑）\n──────\n{body}")


@sv.on_command(("硬币", "币", "金币", "我的硬币"), block=True)
async def fgo_coins(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    return await _coins_impl(bot, ev, None)


@sv.on_fullmatch(("档案", "我的", "御主档案"), block=True)
async def fgo_profile(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from .core import profile_store
    from .core.account_card import get_profile_png, reconcile

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        info = _load_session(ev.user_id)
        if info and time.time() - info["at"] <= SESSION_TTL:
            # 授权还在但档案没落盘：多半是首次同步被中断（容器重启/断线）
            return await bot.send(
                "登录授权还在，但数据还没同步完（可能刚才连接中断了）。\n"
                "直接发 fgo刷新 继续，不用重新扫码。")
        return await bot.send(
            "这个指令要用到你自己的账号数据，现在还没有。\n"
            "· 扫码绑定：私聊发 fgo登录 → fgo确认（安卓/苹果都有号就发 fgo确认 苹果）\n"
            "· 或者导入抓包：fgo导入 <链接>")
    model = reconcile(profile_store.model_of(ev.user_id))
    if not model:
        return await bot.send("账号数据读取失败，请重新 fgo登录。")
    if not image_on(ev):
        base = model.get("base") or {}
        res = model.get("res") or {}
        return await bot.send(
            f"{model['name']} Lv.{model['lv']} · UID {model['friend_code']}\n"
            f"圣晶石 {base.get('stone', 0)}（免费 {base.get('free_stone', 0)} / 付费 {base.get('charge_stone', 0)}）"
            f" · QP {base.get('qp', 0) / 100000000:.2f} 亿 · AP {base.get('act', 0)}\n"
            f"圣杯 {res.get('圣杯', 0)} · 梦火 {res.get('梦火', 0)} · "
            f"传承结晶 {res.get('传承结晶', 0)} · 无记名灵基 {res.get('无记名灵基', 0)}\n"
            f"五星 {model.get('five_owned', 0)}/{model.get('five', 0)}")
    png = await get_profile_png(model, quality_of(ev))
    if png:
        return await bot.send(MessageSegment.image(png))
    await bot.send("档案卡渲染失败，稍后再试")


@sv.on_fullmatch(("抽卡记录", "召唤记录", "记录抽卡"), block=True)
async def fgo_summon_record(bot: Bot, ev: Event):
    """默认 = 最近抽卡记录；年记录见 fgo年抽卡记录 / fgo2026抽卡记录。"""
    if _rate_limited(bot, ev):
        return
    await _send_recent_card(bot, ev)


@sv.on_fullmatch(("抽卡明细", "召唤明细"), block=True)
async def fgo_draw_ledger(bot: Bot, ev: Event):
    """fgo抽卡明细：逐池抽数 + 是否计入统计（默认最近 50 个池）。"""
    if _rate_limited(bot, ev):
        return
    await _send_draw_ledger(bot, ev)


@sv.on_fullmatch(("最近抽卡记录", "最近召唤记录"), block=True)
async def fgo_recent_record(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    await _send_recent_card(bot, ev)


@sv.on_fullmatch(("年抽卡记录", "年度抽卡记录", "当年抽卡记录"), block=True)
async def fgo_year_record(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    await _send_summon_card(bot, ev, mode="year")


@sv.on_fullmatch(("诊断", "自检"), block=True)
async def fgo_diag(bot: Bot, ev: Event):
    """出问题先发这个：数据版本 / 素材 / 渲染 / 账号状态。"""
    if _rate_limited(bot, ev):
        return
    from .core import diag, profile_store

    uid = profile_store.uid_of(ev.user_id)
    try:
        text = diag.report(uid, _session_left(str(ev.user_id)))
    except Exception as e:
        logger.warning(f"[FGOUID] 自检失败：{e}")
        return await bot.send("自检执行失败，把这条反馈给我：fgo问题 其他 自检失败")
    await bot.send(text)


@sv.on_fullmatch(("抽卡时间轴", "时间轴", "抽卡曲线"), block=True)
async def fgo_timeline(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from .core import profile_store, userprofile

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        return await bot.send("还没有你的账号数据。\n用 fgo导入 上传抓包数据，或 fgo登录 扫码授权。")
    from .core.account_card import reconcile as _reconcile

    # 优先用同步落盘的模型；旧 .userdata/raw 可能停留在上次扫码，会把时间轴拉回旧数据
    model = userprofile.load(uid) or _reconcile(userprofile_load(uid, "year"))
    if not model:
        return await bot.send("账号数据读取失败，请重新 fgo登录。")
    meta = userprofile.load_meta(uid) or {}
    if image_on(ev):
        try:
            from .core.timeline_card import get_timeline_png

            png = await asyncio.wait_for(
                get_timeline_png(model, meta, quality_of(ev)), timeout=45)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 时间轴渲染失败，降级文字：{e}")
    from .core.timeline import build as _tl

    data = _tl(model, meta)
    if not data:
        return await bot.send("还没有可用的抽卡数据，先 fgo刷新 一次")
    cum = data["cumulative"]
    lines = [f"抽卡时间轴（{data['span']}）",
             f"五星 {cum['five']:,} · 累计出货率 {cum['rate']:.2f}% · "
             f"近一年 {data['window_total']} 个"]
    for r in data["rows"][-6:]:
        if r["five"]:
            lines.append(f"· {r['month']}　{r['five']} 个五星")
    await bot.send("\n".join(lines))


async def _group_members(gid: str) -> dict[str, str]:
    """GsCore 记录的「在该群发过言的 QQ → QQ 昵称」——抽卡排行的成员来源。

    GsCore 没有群成员列表接口，``coreuser`` 是框架自己维护的用户表；
    插件不另存群成员关系，也拿不到从没和机器人互动过的潜水成员。
    """
    try:
        from gsuid_core.utils.database.models import CoreUser

        rows = await CoreUser.get_group_all_user(str(gid))
        out: dict[str, str] = {}
        for r in rows or []:
            qq = str(getattr(r, "user_id", "") or "")
            if qq:
                out[qq] = str(getattr(r, "user_name", "") or "")
        return out
    except Exception as e:
        logger.debug(f"[FGOUID] 读取群成员失败：{e}")
        return {}


@sv.on_command(("抽卡排行", "抽卡群排行"), block=True)
async def fgo_gacha_rank(bot: Bot, ev: Event):
    """本群抽卡排行：欧/非（本群出现过、总抽数 > 3000 的已绑定玩家）。"""
    if _rate_limited(bot, ev):
        return
    gid = str(getattr(ev, "group_id", "") or "")
    if not gid or gid in ("0", "None"):
        return await bot.send("抽卡排行是群聊功能，请在群里发送 fgo抽卡排行。")
    from .core import gacha_rank, gacha_rank_card, profile_store

    arg = (ev.text or "").strip()
    mode = "非" if "非" in arg else "欧"
    uid = profile_store.uid_of(ev.user_id)
    members = await _group_members(gid)
    me_qq = str(ev.user_id)
    sender = getattr(ev, "sender", None) or {}
    if isinstance(sender, dict):
        me_name = str(sender.get("nickname") or sender.get("card") or "")
    else:
        me_name = str(getattr(sender, "nickname", "")
                      or getattr(sender, "card", "") or "")
    # 首次触发的人 framework 可能还没入库，补上 QQ 昵称
    members[me_qq] = me_name or members.get(me_qq, "")
    data = gacha_rank.build(gid, mode=mode, me_uid=uid,
                            members=members, me_qq=me_qq)
    if not data.get("rows") or not image_on(ev):
        return await bot.send(gacha_rank.text(data))
    try:
        png = await asyncio.wait_for(
            gacha_rank_card.get_png(data, quality_of(ev)), timeout=75)
        if png:
            return await bot.send(MessageSegment.image(png))
    except Exception as e:
        logger.warning(f"[FGOUID] 抽卡排行渲染失败，降级文字：{e}")
    await bot.send(gacha_rank.text(data))


@sv.on_fullmatch(("全部抽卡记录", "全部召唤记录",
                  "fgo抽卡全部记录", "fgo召唤全部记录",
                  "fgo抽卡记录全部", "fgo召唤记录全部"), block=True)
async def fgo_summon_record_all(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    await _send_summon_card(bot, ev, mode="all")


@sv.on_fullmatch(("旅程记录", "旅程"), block=True)
async def fgo_journey(bot: Bot, ev: Event):
    """个人旅程：起点 / 从者 / 主线 / 冠位，数据来自上次登录快照。"""
    if _rate_limited(bot, ev):
        return
    from .core import profile_store, userprofile
    from .core.journey import text as journey_text

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        return await bot.send(
            "还没有你的账号数据。\n"
            "使用 fgo登录 扫码授权后即可生成旅程记录。")
    model = userprofile.load(uid)
    if not model:
        return await bot.send("账号数据读取失败，请重新 fgo登录。")
    meta = userprofile.load_meta(uid) or {}
    fallback = {"bond10": sum(1 for v in (meta.get("bonds") or {}).values()
                              if str(v).isdigit() and int(v) >= 10)}
    if image_on(ev):
        try:
            from .core.journey_card import get_journey_png

            png = await asyncio.wait_for(
                get_journey_png(model, quality_of(ev), fallback=fallback), timeout=60)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 旅程记录渲染失败，降级文字：{e}")
    await bot.send(journey_text(model, meta))


@sv.on_command(("年终总结", "年度总结"), block=True)
async def fgo_year_summary(bot: Bot, ev: Event):
    """年度抽卡回顾：只在新年窗口开放；可带年份查往年。"""
    if _rate_limited(bot, ev):
        return
    from .core import profile_store, userprofile, summary as summary_mod
    from .core.account_card import reconcile

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        return await bot.send(
            "还没有你的账号数据。\n"
            "使用 fgo登录 扫码授权后即可生成年度总结。")
    arg = (ev.text or "").strip()
    year = int(arg) if (arg.isdigit() and len(arg) == 4) else 0
    now = datetime.now()
    open_year = summary_mod.window_year(now)
    # 本年度总结未开放：即使显式写了今年也先出延期提示；往年照常查
    if year == now.year and not open_year:
        return await bot.send(summary_mod.release_notice(now))
    if not year:
        year = open_year
        if not year:
            return await bot.send(summary_mod.release_notice(now))
    model = reconcile(userprofile_load(uid, "year", year=year))
    if not model:
        return await bot.send("账号数据读取失败，请重新 fgo登录。")
    if int(model.get("year") or 0) != year:
        # 汇总档只留当前年度的模型；跨年时 save() 会把上一年存进 meta.prev_model
        from .core import userprofile as _up

        prev = (_up.load_meta(uid) or {}).get("prev_model") or {}
        if isinstance(prev, dict) and int(prev.get("year") or 0) == year:
            model = reconcile(prev)
        if int(model.get("year") or 0) != year:
            return await bot.send(
                f"没有 {year} 年的抽卡数据：游戏只在当年度同步时保留明细。\n"
                f"可以看今年的：fgo年终总结 {datetime.now().year}")
    data = summary_mod.build(model)
    if not data:
        return await bot.send(f"{year} 年没有可回顾的抽卡记录（或者这一年还没开始记录）。")
    data["_saved_at"] = int(model.get("_saved_at") or 0)
    if not data["_saved_at"]:
        data["_saved_at"] = int((userprofile.load_meta(uid) or {}).get("prev_saved_at") or 0)
    if image_on(ev):
        try:
            from .core.summary_card import get_summary_png

            png = await asyncio.wait_for(get_summary_png(data, quality_of(ev)), timeout=60)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 年终总结渲染失败，降级文字：{e}")
    await bot.send(summary_mod.text(data))


async def _send_recent_card(bot: Bot, ev: Event):
    """我的最近抽卡记录：只统计有逐抽记录的卡池。"""
    from .core import profile_store, userprofile
    from .core.recent_record import build, text as recent_text
    from .core.recent_record_card import get_png

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        return await bot.send(
            "还没有你的账号数据。\n"
            "使用 fgo登录 扫码授权后即可生成最近抽卡记录。")
    meta = userprofile.load_meta(uid) or {}
    model = userprofile.load(uid) or {}
    data = build(meta, model, uid)
    if not image_on(ev):
        return await bot.send(recent_text(data))
    saved_at = int((userprofile.info(uid) or {}).get("saved_at") or 0)
    png = await get_png(data, saved_at, quality_of(ev))
    if png:
        return await bot.send(MessageSegment.image(png))
    await bot.send(recent_text(data))


async def _send_draw_ledger(bot: Bot, ev: Event):
    """抽卡明细：有逐抽记录的池 + 是否计入统计 / 原因。"""
    from .core import profile_store, userprofile
    from .core.draw_ledger import DEFAULT_LIMIT, build, text as ledger_text
    from .core.draw_ledger_card import get_png

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        return await bot.send(
            "还没有你的账号数据。\n"
            "使用 fgo登录 扫码授权后即可查看抽卡明细。")
    meta = userprofile.load_meta(uid) or {}
    model = userprofile.load(uid) or {}
    data = build(meta, DEFAULT_LIMIT, uid, model)
    if not data.get("total"):
        return await bot.send(ledger_text(data))
    if not image_on(ev):
        return await bot.send(ledger_text(data))
    saved_at = int((userprofile.info(uid) or {}).get("saved_at") or 0)
    png = await get_png(data, saved_at, quality_of(ev))
    if png:
        return await bot.send(MessageSegment.image(png))
    await bot.send(ledger_text(data))


async def _send_summon_card(bot: Bot, ev: Event, mode: str = "year",
                            year: int | None = None):
    from .core import profile_store
    from .core.account_card import get_card_png, model_for, reconcile

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        return await bot.send(
            "还没有你的账号数据。\n"
            "使用 fgo登录 扫码授权后即可生成抽卡记录卡。")
    model = reconcile(userprofile_load(uid, mode, year))
    if not model:
        return await bot.send("账号数据读取失败，请重新 fgo登录。")
    try:
        from .core import userprofile as _up

        _sync = ((_up.load_meta(uid) or {}).get("sync") or {})
        _gaps = _sync.get("hist_gaps") or []
        if _sync.get("hist_incomplete") or _gaps:
            model["_incomplete"] = True
            model["_gap_days"] = int((_gaps[-1] or {}).get("days") or 0) if _gaps else 0
    except Exception:
        pass
    if year and str(model.get("year") or "") != str(year):
        # 老账号只存了当前年度模型，没有原始快照就无法还原指定年份
        return await bot.send(
            f"{year} 年没有可用的详细抽卡记录。\n"
            "· 当前年度：fgo年抽卡记录\n"
            "· 历史五星：fgo全部抽卡记录")
    if not image_on(ev):
        return await bot.send(_summon_text(model, mode))
    png = await get_card_png(model, quality_of(ev))
    if png:
        return await bot.send(MessageSegment.image(png))
    await bot.send(_summon_text(model, mode))


def userprofile_load(uid, mode: str = "year", year: int | None = None):
    from .core import userprofile
    from .core.account_card import card_model, load_payload
    import json as _json

    if mode == "all":
        from .core.account_card import build_all
        from .core.db import _conn

        stored = userprofile.load(uid)
        if not stored:
            return None
        meta = userprofile.load_meta(uid) or {}
        nums = (meta.get("sync") or {}).get("nums") or {}
        gtype = {}
        try:
            con = _conn()
            try:
                gtype = {int(r["id"]): dict(r) for r in con.execute(
                    "SELECT id,name,gacha_type,started_at,ended_at FROM gacha_names WHERE region='CN'")}
            finally:
                con.close()
        except Exception:
            gtype = {}
        from .core.account_card import apply_owned_counts, refresh_first_obtain

        # 老档案的 grid.ts 曾把图鉴 createdAt（实装日）当获得时间，读档时用 userSvt 覆盖
        base = dict(stored)
        usv = meta.get("usv_raw") or {}
        if usv:
            refresh_first_obtain(base, usv)
        return apply_owned_counts(build_all(base, nums, gtype),
                                  meta.get("coll_raw") or {})

    raw = Path(".userdata/raw") / str(uid)
    top = raw / "toplogin.json"
    if top.is_file():
        rep = _json.loads(top.read_text(encoding="utf-8"))
        hist = {}
        for f in sorted((raw / "hist").glob("*.json")):
            rows = _json.loads(f.read_text(encoding="utf-8"))
            if rows:
                hist[f.stem] = rows
        model = card_model(rep, hist, mode, year=year)
    else:
        model = userprofile.load(uid)
    model = _self_heal_bag(uid, model)
    try:
        from .core.account_card import apply_owned_counts

        meta = userprofile.load_meta(uid) or {}
        model = apply_owned_counts(model, meta.get("coll_raw") or {})
    except Exception:
        pass
    return model


def _self_heal_bag(uid, model):
    """老档案自愈：用 meta 里已存的抽数重算福袋次数/下限（口径改过，避免显示 ≥111）。

    只处理「本年度」的档案：往年总结是点开时按年份即时重建的，
    拿今年的累计抽数去自愈会串年份。
    """
    if not model:
        return model
    if int(model.get("year") or 0) != datetime.now().year:
        return model
    try:
        from .core import userprofile
        from .core.account_card import refresh_bag_stats

        meta = userprofile.load_meta(uid) or {}
        nums = (meta.get("sync") or {}).get("nums") or {}
        if nums:
            refresh_bag_stats(model, nums)
        usv = meta.get("usv_raw") or {}
        if usv:
            from .core.account_card import refresh_first_obtain

            refresh_first_obtain(model, usv)
        from .core.account_card import (refresh_monthly, refresh_new_cno,
                                        refresh_sources, refresh_usv_year,
                                        refresh_year_pool_draws)

        refresh_usv_year(model, meta)
        refresh_sources(model)
        refresh_new_cno(model)
        if nums:
            refresh_monthly(model, nums)
            refresh_year_pool_draws(model, nums)
    except Exception:
        pass
    return model


def _summon_text(model: dict, mode: str) -> str:
    head = f"{model['name']} Lv.{model['lv']} · UID {model['friend_code']}"
    stat = (f"总抽 {model['draws']:,} · 福袋 {model['bag_times']} 次 · "
            f"五星 {model['five_owned']}/{model['five']} · 出货率 {model['rate']:.2f}%")
    tail = f"平均 {model['avg']:.1f} 抽/五星 · {model['tier']}"
    names = "、".join(g["name"] for g in model["grid_year"][:12])
    title = "全部五星" if mode == "all" else f"{model['year']} 年五星"
    return f"{head}\n{stat}\n{tail}\n{title}：{names}"


@sv.on_fullmatch(("日历", "活动日历"), block=True)
async def fgo_calendar(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    items = official_calendar(60)
    if not items:
        return await bot.send(calendar_text())

    if image_on(ev):
        try:
            from .core.calendar_card import get_calendar_png

            png = await asyncio.wait_for(
                get_calendar_png(items, quality_of(ev)), timeout=40)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 日历卡渲染失败，改发文字：{e}")
    await bot.send(calendar_text())


@sv.on_fullmatch(("公告测试", "推送测试"), block=True)
async def fgo_notice_test(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    """把最近一条维护公告发到当前会话，用来确认推送链路。"""
    try:
        await asyncio.to_thread(news_mod.sync, 1)
    except Exception as e:
        logger.warning(f"[FGOUID] 公告测试同步失败：{e}")
    rows = news_mod.pending_maintenance(within_days=60)
    if not rows:
        con = news_mod._conn()
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM news WHERE kind='维护' ORDER BY ctime DESC LIMIT 1").fetchall()]
        con.close()
    if not rows:
        return await bot.send("还没抓到维护公告，稍后再试")
    item = rows[0]
    try:
        from .core.news_card import get_news_png

        png = await asyncio.wait_for(get_news_png(item, "std"), timeout=25)
        if png:
            return await bot.send(MessageSegment.image(png))
    except Exception as e:
        logger.warning(f"[FGOUID] 公告测试出图失败：{e}")
    await bot.send(f"【FGO 维护公告】{item['title']}\n维护日：{item.get('start_at', '')}")


async def fgo_set_notice(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    arg = (ev.text or "").strip()
    sub_type = "session" if getattr(ev, "user_type", "") == "group" else "single"
    if arg in ("开", "开启", "on", "1"):
        put(scope_of(ev), "notice", True)
        try:
            from gsuid_core.subscribe import gs_subscribe

            await gs_subscribe.add_subscribe(sub_type, NOTICE_TASK, ev)
        except Exception as e:
            logger.warning(f"[FGOUID] 订阅写入失败：{e}")
        return await bot.send("已订阅官网维护公告 ✅\n8-23 点每小时扫一次，只推维护，其他人发的活动公告不进推送")
    if arg in ("关", "关闭", "off", "0"):
        put(scope_of(ev), "notice", False)
        try:
            from gsuid_core.subscribe import gs_subscribe

            await gs_subscribe.delete_subscribe(sub_type, NOTICE_TASK, ev)
        except Exception as e:
            logger.warning(f"[FGOUID] 订阅删除失败：{e}")
        return await bot.send("已关闭维护公告推送 ✅")
    return await bot.send("用法：fgo设置 公告 开/关")

@sv.on_command(("我的羁绊", "羁绊一览", "羁绊查询"), block=True)
async def fgo_bond_level_list(bot: Bot, ev: Event):
    """我的羁绊：默认羁绊 10 及以上，按职阶筛选，全部只看前 150。

    名字用「我的羁绊」是为了不和「羁绊加成 / 羁绊礼装 / 羁绊户口」前缀撞车。
    """
    if _rate_limited(bot, ev):
        return
    from .core import bond_list, player_identity, profile_store, userprofile

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        return await bot.send(
            "还没有你的账号数据。\n"
            "使用 fgo登录 扫码授权后即可查看从者羁绊。")
    meta = userprofile.load_meta(uid) or {}
    if meta.get("bonds") is None:
        return await bot.send(
            "羁绊数据还没同步（这是新加的字段）。\n"
            "发一次 fgo刷新 就有了（增量同步，几秒到几十秒）。")
    arg = (ev.text or "").strip()
    cls_key, show_all = bond_list.parse_args(arg)
    if arg and not cls_key and not show_all:
        return await bot.send(
            f"没认出「{arg}」。\n"
            "用法：fgo我的羁绊 [职阶] [全部]\n"
            "· 职阶：剑 / 弓 / 枪 / 骑 / 术 / 杀 / 狂 / 盾 / 额外\n"
            "· 全部：看所有有羁绊记录的从者（最多前 150 位）\n"
            "例：fgo我的羁绊 术　／　fgo我的羁绊 狂 全部")
    saved_at = int((userprofile.info(uid) or {}).get("saved_at") or 0)
    prof = userprofile.load(uid) or {}
    owner = player_identity.build(prof, uid)
    model = bond_list.build(meta, cls_key, show_all, saved_at=saved_at, owner=owner)
    if not model.get("groups"):
        scope = f"{model.get('cls_cn')}职阶" if cls_key else ""
        if cls_key:
            return await bot.send(
                f"{scope}还没有羁绊 10 及以上的从者。\n"
                f"发 fgo我的羁绊 {model['cls_cn']} 全部 看该职阶全部。")
        return await bot.send(
            "还没有羁绊 10 及以上的从者。\n"
            "发 fgo我的羁绊 全部 看所有有羁绊记录的从者。")
    if image_on(ev):
        try:
            from .core.bond_list_card import get_bond_list_png

            q = quality_of(ev)
            # 头像是墙式排版，hd 的 PNG 能到 5MB+（base64 有截断风险），改同分辨率 WebP
            if q == "hd" and model["shown"] > 40:
                q = "std"
            png = await asyncio.wait_for(get_bond_list_png(model, q), timeout=60)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 从者羁绊卡渲染失败，降级文字：{e}")
    await bot.send(bond_list.text(model))


@sv.on_command(("我的从者", "我的百级从者"), block=True)
async def fgo_my_servants(bot: Bot, ev: Event):
    """我的从者 / 我的百级从者：百级从者等级卡（两条指令同输出）。"""
    if _rate_limited(bot, ev):
        return
    from .core import player_identity, profile_store, servant_levels, userprofile

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        return await bot.send(
            "还没有你的账号数据。\n"
            "使用 fgo登录 扫码授权后即可查看从者等级。")
    arg = (ev.text or "").strip()
    if arg:
        return await bot.send(
            "用法：fgo我的从者 ／ fgo我的百级从者\n"
            "两条指令同输出，只展示 100 级及以上的从者。")
    meta = userprofile.load_meta(uid) or {}
    if meta.get("usv_raw") is None:
        return await bot.send(
            "从者数据还没同步（这是新加的字段）。\n"
            "发一次 fgo刷新 就有了（增量同步，几秒到几十秒）。")
    saved_at = int((userprofile.info(uid) or {}).get("saved_at") or 0)
    prof = userprofile.load(uid) or {}
    owner = player_identity.build(prof, uid)
    model = servant_levels.build(meta, saved_at=saved_at, owner=owner)
    if not model.get("groups"):
        return await bot.send("还没有 100 级及以上的从者。")
    if image_on(ev):
        try:
            from .core.servant_levels_card import get_servant_levels_png

            q = quality_of(ev)
            if q == "hd" and model["shown"] > 40:
                q = "std"
            png = await asyncio.wait_for(get_servant_levels_png(model, q), timeout=60)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 从者等级卡渲染失败，降级文字：{e}")
    await bot.send(servant_levels.text(model))


# 「fgo 阵容 1001 6」这种前缀和指令之间多打一个空格的写法，GsCore 的指令匹配不认
# （它要求 fgo阵容 连着写），会落到通用检索然后静默。这里兜一层：按第一个词分发回
# 各自的处理函数，空格式写法也能用。
_SPACE_CMD = {
    "测试": "fgo_ping", "帮助": "fgo_help",
    "从者": "fgo_servant", "礼装": "fgo_ce", "御主衣服": "fgo_mystic",
    "活动": "fgo_event", "卡池": "fgo_gacha",
    "阵容": "fgo_teams", "配队": "fgo_teams", "队伍": "fgo_teams",
    "冠位下一页": "fgo_teams_next",
    "今日老公": "fgo_husband", "老公": "fgo_husband",
    "今日老婆": "fgo_waifu", "老婆": "fgo_waifu",
    "设置": "fgo_settings", "设置抽卡记录": "fgo_set_hist",
    "图鉴": "fgo_collection", "从者图鉴": "fgo_collection",
    "羁绊户口": "fgo_bond_rank_cmd", "户口": "fgo_bond_rank_cmd",
    "羁绊加成": "fgo_bond_bonus", "羁绊加成礼装": "fgo_bond_bonus",
    "羁绊礼装": "fgo_bond_ce", "羁绊礼装从者": "fgo_bond_ce",
    "问题": "fgo_feedback", "反馈": "fgo_feedback", "bug": "fgo_feedback",
    "问题列表": "fgo_feedback_list", "反馈列表": "fgo_feedback_list",
    "下载资源": "fgo_prewarm",
    "别名": "fgo_alias",
    "刷新": "fgo_refresh", "增量": "fgo_refresh",
    "登录": "fgo_login", "登陆": "fgo_login", "绑定": "fgo_login", "授权": "fgo_login",
    "确认": "fgo_login_confirm", "继续": "fgo_login_confirm",
    "登出": "fgo_logout", "解绑": "fgo_logout",
    "导入": "fgo_import", "导入数据": "fgo_import",
    "日常": "fgo_daily", "状态": "fgo_daily", "待办": "fgo_daily",
    "周常": "fgo_daily", "月常": "fgo_daily",
    "硬币": "fgo_coins", "币": "fgo_coins", "金币": "fgo_coins",
    "档案": "fgo_profile", "我的": "fgo_profile", "御主档案": "fgo_profile",
    "抽卡记录": "fgo_recent_record", "召唤记录": "fgo_recent_record",
    "记录抽卡": "fgo_recent_record",
    "抽卡明细": "fgo_draw_ledger", "召唤明细": "fgo_draw_ledger",
    "最近抽卡记录": "fgo_recent_record", "最近召唤记录": "fgo_recent_record",
    "年抽卡记录": "fgo_year_record", "年度抽卡记录": "fgo_year_record",
    "当年抽卡记录": "fgo_year_record",
    "诊断": "fgo_diag", "自检": "fgo_diag",
    "抽卡时间轴": "fgo_timeline", "时间轴": "fgo_timeline", "抽卡曲线": "fgo_timeline",
    "全部抽卡记录": "fgo_summon_record_all", "全部召唤记录": "fgo_summon_record_all",
    "年终总结": "fgo_year_summary", "年度总结": "fgo_year_summary",
    "旅程记录": "fgo_journey", "旅程": "fgo_journey",
    "日历": "fgo_calendar", "活动日历": "fgo_calendar",
    "公告测试": "fgo_notice_test", "推送测试": "fgo_notice_test",
    "我的羁绊": "fgo_bond_level_list", "羁绊一览": "fgo_bond_level_list",
    "羁绊查询": "fgo_bond_level_list",
    "我的从者": "fgo_my_servants", "我的百级从者": "fgo_my_servants",
    "我的硬币": "fgo_coins", "我的图鉴": "fgo_collection",
    "拉黑": "fgo_block", "屏蔽": "fgo_block",
    "解黑": "fgo_unblock", "解除屏蔽": "fgo_unblock",
    "黑名单": "fgo_block_list", "拉黑列表": "fgo_block_list",
}
_SPACE_TOKENS = sorted(_SPACE_CMD, key=len, reverse=True)


@sv.on_command(" ", block=False)
async def fgo_space_dispatch(bot: Bot, ev: Event):
    """兼容「fgo 指令 ...」（前缀后多一个空格）。

    只匹配「fgo 」开头的消息；长词优先，避免「我的羁绊」被「我的」抢走。
    """
    text = (ev.text or "").strip()
    if not text:
        return
    for token in _SPACE_TOKENS:
        if text != token and not text.startswith(token + " "):
            continue
        fn = globals().get(_SPACE_CMD[token])
        if fn is None:
            return
        ev.text = text[len(token):]
        try:
            ev.command = token
        except Exception:
            pass
        return await fn(bot, ev)
    # fgo 2026抽卡记录 / fgo 2027召唤记录：按年份的年记录
    m_year = re.match(r"^(20\d{2})(抽卡|召唤)记录$", text)
    if m_year:
        ev.text = text
        try:
            ev.command = text
        except Exception:
            pass
        return await _send_summon_card(bot, ev, mode="year", year=int(m_year.group(1)))
