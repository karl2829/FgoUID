from __future__ import annotations

from .runtime import (
    Bot,
    Event,
    MessageSegment,
    _rate_limited,
    asyncio,
    datetime,
    find_servants,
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
    """年度抽卡回顾：只在年终窗口开放；窗口内只查看对应年度。"""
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
    if not open_year:
        return await bot.send(summary_mod.release_notice(now))
    if year and year != open_year:
        # 年终总结只在对应年度的年终窗口开放；不查往年、也不提前查未来年度。
        return await bot.send(summary_mod.no_data_text(year))
    if not year:
        year = open_year
    model = reconcile(userprofile_load(uid, "year", year=year))
    if not model:
        return await bot.send("账号数据读取失败，请重新 fgo登录。")
    meta = userprofile.load_meta(uid) or {}
    if int(model.get("year") or 0) != year:
        # 汇总档只留当前年度的模型；跨年时 save() 会把上一年存进 meta.prev_model
        prev = meta.get("prev_model") or {}
        if isinstance(prev, dict) and int(prev.get("year") or 0) == year:
            model = reconcile(prev)
        if int(model.get("year") or 0) != year:
            # 跨年后首次同步的新用户可能只有下一游戏年度模型，没有上一年的归档：
            # 用当前快照重建窗口年度（只允许紧接着的下一年，避免把更久远的数据硬套）。
            if int(model.get("year") or 0) == year + 1:
                restored = summary_mod.restore_model(model, meta, year)
                if int(restored.get("year") or 0) == year:
                    model = restored
                else:
                    return await bot.send(summary_mod.no_data_text(year))
            else:
                return await bot.send(summary_mod.no_data_text(year))
    saved_at = int(model.get("_saved_at") or 0)
    if not saved_at:
        saved_at = int(meta.get("prev_saved_at") or 0)
    region_cn = str(meta.get("region_cn") or "")
    if not region_cn:
        region = str(meta.get("region") or "")
        region_cn = {"android": "安卓", "ios": "苹果", "uo": "渠道"}.get(region, "")
    display_uid = str(meta.get("uid") or (uid.split(":", 1)[-1] if ":" in str(uid) else uid or ""))
    annual = meta.get("annual_servant") or {}
    annual_svt_id = None
    try:
        if int(annual.get("year") or 0) == year:
            annual_svt_id = int(annual.get("svt_id") or 0) or None
    except (TypeError, ValueError, AttributeError):
        annual_svt_id = None
    try:
        from ..core import year_rebuild as _year_rebuild

        _rb = _year_rebuild.load(uid)
        if _rb:
            model = _year_rebuild.supplement_year_model(model, _rb)
    except Exception:
        pass
    data = summary_mod.build(model, saved_at=saved_at, region=region_cn,
                             uid=display_uid, annual_svt_id=annual_svt_id,
                             meta=meta)
    if not data:
        return await bot.send(summary_mod.no_data_text(year))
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


@sv.on_command(("年度从者",), block=True)
async def fgo_annual_servant(bot: Bot, ev: Event):
    """指定/清除年终总结的年度从者；仅能从今年获得的五星里选。"""
    if _rate_limited(bot, ev):
        return
    from ..core import profile_store, summary as summary_mod, userprofile

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        return await bot.send(
            "还没有你的账号数据。\n"
            "使用 fgo登录 扫码授权后即可设置年度从者。")
    profile = userprofile.load(uid) or {}
    if not profile:
        return await bot.send("账号数据读取失败，请重新 fgo登录。")
    from ..core import game_year as _game_year

    year = int(profile.get("year") or _game_year.current_year())
    meta = userprofile.load_meta(uid) or {}
    current = meta.get("annual_servant") or {}
    arg = (ev.text or "").strip()
    usage = ("用法：fgo年度从者 <从者名/编号> — 指定今年年终总结的年度从者\n"
             "　　　fgo年度从者 — 查看当前指定\n"
             "　　　fgo年度从者 自动 — 清除指定，按综合评分（卡池出货率/等级/今年获得/中意）自动选择\n"
             "只能从今年获得的五星从者里选；同步会保留这个设置。")
    if not arg:
        if isinstance(current, dict) and int(current.get("year") or 0) == year:
            name = str(current.get("name") or current.get("svt_id") or "")
            return await bot.send(f"{year} 年度从者已指定：{name}\n{usage}")
        return await bot.send(f"{year} 年度从者未指定（自动按综合评分选择）。\n{usage}")
    if arg.lower() in ("自动", "默认", "清除", "取消", "auto", "reset"):
        userprofile.update_meta(uid, {"annual_servant": None})
        return await bot.send(f"已清除 {year} 年度从者指定，将按综合评分自动选择。")
    rows = find_servants(arg, allow_cno=False)
    if not rows:
        return await bot.send(f"未找到从者：{arg}")
    year_ids = {int(g.get("svt_id") or 0)
                for g in (profile.get("grid_year") or []) if isinstance(g, dict)}
    # 同名多形态时优先今年已获得的那一位，再按默认（图鉴编号最小）取；
    # 都不满足时用默认项给出失败提示。
    eligible = [r for r in rows if int(r.get("id") or 0) in year_ids]
    row = (eligible or rows)[0]
    try:
        sid = int(row.get("id") or 0)
    except (TypeError, ValueError):
        sid = 0
    if sid not in year_ids:
        return await bot.send(
            f"{row.get('name_cn') or row.get('name_jp') or arg} 不是今年获得的五星从者。\n"
            f"年度从者只能从 {year} 年获得的五星里选。")
    name = str(row.get("name_cn") or row.get("name_jp") or arg)
    userprofile.update_meta(uid, {"annual_servant": {
        "year": year, "svt_id": sid, "name": name}})
    await bot.send(
        f"{year} 年度从者已设为：{name}\n"
        "发 fgo年终总结 查看；用 fgo年度从者 自动 可恢复自动选择。")
