from __future__ import annotations

from .runtime import (
    Bot,
    Event,
    MessageSegment,
    _rate_limited,
    asyncio,
    datetime,
    image_on,
    logger,
    quality_of,
    sv,
    userprofile_load,
)

@sv.on_fullmatch(("旅程记录", "旅程"), block=True)
async def fgo_journey(bot: Bot, ev: Event):
    """个人旅程：起点 / 从者 / 主线 / 冠位，数据来自上次登录快照。"""
    if _rate_limited(bot, ev):
        return
    from ..core import profile_store, userprofile
    from ..core.journey import text as journey_text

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
            from ..core.journey_card import get_journey_png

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
    from ..core import profile_store, userprofile, summary as summary_mod
    from ..core.account_card import reconcile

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
        from ..core import userprofile as _up

        prev = (_up.load_meta(uid) or {}).get("prev_model") or {}
        if isinstance(prev, dict) and int(prev.get("year") or 0) == year:
            model = reconcile(prev)
        if int(model.get("year") or 0) != year:
            return await bot.send(
                f"没有 {year} 年的抽卡数据：游戏只在当年度同步时保留明细。\n"
                f"可以看今年的：fgo年终总结 {datetime.now().year}")
    meta = userprofile.load_meta(uid) or {}
    saved_at = int(model.get("_saved_at") or 0)
    if not saved_at:
        saved_at = int(meta.get("prev_saved_at") or 0)
    region_cn = str(meta.get("region_cn") or "")
    if not region_cn:
        region = str(meta.get("region") or "")
        region_cn = {"android": "安卓", "ios": "苹果", "uo": "渠道"}.get(region, "")
    display_uid = str(meta.get("uid") or (uid.split(":", 1)[-1] if ":" in str(uid) else uid or ""))
    data = summary_mod.build(model, saved_at=saved_at, region=region_cn, uid=display_uid)
    if not data:
        return await bot.send(f"{year} 年没有可回顾的抽卡记录（或者这一年还没开始记录）。")
    data["_saved_at"] = saved_at
    if image_on(ev):
        try:
            from ..core.summary_card import get_summary_png

            png = await asyncio.wait_for(get_summary_png(data, quality_of(ev)), timeout=60)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 年终总结渲染失败，降级文字：{e}")
    await bot.send(summary_mod.text(data))
