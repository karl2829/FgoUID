from __future__ import annotations

from .runtime import (
    Bot,
    Event,
    KNOWN_SUBCOMMANDS,
    _SPACE_CMD,
    _SPACE_TOKENS,
    _alias_query,
    _rate_limited,
    _reply_matches,
    _send_recent_card,
    _send_servant_art,
    _send_servant_detail,
    _send_summon_card,
    _send_trait_members_arg,
    _split_region,
    alias_store,
    candidate_text,
    logger,
    parse_servant_query,
    re,
    scope_of,
    searcher,
    servant_detail,
    sv,
)

def _resolve_space_handler(name: str):
    """兼容「fgo 指令」时按模块查找处理函数（各模块已在根入口加载）。"""
    import sys

    from . import (alias, bond_bonus, chaldea, fun, gacha_event, gacha_history,
                   login_import, material_drop, ops, profile, settings, summary, wiki_data)
    for mod in (alias, bond_bonus, chaldea, fun, gacha_event, gacha_history,
                login_import, material_drop, ops, profile, settings, summary, wiki_data,
                sys.modules[__name__]):
        fn = getattr(mod, name, None)
        if fn is not None:
            return fn
    return None

@sv.on_prefix("", block=False)
async def fgo_any(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    """fgo<任意词>：从者（含用户别名）/ 礼装 / 御主衣服 统一检索。

    内置指令（fgo从者、fgo活动…）有各自的 handler，这里遇到就跳过，
    避免同一条消息被回两遍。
    """
    text = (ev.text or "").strip()
    if not text:
        return
    # 抽卡记录的各种词序（fgo抽卡全部记录 / fgo记录抽卡…）统一走记录卡
    if ("抽卡" in text or "召唤" in text) and "记录" in text:
        if "全部" in text:
            return await _send_summon_card(bot, ev, mode="all")
        m_year = re.search(r"(20\d{2})", text)
        if m_year:
            return await _send_summon_card(bot, ev, mode="year", year=int(m_year.group(1)))
        if "最近" not in text and "年" in text:
            return await _send_summon_card(bot, ev, mode="year")
        return await _send_recent_card(bot, ev)
    if text == "特性索引":
        return await bot.send(
            "旧指令已废弃，请用：fgo特性 / fgo从者特性 <特性> / fgo<特性>特性从者；"
            "fgo特攻 / fgo从者特攻 <类别> / fgo从者特攻对象 <从者> [类别]")
    if text.startswith(KNOWN_SUBCOMMANDS):
        return
    # 末尾数字 = 第几套技能/宝具（fgo所长 2）；只有从者卡用得到
    set_no = 1
    m_set = re.search(r"\s(\d{1,2})$", text)
    if m_set:
        set_no = max(1, min(int(m_set.group(1)), 9))
        text = text[:m_set.start()].strip()
    # 末尾「日 / 国」= 本次查询用日服/国服数据（fgo摩根 日）
    text, region = _split_region(text)
    # 去掉可能残留的空格/标点
    query = text.strip(" 　·・,，。")
    if not query:
        return
    # fgo<从者>素材 / fgo<从者>素材规划：公共素材需求与个人规划
    for suffix in ("素材规划", "素材"):
        if query.endswith(suffix) and len(query) > len(suffix):
            base = query[:-len(suffix)].strip(" 　·・,，。")
            if not base:
                continue
            if suffix == "素材规划":
                from .profile import _send_servant_material_plan

                return await _send_servant_material_plan(
                    bot, ev, base, allow_cno=False, silent=True)
            from .wiki_data import _send_servant_material_public

            return await _send_servant_material_public(
                bot, ev, base, allow_cno=False, silent=True)
    # 特性反查：fgo<特性>特性从者（固定指令已在上面跳过）
    from ..core import trait

    trait_req = trait.parse_query(query)
    if trait_req is not None:
        trait_arg, cls_key, cls_label = trait_req
        return await _send_trait_members_arg(bot, ev, trait_arg, cls_key, cls_label)
    # 旧自由查询写法只给迁移提示，不再出图
    if query.endswith("特攻对象"):
        return await bot.send("旧指令已废弃，请用：fgo从者特攻对象 <从者>")
    if query.endswith("从者"):
        return await bot.send(
            "旧指令已废弃，请用：fgo从者特性 <特性> 或 fgo<特性>特性从者")
    # fgoC呆别名 / fgo奥伯龙别名：查这个条目在机器人里的全部叫法
    if query.endswith("别名") and len(query) > 2:
        return await _alias_query(bot, ev, query[:-2])
    # fgo蓝呆技能 / fgo蓝呆宝具 / fgo蓝呆追加技能：简略式只认名称/别名
    detail_mode = ""
    for token, mode in servant_detail.DETAIL_MODES:
        if query.endswith(token) and len(query) > len(token):
            base = query[:-len(token)].strip(" 　·・,，。")
            if base:
                query, detail_mode = base, mode
                break
    art_mode = False
    if query.endswith("立绘") and len(query) > 2:
        base = query[:-2].strip(" 　·・,，。")
        if base:
            query, art_mode = base, True
    # 「名字 + 职阶」也认（fgo玉藻前 术）：拆出职阶后按职阶过滤
    cls_filter = ""
    m_cls = re.search(r"\s+([^\s]{1,4})$", query)
    if m_cls:
        # parse_servant_query 返回 (名字, 职阶, 星级)；把末尾的职阶词提到前面再解析
        _nm, _cls, _star = parse_servant_query(
            f"{m_cls.group(1)} {query[:m_cls.start()]}")
        if _cls and _nm:
            cls_filter, query = _cls, _nm
    scope = scope_of(ev)
    # 自由查询 fgo<词>：只认名称/别名，数字不当图鉴编号（fgo215 不查 No.215）
    matches = searcher.resolve(query, scope, allow_cno=False)
    # 「名字 + 职阶」的职阶过滤要在别名捷径之前做，否则 fgo玉藻前 术
    # 会被别名捷径直接放行成两条候选
    if cls_filter:
        matches = [(et, [r for r in rows
                         if str(r["servant_class"]).lower() == cls_filter]
                    if et == "servant" else rows)
                   for et, rows in matches]
        matches = [(et, rows) for et, rows in matches if rows]
    if detail_mode:
        matches = [(et, rows) for et, rows in matches if et == "servant"]
        if not matches:
            return
        rows = matches[0][1]
        if len(rows) > 1:
            return await bot.send(candidate_text(rows, parse_servant_query(query)[0] or query))
        return await _send_servant_detail(bot, ev, rows[0], detail_mode, set_no, region)
    if art_mode:
        matches = [(et, rows) for et, rows in matches if et == "servant"]
        if not matches:
            return
        rows = matches[0][1]
        if len(rows) > 1:
            return await bot.send(candidate_text(rows, parse_servant_query(query)[0] or query))
        return await _send_servant_art(bot, ev, rows[0], region)
    # 别名命中（「C呆」→ 阿尔托莉雅·卡斯特、「黑杯」→ 黑之圣杯）直接放行，
    # 自定义别名和内置别名表都算
    from ..core.db import alias_targets

    if alias_store.find(scope, query) or alias_targets(query):
        # 套号要一起带过去，否则 fgo玛修 2 / fgo托勒密 2 永远出第 1 套
        return await _reply_matches(bot, ev, query, matches, set_no=set_no,
                                    region=region)
    # 只认「名称完全一致」或「名称以它开头」：包含匹配（%q%）会让
    # 「fgo你抽到摩根了吗」这种闲聊也命中，不符合「不匹配不响应」
    filtered = []
    for etype, rows in matches:
        if cls_filter and etype == "servant":
            rows = [r for r in rows
                    if str(r["servant_class"]).lower() == cls_filter]
        keep = [r for r in rows
                if (searcher.entity_name(etype, r) or "") in (query,)
                or (searcher.entity_name(etype, r) or "").startswith(query)]
        if keep:
            filtered.append((etype, keep))
    if not filtered:
        logger.debug(f"[FGOUID] 自由检索未命中，静默跳过：{query!r}")
        return
    await _reply_matches(bot, ev, query, filtered, set_no=set_no, region=region)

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
