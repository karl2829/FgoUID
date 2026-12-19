from __future__ import annotations

from . import runtime as _runtime
from .runtime import (
    Bot,
    Event,
    MessageSegment,
    _bond_rank_impl,
    _coins_impl,
    _rate_limited,
    _send_art_arg,
    _send_detail_arg,
    _send_tokou_category_arg,
    _send_tokou_index_card,
    _send_tokou_object_arg,
    _send_trait_arg,
    _send_trait_index_card,
    _split_region,
    asyncio,
    candidate_text,
    find_ces,
    find_mystic_codes,
    find_servants,
    format_gacha,
    image_on,
    logger,
    parse_servant_query,
    quality_of,
    re,
    search_official_gacha,
    searcher,
    send_ce_card,
    send_mystic_card,
    send_servant_card,
    servant_detail,
    sv,
)
@sv.on_command("从者", block=True)
async def fgo_servant(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    name = (ev.text or "").strip()
    name, region = _split_region(name)
    # fgo从者特性 / fgo从者特攻 / fgo从者特攻对象：由既有「从者」指令承接
    if name.startswith("特性"):
        return await _send_trait_arg(bot, ev, name[len("特性"):])
    if name.startswith("特攻对象"):
        return await _send_tokou_object_arg(bot, ev, name[len("特攻对象"):])
    if name.startswith("特攻"):
        return await _send_tokou_category_arg(bot, ev, name[len("特攻"):])
    # 从者资料细分卡：fgo从者技能 / fgo从者宝具 / fgo从者追加技能
    detail = servant_detail.parse_query(name)
    if detail is not None:
        mode, arg, dset, ok = detail
        if not ok:
            if mode == "class":
                return await bot.send(
                    "职阶技能没有套号。\n用法：fgo从者职阶技能 <从者名/编号>")
            return
        return await _send_detail_arg(bot, ev, arg, mode, dset, region)
    # 从者尾部「立绘」：fgo从者 摩根 立绘 / fgo从者 002 立绘
    if name.endswith("立绘") and len(name) > 2:
        base = name[:-2].strip(" 　·・,，。")
        if base:
            return await _send_art_arg(bot, ev, base, region)
    # 末尾数字 = 第几套技能/宝具：fgo从者 所长 2
    set_no = 1
    m_set = re.search(r"\s(\d{1,2})$", name)
    if m_set:
        set_no = max(1, min(int(m_set.group(1)), 9))
        name = name[:m_set.start()].strip()
    # fgo从者币 / fgo从者币 <名字> 转给硬币查询
    if name.startswith("币"):
        return await _coins_impl(bot, ev, name[1:].strip())
    # fgo从者羁绊户口 [职阶] 转给羁绊户口
    if name.startswith("羁绊户口"):
        return await _bond_rank_impl(bot, ev, name[len("羁绊户口"):].strip())
    if not name:
        return await bot.send("用法：fgo从者 <名称>，例如 fgo从者 摩根")
    rows = find_servants(name)
    if not rows:
        return await bot.send(f"未找到从者：{name}（可用「职阶 + 名称」区分重名，如 fgo从者 剑 伊吹童子）")
    if len(rows) > 1:
        shown = parse_servant_query(name)[0] or name
        return await bot.send(candidate_text(rows, shown))
    await send_servant_card(bot, ev, rows[0], set_no=set_no, region=region)


@sv.on_command(("素材", "刷素材"), block=True)
async def fgo_material_drop(bot: Bot, ev: Event):
    """fgo素材 <素材名> [常驻|活动|全部]：日服副本掉落 Top 5（CN 素材名/地点优先）。"""
    if _rate_limited(bot, ev):
        return
    from ..core import material_drop, material_drop_card

    arg = (ev.text or "").strip()
    scope_words = {
        "常驻": "permanent", "自由": "permanent", "常驻自由本": "permanent",
        "活动": "event", "活动本": "event", "全部": "all",
    }
    scope = "permanent"
    parts = arg.split(None, 1)
    if len(parts) == 2 and parts[0] in scope_words:
        scope = scope_words[parts[0]]
        arg = parts[1].strip()
    else:
        m_scope = re.match(
            r"^(.*?)\s+(常驻|自由|常驻自由本|活动|活动本|全部)$", arg)
        if m_scope and m_scope.group(1).strip():
            arg = m_scope.group(1).strip()
            scope = scope_words[m_scope.group(2)]
    if not arg:
        return await bot.send(
            "用法：fgo素材 <素材名> [常驻|活动|全部]\n"
            "例如：fgo素材 龙之牙 / fgo素材 龙之牙 活动 / fgo素材 龙之牙 全部")

    try:
        matches = material_drop.find_materials(arg)
        if not matches:
            unfarmable = material_drop.find_materials(arg, include_unfarmable=True)
            if unfarmable:
                names = []
                for it in unfarmable[:5]:
                    nm = str(it.get("name") or "")
                    if nm and nm not in names:
                        names.append(nm)
                extra = "" if names == [str(arg).strip()] else (
                    f"（{'、'.join(names)}）" if names else "")
                return await bot.send(
                    f"「{arg}」{extra}不是可刷取素材，不提供副本查询。\n"
                    "当前只支持可通过常驻副本（自由本/白纸化/常驻戴冠战）"
                    "或当前/未来日服活动本刷取的素材；圣晶石、圣杯、传承结晶等不可刷取道具会被排除。")
            return await bot.send(
                f"未找到素材「{arg}」。用法：fgo素材 <素材名> [常驻|活动|全部]\n"
                "支持国服素材名与日服素材名。")
    except material_drop.MaterialDropError as e:
        return await bot.send(f"素材掉落数据暂不可用：{e}")
    if len(matches) > 1:
        lines = [f"「{arg}」命中 {len(matches)} 个素材，请写全名："]
        for it in matches[:8]:
            jp = f"（{it['name_jp']}）" if it.get("name_jp") and it["name_jp"] != it["name"] else ""
            lines.append(f"· {it['name']}{jp}")
        if len(matches) > 8:
            lines.append(f"……还有 {len(matches) - 8} 个，加关键词再查")
        return await bot.send("\n".join(lines))

    try:
        model = material_drop.load_model(int(matches[0]["id"]), scope=scope)
        if scope == "permanent" and model is not None and not model["rows"]:
            try:
                ev_model = material_drop.load_model(int(matches[0]["id"]), scope="event")
            except material_drop.MaterialDropError:
                ev_model = None
            if ev_model and ev_model["rows"]:
                return await bot.send(
                    f"「{model['item']['name']}」在常驻副本暂无可用样本，"
                    f"但日服近一年活动本有 {ev_model['total_rows']} 条掉落样本；"
                    f"可改用：fgo素材 {arg} 活动 或 fgo素材 {arg} 全部")
    except material_drop.MaterialDropError as e:
        return await bot.send(f"素材掉落数据暂不可用：{e}")
    if model is None:
        return await bot.send(f"未找到素材：{arg}")
    if image_on(ev):
        try:
            png = await asyncio.wait_for(
                material_drop_card.get_png(model, quality_of(ev)), timeout=120)
            if png:
                await bot.send(MessageSegment.image(png))
                return
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[FGOUID] 素材掉落下图失败，回退文字：{e}")
    await bot.send(material_drop_card.format_text(model))


@sv.on_command("立绘", block=True)
async def fgo_art(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    arg = (ev.text or "").strip()
    arg, region = _split_region(arg)
    await _send_art_arg(bot, ev, arg, region)


@sv.on_fullmatch("特性", block=True)
async def fgo_trait_index(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    await _send_trait_index_card(bot, ev)


@sv.on_command("特攻", block=True)
async def fgo_tokou_list(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    arg = (ev.text or "").strip()
    if arg:
        return await bot.send(
            "用法：fgo特攻（查看特攻索引，不带参数）\n"
            "查某类特攻从者：fgo从者特攻 <类别> [职阶]\n"
            "查某从者特攻对象：fgo从者特攻对象 <从者> [类别]")
    await _send_tokou_index_card(bot, ev)


@sv.on_command("礼装", block=True)
async def fgo_ce(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    name = (ev.text or "").strip()
    if not name:
        return await bot.send("用法：fgo礼装 <名称>，例如 fgo礼装 宝石翁")
    rows = find_ces(name)
    if not rows:
        return await bot.send(f"未找到礼装：{name}")
    if len(rows) > 1:
        lines = [f"「{name}」有 {len(rows)} 张礼装："]
        lines += [f"· {searcher.describe_hit('ce', r)}" for r in rows[:8]]
        lines.append("加关键词再查，或者直接发 fgo<更完整的名称>")
        return await bot.send("\n".join(lines))
    await send_ce_card(bot, ev, rows[0])


@sv.on_command("御主衣服", block=True)
async def fgo_mystic(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    name = (ev.text or "").strip()
    if not name:
        return await bot.send("用法：fgo御主衣服 <名称>，例如 fgo御主衣服 决战用迦勒底制服")
    rows = find_mystic_codes(name)
    if not rows:
        return await bot.send(f"未找到御主衣服：{name}")
    if len(rows) > 1:
        lines = [f"「{name}」有 {len(rows)} 件御主衣服："]
        lines += [f"· {searcher.describe_hit('mystic', r)}" for r in rows[:8]]
        lines.append("加关键词再查，或者直接发 fgo<更完整的名称>")
        return await bot.send("\n".join(lines))
    await send_mystic_card(bot, ev, rows[0])


@sv.on_command("活动", block=True)
async def fgo_event(bot: Bot, ev: Event):
    from .misc import fgo_calendar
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
