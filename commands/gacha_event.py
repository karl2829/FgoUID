from __future__ import annotations

from .runtime import (
    Bot,
    Event,
    MessageSegment,
    _rate_limited,
    asyncio,
    calendar_text,
    format_gacha,
    image_on,
    logger,
    official_calendar,
    quality_of,
    search_official_gacha,
    sv,
)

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
        from ..core.gacha_card import get_gacha_timeline_png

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

@sv.on_fullmatch(("日历", "活动日历"), block=True)
async def fgo_calendar(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    items = official_calendar(60)
    if not items:
        return await bot.send(calendar_text())

    if image_on(ev):
        try:
            from ..core.calendar_card import get_calendar_png

            png = await asyncio.wait_for(
                get_calendar_png(items, quality_of(ev)), timeout=40)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 日历卡渲染失败，改发文字：{e}")
    await bot.send(calendar_text())
