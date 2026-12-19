from __future__ import annotations

from . import runtime as _runtime
from .runtime import (
    Bot,
    Event,
    HELP_IMG,
    HELP_TEXT,
    MessageSegment,
    _rate_limited,
    get_help_png,
    image_on,
    logger,
    quality_of,
    sv,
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
