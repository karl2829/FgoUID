from __future__ import annotations

from . import runtime as _runtime
from .runtime import (
    Bot,
    Event,
    MessageSegment,
    _rate_limited,
    _settings_dispatch,
    _waifu_impl,
    admin_only,
    format_settings,
    logger,
    parse_bool,
    quality_of,
    set_hist,
    sv,
)
@sv.on_fullmatch(("今日老公", "今日老公", "老公"), block=True)
async def fgo_husband(bot: Bot, ev: Event):
    return await _waifu_impl(bot, ev, kind="husband")


@sv.on_fullmatch(("今日老婆", "今日老婆", "老婆"), block=True)
async def fgo_waifu(bot: Bot, ev: Event):
    return await _waifu_impl(bot, ev, kind="wife")


@sv.on_command("设置", block=True)
@admin_only
async def fgo_settings(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    arg = (ev.text or "").strip()
    if arg:
        return await _settings_dispatch(bot, ev, arg)
    try:
        from ..core.settings_card import get_settings_png

        png = await get_settings_png(ev, quality_of(ev))
        if png:
            return await bot.send(MessageSegment.image(png))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"[FGOUID] 设置卡渲染失败，降级文字：{e}")
    await bot.send(format_settings(ev))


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
