from __future__ import annotations

from .runtime import (
    Bot,
    Event,
    MessageSegment,
    _rate_limited,
    _settings_dispatch,
    admin_only,
    asyncio,
    format_settings,
    logger,
    news_mod,
    parse_bool,
    quality_of,
    set_hist,
    sv,
)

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

@sv.on_fullmatch(("公告测试", "推送测试"), block=True)
@admin_only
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
        from ..core.news_card import get_news_png

        png = await asyncio.wait_for(get_news_png(item, "std"), timeout=25)
        if png:
            return await bot.send(MessageSegment.image(png))
    except Exception as e:
        logger.warning(f"[FGOUID] 公告测试出图失败：{e}")
    await bot.send(f"【FGO 维护公告】{item['title']}\n维护日：{item.get('start_at', '')}")
