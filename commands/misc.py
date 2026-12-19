from __future__ import annotations

from . import runtime as _runtime
from .runtime import (
    Bot,
    Event,
    MessageSegment,
    _SPACE_CMD,
    _SPACE_TOKENS,
    _rate_limited,
    _send_summon_card,
    asyncio,
    calendar_text,
    image_on,
    logger,
    news_mod,
    official_calendar,
    quality_of,
    re,
    sv,
)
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


@sv.on_fullmatch(("公告测试", "推送测试"), block=True)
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


def _resolve_space_handler(name: str):
    """兼容「fgo 指令」时跨 commands 模块查找处理函数。"""
    from . import admin, fun_settings, help, login, ops, personal, records, teams, wiki
    for mod in (help, admin, wiki, teams, fun_settings, personal, ops, login, records,
                __import__(__name__, fromlist=['*'])):
        fn = getattr(mod, name, None)
        if fn is not None:
            return fn
    return None


@sv.on_command(" ", block=False)
async def fgo_space_dispatch(bot: Bot, ev: Event):
    """兼容「fgo 指令 ...」（前缀后多一个空格）。

    只匹配「fgo 」开头的消息；长词优先，避免「我的羁绊」被「我的」抢走。
    """
    text = (ev.text or "").strip()
    if not text:
        return
    for token in _SPACE_TOKENS:
        if text != token and not text.startswith(token + " "):
            continue
        fn = _resolve_space_handler(_SPACE_CMD[token])
        if fn is None:
            return
        ev.text = text[len(token):]
        try:
            ev.command = token
        except Exception:
            pass
        return await fn(bot, ev)
    # fgo 2026抽卡记录 / fgo 2027召唤记录：按年份的年记录
    m_year = re.match(r"^(20\d{2})(抽卡|召唤)记录$", text)
    if m_year:
        ev.text = text
        try:
            ev.command = text
        except Exception:
            pass
        return await _send_summon_card(bot, ev, mode="year", year=int(m_year.group(1)))
