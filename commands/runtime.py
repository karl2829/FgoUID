"""FGOUID — FGO 查询插件（GsCore 指令版）"""

import asyncio

import random

import re

import time

from datetime import date, datetime, timedelta

from pathlib import Path

from gsuid_core.bot import Bot

from gsuid_core.logger import logger

from gsuid_core.models import Event

from gsuid_core.segment import MessageSegment

from gsuid_core.sv import SV, Plugins

from ..core import aliases as alias_store

from ..core import db_update, import_meta, import_stage

from ..core import news as news_mod

from ..core import search as searcher

from ..core.card import render_cards

from ..core.ce_card import get_ce_png, load_details_for

from ..core import chaldea

from ..core.gacha_card import prewarm_banners

from ..core.fun import format_waifu, today_waifu

from ..core.help_card import get_help_png

from ..core.mystic_card import get_mystic_png

from ..core.settings import (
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

def lang_of(ev: Event) -> str:
    """当前会话的显示语言（zh / jp）。"""
    return str(all_of(scope_of(ev)).get("lang") or "zh")

from ..core.admin import admin_only, is_admin

from ..core.prewarm import (
    DEFAULT_BUDGET,
    DEFAULT_TIERS,
    FULL_TIERS,
    cached_mb as prewarm_cached_mb,
    clear_failed as prewarm_clear_failed,
    estimate_minutes as prewarm_estimate,
    is_done as prewarm_done,
    missing as prewarm_missing,
    run_all as prewarm_run_all,
    schedule_art_prefetch as prewarm_schedule_art,
    status as prewarm_status,
)

from ..core.db import (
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

PLUGIN_NAME = Path(__file__).resolve().parents[1].name
Plugins(name=PLUGIN_NAME, force_prefix=["fgo"], allow_empty_prefix=False)

_HANDLER_ORDER = [
    'fgo_ping',
    'fgo_bare',
    'fgo_help',
    'fgo_block',
    'fgo_unblock',
    'fgo_block_list',
    'fgo_allow_add',
    'fgo_allow_remove',
    'fgo_allow_list',
    'fgo_servant',
    'fgo_material_drop',
    'fgo_art',
    'fgo_gacha_expectation',
    'fgo_trait_index',
    'fgo_tokou_list',
    'fgo_ce',
    'fgo_mystic',
    'fgo_event',
    'fgo_gacha',
    'fgo_teams',
    'fgo_teams_next',
    'fgo_husband',
    'fgo_waifu',
    'fgo_settings',
    'fgo_set_hist',
    'fgo_collection',
    'fgo_bond_rank_cmd',
    'fgo_bond_bonus',
    'fgo_bond_ce',
    'fgo_strengthen_list',
    'fgo_strengthen_detail',
    'fgo_feedback',
    'fgo_feedback_list',
    'fgo_prewarm',
    'fgo_any',
    'fgo_alias',
    'fgo_refresh',
    'fgo_login',
    'fgo_login_confirm',
    'fgo_logout',
    'fgo_password_login',
    'fgo_import_file',
    'fgo_import',
    'fgo_daily',
    'fgo_coins',
    'fgo_profile',
    'fgo_summon_record',
    'fgo_draw_ledger',
    'fgo_recent_record',
    'fgo_year_record',
    'fgo_diag',
    'fgo_timeline',
    'fgo_gacha_rank',
    'fgo_summon_record_all',
    'fgo_journey',
    'fgo_year_summary',
    'fgo_annual_servant',
    'fgo_calendar',
    'fgo_notice_test',
    'fgo_bond_level_list',
    'fgo_my_servants',
    'fgo_my_items',
    'fgo_my_quests',
    'fgo_space_dispatch',
]


class _DeferredSV:
    """按原始注册顺序延迟登记 handler：模块按文档模块拆分，不改 GsCore 触发顺序。"""

    def __init__(self, target, order):
        self._target = target
        self._order = {name: i for i, name in enumerate(order)}
        self._seen = {}
        self._pending = []
        self._flushed = False

    def __getattr__(self, name):
        return getattr(self._target, name)

    def _decorator(self, method, *args, **kwargs):
        def deco(func):
            if self._flushed:
                raise RuntimeError("SV 已完成注册，不能再添加 handler")
            name = getattr(func, "__name__", "")
            if name not in self._order:
                raise RuntimeError(f"handler {name!r} 未登记在 _HANDLER_ORDER")
            sub = self._seen.get(name, 0)
            self._seen[name] = sub + 1
            self._pending.append((self._order[name], sub, method, args, kwargs, func))
            return func
        return deco

    def on_command(self, *args, **kwargs):
        return self._decorator("on_command", *args, **kwargs)

    def on_fullmatch(self, *args, **kwargs):
        return self._decorator("on_fullmatch", *args, **kwargs)

    def on_file(self, *args, **kwargs):
        return self._decorator("on_file", *args, **kwargs)

    def on_prefix(self, *args, **kwargs):
        return self._decorator("on_prefix", *args, **kwargs)

    def flush(self) -> None:
        missing = [name for name in self._order if name not in self._seen]
        if missing:
            raise RuntimeError(f"缺少 handler 注册：{missing}")
        for _, _, method, args, kwargs, func in sorted(self._pending, key=lambda x: (x[0], x[1])):
            getattr(self._target, method)(*args, **kwargs)(func)
        self._pending.clear()
        self._flushed = True


_real_sv = SV("FGO查询")
sv = _DeferredSV(_real_sv, _HANDLER_ORDER)


def flush_registrations() -> None:
    """由根 __init__.py 在全部模块 import 完后调用。"""
    sv.flush()

from ..core import blacklist as blacklist_mod  # noqa: E402

from ..core import servant_detail  # noqa: E402

blacklist_mod.bind(_real_sv)   # 黑名单直接写进 GsCore 的 SV 配置

HELP_IMG = Path(__file__).resolve().parents[1] / "assets" / "help.png"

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
    "fgo特性 / fgo特攻 / fgo立绘 / fgo素材 [常驻/活动/全部] / fgo从者素材 / fgo待强化 / fgo强化\n"
    "fgo抽卡期望 [四星]\n"
    "fgo羁绊加成 / fgo羁绊户口 / fgo别名\n"
    "— 阵容 / 个人 / 抽卡 —\n"
    "fgo阵容 [活动/关卡] [N] / fgo阵容配置 / fgo阵容 N操作\n"
    "fgo档案 / fgo周常 / fgo我的图鉴 / fgo我的羁绊 / fgo我的从者 / fgo我的百级从者 / fgo我的硬币 / fgo我的道具\n"
    "fgo从者素材规划 / fgo<从者>素材规划\n"
    "fgo抽卡记录 / fgo抽卡明细 / fgo全部抽卡记录 / fgo抽卡时间轴 / fgo抽卡排行（别名 fgo抽卡群排行）\n"
    "fgo旅程记录 / fgo年终总结 / fgo今日老婆\n"
    "— 登录 / 设置 —\n"
    "fgo导入 / fgo导入帮助 / fgo登录 → fgo确认 / fgo刷新 / fgo登出\n"
    "fgo活动 / fgo日历 / fgo卡池 / fgo设置 / fgo下载资源 / fgo诊断 / fgo测试"
)

try:
    from PIL import Image

    from gsuid_core.help.utils import register_help

    _emblem = Path(__file__).resolve().parents[1] / "assets" / "emblem.png"
    register_help(
        PLUGIN_NAME,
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
        prewarm_schedule_art(row["id"], region or region_of(ev))
        return
    await bot.send(format_servant(row))

async def _send_servant_detail(bot: Bot, ev: Event, row, mode: str,
                               set_no: int = 1, region: str | None = None) -> None:
    """发一张资料细分卡；出图关闭/失败回落文字。"""
    from ..core import servant_detail, servant_detail_card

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
    from ..core import servant_art, servant_art_card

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


async def _send_servant_material_card(bot: Bot, ev: Event, row, *,
                                      holdings: dict | None = None,
                                      owner: dict | None = None,
                                      saved_at: int = 0,
                                      personal: bool = False,
                                      warning: str = "") -> None:
    """发从者素材需求/规划卡；出图关闭/失败降级文字。不读快照，持有由调用方传入。"""
    from ..core import servant_material, servant_material_card

    try:
        model = servant_material.build(
            str(row["id"]), row=row, holdings=holdings, owner=owner,
            saved_at=saved_at, personal=personal, warning=warning)
    except servant_material.ServantMaterialError as e:
        return await bot.send(f"从者素材数据暂不可用：{e}")
    if model.get("missing"):
        return await bot.send("未找到该从者的素材需求数据。")
    if image_on(ev):
        try:
            png = await asyncio.wait_for(
                servant_material_card.get_png(model, quality_of(ev)), timeout=120)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[FGOUID] 从者素材卡渲染失败，降级文字：{e}")
    await bot.send(servant_material.format_text(model))

async def _send_art_arg(bot: Bot, ev: Event, arg: str,
                        region: str | None = None) -> None:
    if not arg:
        return await bot.send("用法：fgo立绘 <从者名/别名/编号>　例如 fgo立绘 摩根")
    rows = find_servants(arg)
    if not rows:
        return await bot.send(f"未找到从者：{arg}")
    await _send_servant_art(bot, ev, rows[0], region)

async def _send_trait_index_card(bot: Bot, ev: Event) -> None:
    from ..core import trait, trait_card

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
    from ..core import trait, trait_card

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
    from ..core import trait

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
    from ..core.parsing import parse_class_filter, split_class_filter

    rest, cls_key, cls_label = split_class_filter(arg)
    if not rest or (not cls_key and parse_class_filter(arg)):
        return await bot.send(
            "用法：fgo从者特性 <特性名> [职阶/分组]　"
            "例如 fgo从者特性 兽科 常规七骑")
    await _send_trait_members_arg(bot, ev, rest, cls_key, cls_label)

async def _send_tokou_index_card(bot: Bot, ev: Event) -> None:
    from ..core import tokou, tokou_card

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
    from ..core import tokou, tokou_card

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
    from ..core import tokou
    from ..core.parsing import split_class_filter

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
    from ..core import tokou, tokou_card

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
    from ..core import tokou

    raw = (arg or "").strip()
    if not raw:
        return await bot.send(
            "用法：fgo从者特攻对象 <从者> [特攻类别]　"
            "例如 fgo从者特攻对象 迦摩 / fgo从者特攻对象 阿尔托莉雅·卡斯特 混沌")
    rows = []
    category = None
    tokens = raw.split()
    if len(tokens) >= 2:
        cat = tokou.find_category(tokens[-1])
        if cat:
            rest = " ".join(tokens[:-1])
            rows = find_servants(rest)
            if rows:
                category = cat
    if not rows:
        rows = find_servants(raw)
    if not rows:
        return await bot.send(f"未找到从者：{raw}（可用「职阶 + 名称」区分重名）")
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
    from ..core import chaldea, teams_action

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
    from ..core import chaldea, teams_ui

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
    from ..core.db import find_servants

    parts = arg.split()
    if len(parts) < 2:
        return arg, ()
    # 职阶词（如「终章击退战 骑」的「骑」）不是从者名：不能被模糊搜索
    # 命中「骑士迪昂」而把活动+职阶拆成「活动 + 从者」，否则排期变体会丢失。
    from ..core import chaldea as _ch
    from ..core import parsing as _parsing

    if _parsing.parse_class_filter(parts[-1]) is not None:
        return arg, ()
    svts = find_servants(parts[-1])
    names = {r["name"] for r in svts} if svts else set()
    if len(names) == 1:
        head = " ".join(parts[:-1]).strip()
        if head:
            pick = searcher.pick_default_row("servant", svts) or svts[0]
            return head, (int(pick["id"]),)
    return arg, ()

async def _teams_for(bot: Bot, ev: Event, qpart: str, svt_ids: tuple = (),
                     per_page: int | None = None):
    """把「关卡/活动关键词」解析成关卡再查阵容；解析不了返回 False。"""

    spec = chaldea.parse_quest_spec(qpart)
    if spec:
        await _teams_query(bot, ev, spec[0], spec[1], svt_ids, per_page=per_page)
        return True

    from ..core import chaldea as _ch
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
    gq = await asyncio.to_thread(chaldea.grand_quest, qpart)
    if gq:
        await _teams_query(bot, ev, int(gq["qid"]), None, svt_ids,
                           preview=bool(gq.get("preview")))
        return True

    # 国服还没有的活动（未来活动名）→ 走日服前瞻
    nxt = await asyncio.to_thread(chaldea.search_next_quests, qpart)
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
    from ..core import chaldea, quest_config_card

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
        from ..core.waifu_card import get_waifu_png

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

async def _settings_dispatch(bot: Bot, ev: Event, arg: str):
    """把「fgo设置 <项> <值>」转给对应的子处理函数（旧单指令共用同一套实现）。"""
    import copy
    from .settings import fgo_set_hist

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

_bg_tasks: set[asyncio.Task] = set()

_PREWARM_TASK: "asyncio.Task | None" = None


def is_prewarm_running() -> bool:
    return bool(_PREWARM_TASK and not _PREWARM_TASK.done())


def start_prewarm(tiers: tuple, budget: int, bot: Bot | None = None):
    """启动一个后台预热任务；已有任务在跑时返回 None。"""
    global _PREWARM_TASK
    if is_prewarm_running():
        return None
    task = asyncio.create_task(_prewarm_job(bot, tiers, budget))
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)
    _PREWARM_TASK = task
    return task


async def _prewarm_job(bot: Bot | None, tiers: tuple, budget: int) -> None:
    """后台连续下载热点素材；有 bot 时汇报一条结果，自动任务写日志。"""
    try:
        r = await prewarm_run_all(tiers=tiers, time_budget=budget)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[FGOUID] 素材下载中断：{e}")
        if bot is not None:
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
        lines.append(f"素材已全部就绪（{st['files_total']} 个文件）。")
    lines.append(f"缓存 {prewarm_cached_mb()}MB。")
    text = "\n".join(lines)
    if bot is None:
        logger.info(f"[FGOUID] {text.replace(chr(10), ' ')}")
        return
    for _ in range(2):
        try:
            await bot.send(text)
            return
        except Exception:
            pass


async def _prewarm_baseline_tick() -> None:
    """启动/定时对账：T0+T1 缺文件就低优先级自动补齐，不依赖管理员记得发指令。"""
    try:
        st = prewarm_status(DEFAULT_TIERS)
        if st["files_pending"] <= 0 or is_prewarm_running():
            return
        if start_prewarm(DEFAULT_TIERS, DEFAULT_BUDGET, None) is not None:
            logger.info(f"[FGOUID] 自动补齐 T0+T1 素材：{st['files_pending']} 个文件待下载")
    except Exception as e:  # noqa: BLE001
        logger.debug(f"[FGOUID] 自动补齐素材跳过：{e}")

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
            from ..core.bond_card import get_bond_png, get_class_png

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
    from ..core.bond_card import CLS_ORDER
    from ..core.db import bond_bonus_by_class, bond_bonus_one, bond_bonus_servants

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
            from ..core.db import svt_cond_form_label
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

from ..core.parsing import (  # noqa: E402  参数解析抽到 core/parsing.py，便于单测
    NORMAL7,
    alias_parse as _alias_parse,
    bond_ce_lookup as _bond_ce_lookup,
    bond_parse as _bond_parse,
)

async def _bond_rank_impl(bot: Bot, ev: Event, arg: str = ""):
    """按「能吃几张羁绊加成礼装」给从者排序；带职阶就是该职阶全量。"""
    from ..core import bond_rank, bond_rank_card

    # 空 = 默认展示前 15 组；数字 = 户口数量；职阶/EX1/EX2 可加数量
    cls_key, count, top, err = bond_rank.parse_query(arg)
    if err:
        # 不是职阶/户口数查询时，按从者名/别名反查户口
        rows = bond_rank.resolve_servant(arg)
        if rows:
            exact = [r for r in rows if str(r.get("name") or "") == arg]
            if exact:
                rows = exact
            row = searcher.pick_default_row("servant", rows) or rows[0]
            model = bond_rank.servant_model(int(row["id"]))
            if not model.get("combos"):
                return await bot.send(
                    f"「{row.get('name') or arg}」没有命中任何羁绊加成礼装（0 户口）。")
            if image_on(ev):
                png = await bond_rank_card.get_png(model, quality_of(ev))
                if png:
                    return await bot.send(MessageSegment.image(png))
            return await bot.send(bond_rank.servant_text(model))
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

async def _feedback_list(bot: Bot, ev: Event):
    from ..core import feedback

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

async def _db_update_tick(force: bool = False) -> None:
    """检查 GitHub Releases 的运行时 DB；失败只保留旧库，不影响查询。

    具体是否到点由 core/db_update.py 决定（20:00–20:40 发布窗口每 5 分钟、
    窗口外每小时、失败 10/20/30 分钟退避）；启动时 force 立即检查。
    """
    if not force:
        await asyncio.sleep(random.uniform(0, 60))   # 抖动，避免多台机器人同时打 GitHub
    try:
        r = await asyncio.to_thread(db_update.check_and_update, force=force)
        if r.get("updated"):
            logger.info(f"[FGOUID] 运行时 DB 已更新到 {r.get('db_version')}")
        elif r.get("error"):
            logger.debug(f"[FGOUID] 运行时 DB 更新未完成：{r.get('error')}")
    except Exception as e:  # noqa: BLE001
        logger.debug(f"[FGOUID] 运行时 DB 更新跳过：{e}")


async def _startup_prewarm() -> None:
    task = asyncio.create_task(_db_update_tick(force=True))
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)
    try:
        await prewarm_banners(12)
    except Exception as e:
        logger.debug(f"[FGOUID] 卡池横幅预热跳过：{e}")
    await _prewarm_baseline_tick()

try:
    from gsuid_core.server import on_core_start

    @on_core_start(priority=30)
    async def _fgouid_core_start() -> None:
        asyncio.create_task(_startup_prewarm())
        _register_jobs()
except Exception as e:  # 老版本 core 没有这个钩子就跳过
    logger.debug(f"[FGOUID] on_core_start 不可用：{e}")

TYPE_WORDS = {
    "从者": "servant", "servant": "servant",
    "礼装": "ce", "ce": "ce", "概念礼装": "ce",
    "御主衣服": "mystic", "mystic": "mystic", "魔术礼装": "mystic", "衣服": "mystic",
}

KNOWN_SUBCOMMANDS = (
    "确认", "继续", "登录确认", "登出", "解绑", "刷新", "增量", "登陆", "登陆确认",
    "从者", "礼装", "活动", "卡池", "御主衣服", "素材", "刷素材", "测试", "帮助", "导入", "导入帮助",
    "导入教程", "导入说明", "今日老婆", "老婆",
    "每日一抽", "一抽", "抽卡", "图鉴", "下载资源", "设置", "别名", "羁绊", "立绘",
    "特性", "特攻", "抽卡期望",
    "最近抽卡记录", "最近召唤记录", "抽卡明细", "召唤明细",
    "年抽卡记录", "年度抽卡记录", "当年抽卡记录",
    "我的羁绊", "羁绊户口", "我的从者", "我的百级从者", "我的硬币", "我的图鉴",
    "抽卡排行", "抽卡群排行",
)

async def _reply_matches(bot: Bot, ev: Event, query: str, matches,
                         set_no: int = 1, region: str | None = None) -> None:
    """多命中不再列候选：按类型优先 + 本体优先取默认，直接出对应卡。"""
    picked = searcher.pick_default(matches)
    if not picked:
        return
    etype, row = picked
    if etype == "servant":
        return await send_servant_card(bot, ev, row, set_no=set_no, region=region)
    if etype == "ce":
        return await send_ce_card(bot, ev, row)
    return await send_mystic_card(bot, ev, row)

async def _alias_query(bot: Bot, ev: Event, name: str):
    """某个条目有哪些叫法（卡片）。别名库全机器人共用。"""
    from ..core import alias_card
    from ..core import aliases as alias_store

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
    picked = searcher.pick_default(matches)
    if not picked:
        return await bot.send(
            f"没找到「{name}」\n"
            "· 先确认名字对不对：fgo从者 <名称>\n"
            "· 加别名：fgo别名 添加 <名称> <叫法>")
    etype, row = picked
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
            from ..core.news_card import get_news_png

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

    try:
        scheduler.add_job(
            _prewarm_baseline_tick, "interval", hours=6,
            id="FGOUID_prewarm_baseline", replace_existing=True,
            max_instances=1, coalesce=True, misfire_grace_time=600,
        )
        logger.info("[FGOUID] 已注册定时任务：T0+T1 素材自动补齐（每 6 小时）")
    except Exception as e:
        logger.warning(f"[FGOUID] 预热自动补齐任务注册失败：{e}")

    try:
        scheduler.add_job(
            _db_update_tick, "interval", minutes=5,
            id="FGOUID_db_update", replace_existing=True,
            max_instances=1, coalesce=True, misfire_grace_time=300,
        )
        logger.info("[FGOUID] 已注册定时任务：运行时 DB 自动更新（发布窗口每 5 分钟 / 窗口外每小时 / 失败退避）")
    except Exception as e:
        logger.warning(f"[FGOUID] 运行时 DB 自动更新任务注册失败：{e}")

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
    from ..core import hist_store, userprofile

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
                                  "incomplete": hist_store.is_incomplete(sync),
                                  "at": int(time.time())}
            # 年度聚合：已结束的年份生成一份快照（先生成、后裁剪的顺序见下）
            from ..core import game_year as _game_year, recent_record as _recent

            year_agg = dict(meta.get("year_agg") or {})
            starts = _game_year.newyear_starts()
            cur_year = _game_year.current_year(starts=starts)
            years = set()
            for rows in full.values():
                for r in rows:
                    y = _recent.year_of(hist_store._row_key(r)[2], starts)
                    if y:
                        years.add(y)
            for y in sorted(years):
                if 0 < y < cur_year and str(y) not in year_agg:
                    try:
                        year_agg[str(y)] = _recent.year_summary(
                            {"sync": {**sync, "hist": full}}, y, starts=starts)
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
    from ..core.daily import build_daily, servant_coins

    meta = {"pools": pools}
    try:
        meta["daily"] = build_daily(rep)
    except Exception:
        meta["daily"] = {}
    try:
        meta["coins"] = servant_coins(rep)
    except Exception:
        meta["coins"] = []
    # 持有道具原始数量（只存 >0）：fgo我的道具用；旧档缺字段需 fgo刷新/重新登录/导入
    try:
        from ..core.item_list import extract_items_raw

        meta["items_raw"] = extract_items_raw(rep)
    except Exception:
        pass
    # 通关次数排行（只存总数 + 前 20 条 id/次数）：fgo我的通关用；旧档缺字段需 fgo刷新/重新登录/导入
    try:
        from ..core.quest_clear import extract_quest_clear

        meta["quest_clear"] = extract_quest_clear(rep)
    except Exception:
        pass
    # 持有从者（userSvt）的原始时间字段留档：这个表的 updatedAt 会变
    # （孔明就是 createdAt 2016-10-15 / updatedAt 2017-06-10），
    # 用来判断「某只在某个时间点是不是又被抽到过」
    try:
        from ..core.usv import merge_rows

        meta["usv_raw"] = merge_rows(rep.get("userSvt") or [])
    except Exception:
        pass
    # 从者羁绊等级（userSvtCollection.friendshipRank）与突破次数
    # （friendshipExceedCount）：普通上限 = 10 + 次数；玛修按 5 + 次数；最高 16。
    # 「fgo我的羁绊」用。
    # 只存 rank > 0 的，0 就是没养过；一次同步一份，几十 KB。
    try:
        bonds = {}
        bonds_exceed = {}
        for r in rep.get("userSvtCollection") or []:
            try:
                sid = int(r["svtId"])
                rank = int(r.get("friendshipRank") or 0)
            except (TypeError, ValueError, KeyError):
                continue
            if rank > 0:
                bonds[str(sid)] = rank
                raw_ex = r.get("friendshipExceedCount")
                if raw_ex is not None:
                    try:
                        bonds_exceed[str(sid)] = max(0, int(raw_ex or 0))
                    except (TypeError, ValueError):
                        pass
        meta["bonds"] = bonds
        if bonds_exceed:
            meta["bonds_exceed"] = bonds_exceed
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
            from ..core import snapshot as _snap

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
    from ..core import login as fgo_login_core, userprofile
    from ..core.account_card import card_model

    rep, usk = await fgo_login_core.top_login(sess, usk)
    fgo_uid = int((rep.get("userGame") or [{}])[0].get("userId") or sess.get("sguid") or 0)
    region = str(sess.get("region") or "")
    account = userprofile.account_key(region, fgo_uid) if fgo_uid else ""
    if account:
        _SYNCING_UIDS.add(account)
    try:
        old = userprofile.load_meta(account) if account else {}
        old_model = userprofile.load(account) if account else None
        sync_old = old.get("sync") or {}
        known_nums = sync_old.get("nums") or {}
        known_hist = sync_old.get("hist") or {}
        base_old = sync_old.get("hist_base") or {}
        repair_ids: set[int] = set()
        from ..core import hist_store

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
                from ..core.db import _conn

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
        friend_ids = fgo_login_core.friend_point_ids()
        known_seen = {k: v for k, v in known_seen.items()
                      if str(k) not in friend_ids}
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
            # 旧混池/越界基线：即使 num 没变也必须重拉并替换该池历史
            repair_ids = {
                int(pid) for pid in hist_store.pools_needing_repair(
                    known_hist, live, base_old)
                if int(pid) in live and live[int(pid)] > 0
            }
            if repair_ids:
                todo |= repair_ids
                logger.info(f"[FGOUID] 历史污染修复：重拉 {len(repair_ids)} 个池（卡行 > 抽数）")
            if todo:
                fresh, usk, handled = await fgo_login_core.fetch_histories(
                    sess, rep, usk, only=todo, progress=progress)
        else:
            # 首次：边界由游戏返回的时间戳决定（探针池 / 已存历史），不写死天数
            cutoff = fgo_login_core.retention_cutoff(known_hist)
            fresh, usk, handled = await fgo_login_core.fetch_histories(
                sess, rep, usk, since=cutoff, progress=progress)

        nums = {str(int(r["gachaId"])): int(r.get("num") or 0)
                for r in (rep.get("userGacha") or [])}
        old_full = {pid: fgo_login_core.expand(rows) for pid, rows in known_hist.items()}
        now = int(time.time())
        # 旧版 hist_gaps 未排除友情点，整批作废；新版按 GAP_VER 保留
        gaps = hist_store.visible_gaps(sync_old)
        base = dict(sync_old.get("hist_base") or {})
        seen = dict(known_seen)
        last_sync_at = int(sync_old.get("at") or 0)
        gap_days = max(0, (now - last_sync_at) // 86400) if last_sync_at else 0
        prev_nums = sync_old.get("nums") or {}
        total_grew = True
        if last_sync_at and prev_nums:
            total_grew = hist_store.draws_grew(prev_nums, nums, friend_ids)
        missing: dict[str, int] = {}
        replace_pids: set[str] = set()
        if keep_hist:
            merged, hist_info = hist_store.merge_hist(old_full, fresh)
            if repair_ids:
                replace_pids = hist_store.apply_repairs(merged, fresh, repair_ids)
                # 没拉到干净新行的脏池不推进 seen、保留旧数据，下次同步再试
                for pid in repair_ids:
                    if str(pid) not in replace_pids:
                        handled.discard(int(pid))
                if replace_pids:
                    hs, he, hn = hist_store._rows_range(merged)
                    hist_info.update({"start": hs, "end": he, "pools": len(merged),
                                      "rows": hn})
            missing = hist_store.missing_draws(
                known_seen, nums, fresh, last_sync_at, ignore_ids=friend_ids)
            # 抽卡总数没有增长（完全没抽 / 只抽了友情点）：即使断档也不记缺口
            if last_sync_at and not total_grew:
                missing = {}
            # 上次没见过、这次拉不到任何卡行的池：如果又隔了超过保留期，
            # 说明期间抽过但记录已经过期，按缺口计。
            if last_sync_at and gap_days > hist_store.GAP_DAYS and total_grew:
                for pid in handled:
                    if str(pid) in friend_ids:
                        continue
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
                if pid not in base or pid in replace_pids:
                    # 首次抓到这个池 / 修复替换后：以当前 num/卡行重建完整性基线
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
        # 同步是“重新生成 meta”：保留旧年度的 snapshots/year_agg/prev_saved_at，
        # 否则跨年首次同步会把上一年度快照和年度聚合冲掉。
        from ..core import snapshot as _snap_meta

        meta = _snap_meta.carry_forward(old, meta)
        # 年终总结手动指定的年度从者：同步只更新快照，不清掉用户选择
        if isinstance(old.get("annual_servant"), dict):
            meta["annual_servant"] = old["annual_servant"]
        # 旅程记录：持有/百级要把灵基保管室并进来，主线要 userQuest；统一在同步时算好。
        try:
            from ..core import journey as journey_mod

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
            "hist_gap_ver": hist_store.GAP_VER if keep_hist
                            else int(sync_old.get("hist_gap_ver") or 0),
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
        # 跨年后首次同步的新用户没有上一游戏年度归档：若正处于年终窗口，
        # 用本次完整 topLogin 补建上一游戏年度模型（下次就能直接看年终总结）。
        try:
            from ..core import summary as _summary_mod
            from ..core import game_year as _game_year

            open_year = _summary_mod.window_year()
            if open_year and open_year == _game_year.current_year() - 1:
                prev = meta.get("prev_model") or {}
                old_year = int((old_model or {}).get("year") or 0)
                # 旧模型是目标年度时交给 userprofile.save 归档；旧模型更早时
                # 不能补建，否则 save() 会用更早的 prev_model 覆盖这次补建。
                if int(prev.get("year") or 0) != open_year and (
                        old_model is None or old_year > open_year):
                    prev_model = card_model(rep, merged, "year",
                                            snapshots=(meta.get("snapshots") or {}),
                                            year=open_year)
                    if int(prev_model.get("year") or 0) == open_year:
                        tmp = dict(prev_model)
                        tmp.pop("_saved_at", None)
                        meta["prev_model"] = tmp
                        meta["prev_saved_at"] = int(time.time())
        except Exception as e:
            logger.warning(f"[FGOUID] 上一年度模型补建失败：{e}")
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

async def _refresh_job(bot: Bot, ev: Event, info: dict, account: str | None,
                       region: str, quality: str) -> None:
    """刷新同步（后台任务）：进度每 100 池报一次，与登录同步保持一致。"""
    from ..core import profile_store, userprofile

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
        from ..core import self_login

        self_login.set_game_uid(ev.user_id, fgo_uid)
        if not account:
            account = userprofile.account_key(region, fgo_uid)
            profile_store.bind(ev.user_id, fgo_uid, region)
        elif ":" not in account and region:
            # 旧版裸 UID 绑定：借本次已知区服升级
            account = userprofile.account_key(region, account)
            profile_store.bind(ev.user_id, fgo_uid, region)
        userprofile.save(account, model, meta)
        _schedule_year_rebuild(account)
        _save_session(ev.user_id, info["sess"], latest_usk)
        region_cn = {"android": "安卓", "ios": "苹果", "uo": "渠道"}.get(region, region)
        await bot.send(f"刷新完成（{region_cn}区）：{model['five_owned']} 骑五星 · {get_year_span(model)}")
        try:
            from ..core.recent_record import cap_warning_text
            cap_note = cap_warning_text(meta)
        except Exception:
            cap_note = ""
        if cap_note:
            await bot.send(cap_note)
        if image_on(ev):
            from ..core.recent_record import build as _recent_build, text as _recent_text
            from ..core.recent_record_card import get_png as _recent_png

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
            from ..core import self_login

            if self_login.available(ev.user_id):
                await bot.send("游戏把会话踢下线了，再发一次 fgo刷新 会自动续期。")
            else:
                await bot.send("登录会话失效了（游戏会定期踢下线），需要重新 fgo登录 一次。")
        else:
            await bot.send("刷新失败，稍后再试；一直失败就重新 fgo登录 一次。")
    finally:
        lock.release()

_LOGIN_LOCK: dict[str, float] = {}

_LOGIN_TASKS: set[str] = set()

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

_REBUILD_TASKS: set = set()
_REBUILD_ACTIVE: set[str] = set()

def _schedule_year_rebuild(account) -> None:
    """首次接入/旧档补跑：后台生成年度历史重建侧车，不阻塞登录。"""
    if not account:
        return
    key = str(account)
    if key in _REBUILD_ACTIVE:
        return
    try:
        from ..core import year_rebuild
        if not year_rebuild.needs_rebuild(key):
            return
    except Exception:
        return
    _REBUILD_ACTIVE.add(key)

    async def _run():
        try:
            data = await asyncio.to_thread(year_rebuild.build_for_account, key)
            if data is not None:
                logger.info(
                    "[FGOUID] 年度历史重建完成："
                    f"锚定 {data.get('totals', {}).get('anchored_servants', 0)} 只，"
                    f"确认 {data.get('totals', {}).get('confirmed', 0)}，"
                    f"推定 {data.get('totals', {}).get('inferred', 0)}，"
                    f"未定位 {data.get('totals', {}).get('unlocated', 0)}")
        except Exception as e:
            logger.warning(f"[FGOUID] 年度历史重建失败：{e}")
        finally:
            _REBUILD_ACTIVE.discard(key)

    task = asyncio.create_task(_run())
    _REBUILD_TASKS.add(task)
    task.add_done_callback(_REBUILD_TASKS.discard)

_PENDING_CONFIRM: dict[str, float] = {}

CONFIRM_TTL = 300

LOGIN_COOLDOWN = 3600          # 1 小时只允许扫码登录 1 次

SESSION_TTL = 3300             # 会话可用 55 分钟

def _sess_file(qq: str):
    from ..core import store

    d = store.data_dir() / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^0-9A-Za-z._-]", "_", str(qq)).strip(".") or "_"
    return d / f"{safe}.json"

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
        from ..core import atomic

        f = _sess_file(qq)
        atomic.write_text(f, _json.dumps(info, ensure_ascii=False))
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
    from ..core import self_login

    return self_login.remember_allowed(qq)

def self_login_remember(qq: str, bili_uid: str, access_key: str,
                        uname: str, region: str) -> None:
    from ..core import self_login

    self_login.remember(qq, bili_uid, access_key, uname, region)

async def _renew_self_session(qq: str, account: str | int | None) -> dict | None:
    """自用登录：本机存了 access_key 时，会话过期可免扫码续期；没配置返回 None。

    只有部署者用 tools/self_login.py 存过凭据才会生效，普通用户永远不会走到这里。
    """
    from ..core import self_login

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

async def _login_sync_job(bot: Bot | None, ev: Event | None, qq: str, sess: dict,
                          region_cn: str, quality: str) -> None:
    """登录后的同步：独立任务跑，避免被消息处理超时/断线取消。

    bot 可为 None（账号密码网页登录没有聊天事件）：此时只同步落盘、不发消息。
    """
    from ..core import profile_store, userprofile
    from ..core.account_card import get_card_png

    async def _send(payload):
        if bot is None:
            return
        try:
            await bot.send(payload)
        except Exception:
            pass

    global _SYNC_QUEUE
    lock = _sync_lock()
    queued = lock.locked()
    if queued:
        pos = _SYNC_QUEUE + 1
        await _send(f"登录成功。当前有账号正在同步，你排第 {pos} 位，"
                       f"预计等待 {pos * 2} 分钟左右，轮到你我会直接发卡片")
    else:
        await _send("登录成功，开始同步抽卡数据（首次约 1~3 分钟）")
    _SYNC_QUEUE += 1
    await lock.acquire()
    _SYNC_QUEUE = max(_SYNC_QUEUE - 1, 0)
    try:
        if queued:
            await _send("轮到你了，开始同步…")

        last_note = 0

        async def _prog(done: int, total: int, got: int):
            nonlocal last_note
            if done in (total,) or done % 100 == 0:
                logger.info(f"[FGOUID] 同步进度 {done}/{total}，已取 {got} 个卡池")
            # 每 100 个池给用户报一次进度，避免「同步半天没动静」
            if total >= 100 and done - last_note >= 100:
                last_note = done
                try:
                    await _send(f"同步中… {done}/{total}（已取 {got} 个卡池）")
                except Exception:
                    pass

        rep, model, meta, latest_usk = await _sync_account(sess, _prog)
        fgo_uid = int((rep.get("userGame") or [{}])[0].get("userId") or sess["sguid"])
        from ..core import self_login

        self_login.set_game_uid(qq, fgo_uid)
        region = str(sess.get("region") or "")
        account = userprofile.account_key(region, fgo_uid)
        userprofile.save(account, model, meta)
        _schedule_year_rebuild(account)
        profile_store.bind(qq, fgo_uid, region)
        _save_session(qq, sess, latest_usk)
        _LOGIN_LOCK[qq] = time.time()          # 全部成功后才计冷却
        await _send(f"同步完成（{region_cn}区）：{model['five_owned']} 骑五星 · "
                       f"已导出全部抽卡记录")
        try:
            from ..core.recent_record import cap_warning_text
            cap_note = cap_warning_text(meta)
        except Exception:
            cap_note = ""
        if cap_note:
            await _send(cap_note)
        if model.get("_no_hist"):
            await _send(
                "ℹ️ 这次没取到逐抽记录：游戏端只保留最近约 60 天的抽卡明细。\n"
                "五星总数、图鉴、出货率仍然准确。")
        # 登录后默认展示「全部抽卡记录」（按五星获得时间平铺）
        try:
            all_model = userprofile_load(account, "all") or model
        except Exception:
            all_model = model
        card = await get_card_png(all_model, quality)
        if card:
            await _send(MessageSegment.image(card))
    except asyncio.CancelledError:
        logger.warning(f"[FGOUID] 登录同步被取消（连接中断？）：qq={qq}")
        try:
            await _send("同步被中断了（连接波动）。数据没丢，发 fgo刷新 可以继续。")
        except Exception:
            pass
        raise
    except Exception as e:
        logger.exception(f"[FGOUID] 登录同步失败：{e}")
        if "SessionExpired" in type(e).__name__ or "resCode 88" in str(e):
            _drop_session(qq)
            await _send("游戏会话没建立成功（可能被其它端顶掉），请重新 fgo登录。")
        else:
            await _send("同步出错了，发 fgo刷新 可以重试；一直失败就重新 fgo登录。")
    finally:
        lock.release()
        _LOGIN_TASKS.discard(qq)

def get_year_span(model: dict) -> str:
    return f"{model.get('year', '')} 年记录"

async def _wait_scan(ticket: str, timeout: int = 150):
    """轮询扫码状态，成功返回 (uid, nickname, access_key)。"""
    from ..core import login as fgo_login_core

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

async def _coins_impl(bot: Bot, ev: Event, arg: str | None):
    from ..core import player_identity, profile_store, userprofile
    from ..core.account_card import CLASS_CN
    from ..core.coins_card import get_coins_png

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
        from ..core.db import find_servants

        by_sid = {r["svt_id"]: r for r in rows}
        svt_rows = find_servants(arg)
        hit = [by_sid[int(r["id"])] for r in svt_rows if int(r["id"]) in by_sid]
        if not svt_rows and not hit:
            hit = [r for r in rows if arg in r["name"]]
        if not svt_rows and not hit:
            return await bot.send(
                f"没有找到「{arg}」的从者币记录。\n"
                "用法：fgo我的硬币 ／ fgo我的硬币 四星 ／ fgo从者币 <职阶> <从者名>")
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

async def _send_recent_card(bot: Bot, ev: Event):
    """我的最近抽卡记录：只统计有逐抽记录的卡池。"""
    from ..core import profile_store, userprofile
    from ..core.recent_record import build, text as recent_text
    from ..core.recent_record_card import get_png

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
    from ..core import profile_store, userprofile
    from ..core.draw_ledger import DEFAULT_LIMIT, build, text as ledger_text
    from ..core.draw_ledger_card import get_png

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
    from ..core import profile_store
    from ..core.account_card import get_card_png, model_for, reconcile

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        return await bot.send(
            "还没有你的账号数据。\n"
            "使用 fgo登录 扫码授权后即可生成抽卡记录卡。")
    model = reconcile(userprofile_load(uid, mode, year))
    if not model:
        return await bot.send("账号数据读取失败，请重新 fgo登录。")
    if mode != "all" and year:
        try:
            # 2026 是条件硬证据：有完整 2026 模型时也按规则补福袋/歪池，
            # 但宁可保留其已确认卡片；2027 新用户没有 2026 模型时走推断。
            need_hist = (int(model.get("year") or 0) != int(year)
                         or int(year) == 2026)
            if need_hist:
                from ..core import year_rebuild as _year_rebuild

                rb = _year_rebuild.load(uid)
                if rb and str(int(year)) in (rb.get("years") or {}):
                    from ..core import userprofile as _profile

                    meta = _profile.load_meta(uid) or {}
                    model = _year_rebuild.history_model(model, rb, int(year),
                                                        meta=meta)
        except Exception:
            pass
    if mode != "all":
        try:
            from ..core import year_rebuild as _year_rebuild

            _rb = _year_rebuild.load(uid)
            if _rb:
                if model.get("_historical_rebuild"):
                    _rb = dict(_rb)
                    _rb["detail_available"] = False
                model["_year_rebuild"] = _rb
        except Exception:
            pass
    try:
        from ..core import game_year as _gy
        from ..core import userprofile as _up
        from ..core import hist_store as _hs

        # 上一年的 prev_model 不带当代断档信息，只在当前年度卡上套用当前 sync 警示。
        if not year or int(model.get("year") or 0) == int(_gy.current_year()):
            _sync = ((_up.load_meta(uid) or {}).get("sync") or {})
            _gaps = _hs.visible_gaps(_sync)
            if _hs.is_incomplete(_sync):
                model["_incomplete"] = True
                model["_gap_days"] = int((_gaps[-1] or {}).get("days") or 0) if _gaps else 0
    except Exception:
        pass
    if year and str(model.get("year") or "") != str(year):
        # 只有当前年度与跨年保留的上一年度有完整详细模型
        from ..core import game_year as _gy
        prev_year = int(_gy.current_year()) - 1
        return await bot.send(
            f"{year} 年没有可用的抽卡记录。\n"
            "· 当前年度：fgo年抽卡记录\n"
            f"· 上一年度：fgo{prev_year}抽卡记录\n"
            "· 2020 年起的历史年度：fgo2020抽卡记录 ～ fgo2025抽卡记录（历史重建）\n"
            "· 历史五星：fgo全部抽卡记录")
    if not image_on(ev):
        if model.get("_historical_rebuild"):
            return await bot.send(_historical_year_text(model, year))
        return await bot.send(_summon_text(model, mode))
    png = await get_card_png(model, quality_of(ev))
    if png:
        return await bot.send(MessageSegment.image(png))
    if model.get("_historical_rebuild"):
        return await bot.send(_historical_year_text(model, year))
    await bot.send(_summon_text(model, mode))

def userprofile_load(uid, mode: str = "year", year: int | None = None):
    from ..core import userprofile
    from ..core.account_card import card_model, load_payload
    import json as _json

    if mode != "all" and year is not None:
        stored = userprofile.load(uid)
        if not stored or int(stored.get("year") or 0) != int(year):
            prev = userprofile.load_prev(uid, year)
            if prev is not None:
                try:
                    from ..core.account_card import (refresh_inferred_sources,
                                                    refresh_year_pool_attribution)

                    meta = userprofile.load_meta(uid) or {}
                    nums = (meta.get("sync") or {}).get("nums") or {}
                    prev = refresh_inferred_sources(prev, draws=nums)
                    prev = refresh_year_pool_attribution(prev, meta)
                except Exception:
                    pass
                return prev

    if mode == "all":
        from ..core.account_card import build_all
        from ..core.db import _conn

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
                    "SELECT id,name,gacha_type,started_at,ended_at,featured,available"
                    " FROM gacha_names WHERE region='CN'")}
            finally:
                con.close()
        except Exception:
            gtype = {}
        from ..core.account_card import apply_owned_counts, refresh_first_obtain

        # 老档案的 grid.ts 曾把图鉴 createdAt（首次遭遇日）当获得时间，读档时用 userSvt 覆盖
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
        from ..core.account_card import (refresh_inferred_sources,
                                        refresh_year_pool_attribution)

        meta = userprofile.load_meta(uid) or {}
        nums = (meta.get("sync") or {}).get("nums") or {}
        model = refresh_inferred_sources(model, draws=nums)
        model = refresh_year_pool_attribution(model, meta)
    except Exception:
        pass
    try:
        from ..core.account_card import apply_owned_counts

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
    from ..core import game_year as _game_year

    if int(model.get("year") or 0) != _game_year.current_year():
        return model
    try:
        from ..core import userprofile
        from ..core.account_card import refresh_bag_stats

        meta = userprofile.load_meta(uid) or {}
        nums = (meta.get("sync") or {}).get("nums") or {}
        if nums:
            refresh_bag_stats(model, nums)
        usv = meta.get("usv_raw") or {}
        if usv:
            from ..core.account_card import refresh_first_obtain

            refresh_first_obtain(model, usv)
        from ..core.account_card import (refresh_monthly, refresh_new_cno,
                                        refresh_sources, refresh_usv_year,
                                        refresh_year_pool_attribution,
                                        refresh_year_pool_draws)

        refresh_usv_year(model, meta)
        refresh_year_pool_attribution(model, meta)
        refresh_sources(model)
        refresh_new_cno(model)
        if nums:
            refresh_monthly(model, nums)
            refresh_year_pool_draws(model, nums)
    except Exception:
        pass
    return model

def _historical_year_text(model: dict, year) -> str:
    """历史年度无完整模型时的文字兜底（重建口径）。"""
    from ..core import year_rebuild as _year_rebuild

    rb = model.get("_year_rebuild") or {}
    br = _year_rebuild.year_breakdown(rb, year)
    lines = [f"{year} 年抽卡记录（历史重建）"]
    if model.get("_history_model"):
        try:
            from ..core.account_card import _year_card_summary

            ys = _year_card_summary(model)
            lines.append(
                f"总抽 {ys['draws']:,} · 五星 {ys['five']} 骑 · "
                f"出货率 {ys['rate']:.2f}% · 平均 {ys['avg']:.1f} 抽/五星（推定）")
        except Exception:
            pass
    lines.append(
        f"确认 {int(br.get('display_confirmed') or 0)} 骑 · "
        f"推定 {int(br.get('display_inferred') or 0)} 骑 · "
        f"未定位 {int(br.get('unlocated') or 0)} 骑")
    items = []
    for it in (br.get("confirmed_items") or [])[:8]:
        items.append(f"{it.get('name')}×{it.get('count')}")
    if items:
        lines.append("确认：" + "、".join(items))
    if model.get("_history_model"):
        ver = str(model.get("_probability_model_version") or "").strip()
        ver_text = (f"概率模型 {ver}" + ("（第一版）" if ver.lower() in ("v1", "1", "1.0") else "")
                    if ver else "历史重建模型")
        acc = model.get("_accuracy")
        conf_text = (f" · 模型置信度 {float(acc) * 100:.0f}%"
                     if acc is not None else "")
        lines.append(
            f"模型：{ver_text}按普通/限定池约 1% 五星基础率、UP/歪/常驻资格、"
            "开放时间与累计抽数对未明来源五星做概率分配；未确认且低概率的池归属回落未定"
            f"{conf_text}（各池归属期望份额加权，不是单池中奖率）；"
            "低置信推断仅供参考。")
        lines.append("历史重建：总抽数来自历史卡池累计，五星与来源为推定；可用 fgo全部抽卡记录 查看历史五星。")
    else:
        lines.append("无逐抽明细，抽数/出货率不可用；可用 fgo全部抽卡记录 查看历史五星。")
    return "\n".join(lines)


def _summon_text(model: dict, mode: str) -> str:
    head = f"{model['name']} Lv.{model['lv']} · UID {model['friend_code']}"
    stat = (f"总抽 {model['draws']:,} · 福袋 {model['bag_times']} 次 · "
            f"五星 {model['five_owned']}/{model['five']} · 出货率 {model['rate']:.2f}%")
    tail = f"平均 {model['avg']:.1f} 抽/五星 · {model['tier']}"
    names = "、".join(g["name"] for g in model["grid_year"][:12])
    title = "全部五星" if mode == "all" else f"{model['year']} 年五星"
    text = f"{head}\n{stat}\n{tail}\n{title}：{names}"
    if mode != "all":
        try:
            from ..core import year_rebuild

            rb = year_rebuild.display_summary(model.get("_year_rebuild"), model.get("year"))
            if rb and rb.get("period_end"):
                if (rb.get("detail_available") is False
                        or rb.get("confirmed") or rb.get("inferred") or rb.get("unlocated")):
                    text += (f"\n确定 {rb.get('display_confirmed', rb['confirmed'])} / "
                             f"推定 {rb.get('display_inferred', rb['inferred'])} / "
                             f"未定位 {rb['unlocated']}")
        except Exception:
            pass
    return text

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
    "档案": "fgo_profile", "我的档案": "fgo_profile", "御主档案": "fgo_profile",
    "抽卡记录": "fgo_recent_record", "召唤记录": "fgo_recent_record",
    "记录抽卡": "fgo_recent_record",
    "抽卡明细": "fgo_draw_ledger", "召唤明细": "fgo_draw_ledger",
    "最近抽卡记录": "fgo_recent_record", "最近召唤记录": "fgo_recent_record",
    "年抽卡记录": "fgo_year_record", "年度抽卡记录": "fgo_year_record",
    "当年抽卡记录": "fgo_year_record",
    "诊断": "fgo_diag", "自检": "fgo_diag",
    "抽卡时间轴": "fgo_timeline", "时间轴": "fgo_timeline", "抽卡曲线": "fgo_timeline",
    "抽卡排行": "fgo_gacha_rank", "抽卡群排行": "fgo_gacha_rank",
    "全部抽卡记录": "fgo_summon_record_all", "全部召唤记录": "fgo_summon_record_all",
    "年终总结": "fgo_year_summary", "年度总结": "fgo_year_summary",
    "旅程记录": "fgo_journey", "旅程": "fgo_journey",
    "日历": "fgo_calendar", "活动日历": "fgo_calendar",
    "公告测试": "fgo_notice_test", "推送测试": "fgo_notice_test",
    "我的羁绊": "fgo_bond_level_list", "羁绊一览": "fgo_bond_level_list",
    "羁绊查询": "fgo_bond_level_list",
    "我的从者": "fgo_my_servants", "我的百级从者": "fgo_my_servants",
    "我的硬币": "fgo_coins", "我的图鉴": "fgo_collection",
    "我的道具": "fgo_my_items",
    "我的通关": "fgo_my_quests", "我的副本": "fgo_my_quests",
    "我的free本": "fgo_my_quests",
    "拉黑": "fgo_block", "屏蔽": "fgo_block",
    "解黑": "fgo_unblock", "解除屏蔽": "fgo_unblock",
    "黑名单": "fgo_block_list", "拉黑列表": "fgo_block_list",
}

_SPACE_TOKENS = sorted(_SPACE_CMD, key=len, reverse=True)
