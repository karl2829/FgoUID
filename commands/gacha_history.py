from __future__ import annotations

from .runtime import (
    Bot,
    Event,
    MessageSegment,
    _group_members,
    _rate_limited,
    _send_draw_ledger,
    _send_recent_card,
    _send_summon_card,
    asyncio,
    image_on,
    logger,
    quality_of,
    sv,
    userprofile_load,
)

@sv.on_fullmatch(("抽卡记录", "召唤记录", "记录抽卡"), block=True)
async def fgo_summon_record(bot: Bot, ev: Event):
    """默认 = 最近抽卡记录；年记录见 fgo年抽卡记录 / fgo2026抽卡记录。"""
    if _rate_limited(bot, ev):
        return
    await _send_recent_card(bot, ev)

@sv.on_fullmatch(("抽卡明细", "召唤明细"), block=True)
async def fgo_draw_ledger(bot: Bot, ev: Event):
    """fgo抽卡明细：逐池抽数 + 是否计入统计（默认最近 30 个池）。"""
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

@sv.on_fullmatch(("抽卡时间轴", "时间轴", "抽卡曲线"), block=True)
async def fgo_timeline(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from ..core import profile_store, userprofile

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        return await bot.send("还没有你的账号数据。\n用 fgo导入 上传抓包数据，或 fgo登录 扫码授权。")
    from ..core.account_card import reconcile as _reconcile

    # 优先用同步落盘的模型；旧 .userdata/raw 可能停留在上次扫码，会把时间轴拉回旧数据
    model = userprofile.load(uid) or _reconcile(userprofile_load(uid, "year"))
    if not model:
        return await bot.send("账号数据读取失败，请重新 fgo登录。")
    meta = userprofile.load_meta(uid) or {}
    if image_on(ev):
        try:
            from ..core.timeline_card import get_timeline_png

            png = await asyncio.wait_for(
                get_timeline_png(model, meta, quality_of(ev)), timeout=45)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 时间轴渲染失败，降级文字：{e}")
    from ..core.timeline import build as _tl

    data = _tl(model, meta)
    if not data:
        return await bot.send("还没有可用的抽卡数据，先 fgo刷新 一次")
    cum = data["cumulative"]
    lines = [f"抽卡时间轴（{data['span']}）",
             f"五星 {cum['five']:,} · 累计出货率 {cum['rate']:.2f}% · "
             f"近一年 {data['window']['five']} 个"]
    rb = data.get("rebuild") or {}
    if rb:
        lines.append(
            f"年度重建（{rb['period_start']}-{rb['period_end']}）："
            f"确认 {rb['confirmed']} / 推定 {rb['inferred']} / 未定位 {rb['unlocated']}")
    for r in data["rows"][-6:]:
        if r["five"]:
            lines.append(f"· {r['month']}　{r['five']} 个五星")
    await bot.send("\n".join(lines))

@sv.on_command(("抽卡排行", "抽卡群排行"), block=True)
async def fgo_gacha_rank(bot: Bot, ev: Event):
    """本群抽卡排行：欧/非（本群出现过、总抽数 > 3000 的已绑定玩家）。"""
    if _rate_limited(bot, ev):
        return
    gid = str(getattr(ev, "group_id", "") or "")
    if not gid or gid in ("0", "None"):
        return await bot.send("抽卡排行是群聊功能，请在群里发送 fgo抽卡排行。")
    from ..core import gacha_rank, gacha_rank_card, profile_store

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
