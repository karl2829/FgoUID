from __future__ import annotations

from .runtime import (
    Bot,
    Event,
    MessageSegment,
    SESSION_TTL,
    _coins_impl,
    _load_session,
    _rate_limited,
    _send_servant_material_card,
    asyncio,
    candidate_text,
    find_servants,
    image_on,
    logger,
    parse_servant_query,
    quality_of,
    sv,
    time,
)

@sv.on_command(("图鉴", "从者图鉴", "我的图鉴"), block=True)
async def fgo_collection(bot: Bot, ev: Event):
    """从者图鉴：默认五星，可加 4星 / 全部；按图鉴编号倒序（实装时间从新到旧）。"""
    if _rate_limited(bot, ev):
        return
    from ..core.collection_card import CLS_WORDS, collect, get_png, text as coll_text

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
    from ..core.daily import weekly_summary_lines

    lines.extend(weekly_summary_lines(d.get("weekly") or {}))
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

@sv.on_fullmatch(("档案", "我的档案", "御主档案"), block=True)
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

@sv.on_command(("我的羁绊", "羁绊一览", "羁绊查询"), block=True)
async def fgo_bond_level_list(bot: Bot, ev: Event):
    """我的羁绊：默认羁绊 10 及以上，按职阶筛选，全部只看前 150。

    名字用「我的羁绊」是为了不和「羁绊加成 / 羁绊礼装 / 羁绊户口」前缀撞车。
    """
    if _rate_limited(bot, ev):
        return
    from ..core import bond_list, player_identity, profile_store, userprofile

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
            from ..core.bond_list_card import get_bond_list_png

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
    from ..core import player_identity, profile_store, servant_levels, userprofile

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
            from ..core.servant_levels_card import get_servant_levels_png

            q = quality_of(ev)
            if q == "hd" and model["shown"] > 40:
                q = "std"
            png = await asyncio.wait_for(get_servant_levels_png(model, q), timeout=60)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 从者等级卡渲染失败，降级文字：{e}")
    await bot.send(servant_levels.text(model))


@sv.on_command(("我的道具",), block=True)
async def fgo_my_items(bot: Bot, ev: Event):
    """我的道具：登录快照中数量 > 0 的持有道具，按 item_names.type 分组。"""
    if _rate_limited(bot, ev):
        return
    from ..core import item_list, item_list_card, player_identity, profile_store, userprofile

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        return await bot.send(
            "还没有你的账号数据。\n"
            "使用 fgo登录 扫码授权后即可查看持有道具。")
    if (ev.text or "").strip():
        return await bot.send("用法：fgo我的道具\n查看登录快照中数量大于 0 的道具。")
    meta = userprofile.load_meta(uid) or {}
    if not isinstance(meta.get("items_raw"), dict):
        return await bot.send(
            "道具数据还没同步（这是新加的字段）。\n"
            "发一次 fgo刷新 就有了（或重新 fgo登录 / fgo导入）。")
    saved_at = int((userprofile.info(uid) or {}).get("saved_at") or 0)
    prof = userprofile.load(uid) or {}
    owner = player_identity.build(prof, uid)
    model = item_list.build(meta, prof, saved_at=saved_at, owner=owner)
    if not model.get("groups"):
        return await bot.send("当前没有数量大于 0 的道具。")
    if image_on(ev):
        try:
            png = await asyncio.wait_for(
                item_list_card.get_item_list_png(model, quality_of(ev)), timeout=120)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 道具卡渲染失败，降级文字：{e}")
    await bot.send(item_list.text(model))

async def _send_servant_material_plan(bot: Bot, ev: Event, arg: str, *,
                                     allow_cno: bool = True,
                                     silent: bool = False) -> None:
    """个人素材规划：公共素材需求 + 当前绑定账号的持有道具/QP。"""
    from ..core import player_identity, profile_store, servant_material, userprofile

    if not arg:
        return await bot.send(
            "用法：fgo从者素材规划 <从者名/编号> ／ fgo<从者名>素材规划\n"
            "例如：fgo从者素材规划 领主洛格雷斯 / fgo领主洛格雷斯素材规划")
    rows = find_servants(arg, allow_cno=allow_cno)
    if not rows:
        if silent:
            return
        return await bot.send(f"未找到从者：{arg}")
    if len(rows) > 1:
        shown = parse_servant_query(arg)[0] or arg
        return await bot.send(candidate_text(rows, shown))

    holdings = None
    owner: dict = {}
    saved_at = 0
    warning = ""
    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        warning = servant_material.MSG_UNBOUND
    else:
        meta = userprofile.load_meta(uid) or {}
        prof = userprofile.load(uid) or {}
        holdings = servant_material.holdings_from_snapshot(meta, prof)
        if holdings is None:
            warning = servant_material.MSG_ITEMS_MISSING
        else:
            saved_at = int((userprofile.info(uid) or {}).get("saved_at") or 0)
            owner = player_identity.build(prof, uid)
    await _send_servant_material_card(
        bot, ev, rows[0], holdings=holdings, owner=owner, saved_at=saved_at,
        personal=True, warning=warning)


@sv.on_command(("我的通关", "我的副本", "我的free本"), block=True)
async def fgo_my_quests(bot: Bot, ev: Event):
    """我的通关：按通关次数从高到低展示前 20 个副本。"""
    if _rate_limited(bot, ev):
        return
    from ..core import quest_clear, quest_clear_card, player_identity, profile_store, userprofile

    uid = profile_store.uid_of(ev.user_id)
    if not uid:
        return await bot.send(
            "还没有你的账号数据。\n"
            "使用 fgo登录 扫码授权后即可查看通关记录。")
    if (ev.text or "").strip():
        return await bot.send(
            "用法：fgo我的通关 ／ fgo我的副本 ／ fgo我的free本\n"
            "按通关次数从高到低展示前 20 个副本。")
    meta = userprofile.load_meta(uid) or {}
    saved_at = int((userprofile.info(uid) or {}).get("saved_at") or 0)
    prof = userprofile.load(uid) or {}
    owner = player_identity.build(prof, uid)
    model = quest_clear.build(meta, saved_at=saved_at, owner=owner)
    if model.get("missing"):
        return await bot.send(quest_clear.text(model))
    if not model.get("rows"):
        return await bot.send("还没有通关记录。")
    if image_on(ev):
        try:
            png = await asyncio.wait_for(
                quest_clear_card.get_png(model, quality_of(ev)), timeout=60)
            if png:
                return await bot.send(MessageSegment.image(png))
        except Exception as e:
            logger.warning(f"[FGOUID] 我的通关卡渲染失败，降级文字：{e}")
    await bot.send(quest_clear.text(model))
