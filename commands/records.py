from __future__ import annotations

from . import runtime as _runtime
from .runtime import (
    Bot,
    Event,
    MessageSegment,
    SESSION_TTL,
    _coins_impl,
    _group_members,
    _load_session,
    _rate_limited,
    _send_draw_ledger,
    _send_recent_card,
    _send_summon_card,
    _session_left,
    asyncio,
    datetime,
    image_on,
    logger,
    quality_of,
    sv,
    time,
    userprofile_load,
)
@sv.on_fullmatch(("日常", "状态", "待办", "周常", "月常"), block=True)
async def fgo_daily(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from ..core import profile_store, userprofile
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
        from ..core.daily_card import get_daily_png

        model = userprofile.load(uid) or {}
        png = await get_daily_png(d, model.get("name", ""), quality_of(ev),
                                  str(model.get("friend_code") or uid),
                                  int((meta.get("sync") or {}).get("at") or 0))
        if png:
            return await bot.send(MessageSegment.image(png))
    await bot.send("\n".join(lines))


@sv.on_command(("硬币", "币", "金币", "我的硬币"), block=True)
async def fgo_coins(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    return await _coins_impl(bot, ev, None)


@sv.on_fullmatch(("档案", "我的", "御主档案"), block=True)
async def fgo_profile(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from ..core import profile_store
    from ..core.account_card import get_profile_png, reconcile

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
    from ..core import diag, profile_store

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
             f"近一年 {data['window_total']} 个"]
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
    data = summary_mod.build(model)
    if not data:
        return await bot.send(f"{year} 年没有可回顾的抽卡记录（或者这一年还没开始记录）。")
    data["_saved_at"] = int(model.get("_saved_at") or 0)
    if not data["_saved_at"]:
        data["_saved_at"] = int((userprofile.load_meta(uid) or {}).get("prev_saved_at") or 0)
    if image_on(ev):
        try:
            from ..core.summary_card import get_summary_png

            png = await asyncio.wait_for(get_summary_png(data, quality_of(ev)), timeout=60)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 年终总结渲染失败，降级文字：{e}")
    await bot.send(summary_mod.text(data))
