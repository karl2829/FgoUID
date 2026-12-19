from __future__ import annotations

from . import runtime as _runtime
from .runtime import (
    Bot,
    Event,
    KNOWN_SUBCOMMANDS,
    TYPE_WORDS,
    _alias_parse,
    _alias_query,
    _feedback_list,
    _prewarm_job,
    _rate_limited,
    _reply_matches,
    _send_recent_card,
    _send_servant_art,
    _send_servant_detail,
    _send_summon_card,
    _send_trait_members_arg,
    _split_region,
    alias_store,
    asyncio,
    candidate_text,
    is_admin,
    logger,
    parse_servant_query,
    prewarm_estimate,
    prewarm_status,
    re,
    scope_of,
    searcher,
    servant_detail,
    sv,
)
@sv.on_command(("问题", "反馈", "bug"), block=True)
async def fgo_feedback(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from ..core import feedback

    arg = (ev.text or "").strip()
    if arg.startswith(("列表", "list")):
        return await _feedback_list(bot, ev)
    module, text = feedback.parse(arg)

    # 只发 fgo问题：给格式说明
    if not text:
        if module and module != "其他":
            return await bot.send(
                f"收到模块「{module}」，但还没写问题描述。\n"
                f"补一句就行：fgo问题 {module} <你遇到的情况>")
        return await bot.send(feedback.format_prompt())

    if len(text) < 4:
        return await bot.send("描述太短了，多写几个字我才能定位问题：\n"
                              f"fgo问题 {module} <发生了什么 / 你发的什么指令>")

    no = feedback.add(ev, module, text)
    await bot.send(
        f"已记录 #{no}：模块「{module}」\n"
        f"{text[:120]}{'…' if len(text) > 120 else ''}\n"
        "修好会在群里说。补充信息直接再发一条 fgo问题 就行")


@sv.on_command(("问题列表", "反馈列表"), block=True)
async def fgo_feedback_list(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    await _feedback_list(bot, ev)


@sv.on_command("下载资源", block=True)
async def fgo_prewarm(bot: Bot, ev: Event):
    """按热点优先级在后台连续下载素材（仅管理员），完成后汇报。"""
    if _rate_limited(bot, ev):
        return
    if not is_admin(ev):
        return await bot.send("仅管理员可触发素材下载（GsCore masters）。")
    arg = (ev.text or "").strip()
    full = arg in ("全部", "all")
    tiers = (0, 1, 2, 3, 4) if full else (0, 1, 2)
    budget = 180 * 60 if full else 90 * 60
    if arg.isdigit():                      # 自定义时间预算（分钟）
        budget = max(1, min(int(arg), 240)) * 60
    st = prewarm_status(tiers)
    if st["files_pending"] <= 0:
        return await bot.send(f"热点素材已经全部下完了（{st['files_total']} 个文件）。")
    if _PREWARM_TASK and not _PREWARM_TASK.done():
        return await bot.send(f"后台下载进行中：{st['files_done']}/{st['files_total']}，"
                              "完成后会汇报。")
    est = prewarm_estimate(st["bytes_remaining"], st["bps"])
    _PREWARM_TASK = asyncio.create_task(_prewarm_job(bot, tiers, budget))
    _runtime._bg_tasks.add(_PREWARM_TASK)
    _PREWARM_TASK.add_done_callback(_runtime._bg_tasks.discard)
    mb = st["bytes_remaining"] / 1024 / 1024
    scope = "全部素材" if full else "热点素材（头像 → 五星全部立绘 → 技能图标）"
    await bot.send(f"开始后台下载{scope}：{st['files_pending']} 个文件 / 约 {mb:.0f}MB，"
                   f"图片数据量大，预计约 {est} 分钟。\n下载完成后汇报结果。")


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


@sv.on_command("别名", block=True)
async def fgo_alias(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from ..core.db import alias_targets, alias_total, entity_name_exists

    scope = scope_of(ev)
    action, rest = _alias_parse(ev.text or "")

    if action == "list":
        custom = alias_store.list_of(scope)
        head = (f"叫法库：内置 {alias_total():,} 条（玩家约定俗成的），"
                f"大家又加了 {len(custom)} 条")
        tip = ("· 查某个从者有哪些叫法：fgo别名 奥伯龙　（或 fgo奥伯龙别名）\n"
               "· 加叫法：fgo别名 添加 <名称> <叫法>\n"
               "· 删叫法：fgo别名 删除 <叫法>")
        return await bot.send(head + "\n" + tip + "\n\n" + alias_store.describe(custom))

    if action == "query":
        return await _alias_query(bot, ev, rest)

    if action == "del":
        alias = rest.strip()
        if not alias:
            return await bot.send("用法：fgo别名 删除 <叫法>")
        removed = alias_store.remove(scope, alias)
        if removed:
            return await bot.send(f"已删除别名「{removed['alias']}」")
        if alias_targets(alias):
            return await bot.send(
                f"「{alias}」是内置叫法（玩家约定俗成的），删不掉——"
                "删了大家对它就查不到了")
        return await bot.send(f"没找到别名「{alias}」")

    # ---- 添加 ----
    tokens = rest.split()
    if len(tokens) < 2:
        return await bot.send(
            "用法：fgo别名 添加 <名称> <叫法>\n"
            "例：fgo别名 添加 蓝呆 棉被王\n"
            "（名称可以是全名，也可以用它已有的叫法）")
    etype = None
    if tokens[0] in TYPE_WORDS and len(tokens) >= 3:
        etype = TYPE_WORDS[tokens[0]]
        tokens = tokens[1:]
    alias = tokens[-1]
    target = " ".join(tokens[:-1]).strip()

    matches = searcher.resolve(target, scope, allow_cno=False)
    if etype:
        matches = [(t, rows) for t, rows in matches if t == etype]
    if not matches:
        return await bot.send(f"没找到「{target}」，先在前面加上类型试试（从者/礼装/御主衣服）")
    total = sum(len(rows) for _, rows in matches)
    if total > 1:
        lines = [f"「{target}」有 {total} 个候选，请写清楚是哪一个（可在前面加类型）："]
        lines += [f"· {searcher.describe_hit(t, r)}" for t, rows in matches for r in rows[:5]]
        return await bot.send("\n".join(lines))

    etype_one, rows_one = matches[0]
    row = rows_one[0]
    name = searcher.entity_name(etype_one, row)
    eid = str(row["id"])

    # 内置叫法优先：已经指向同一条目的，不用重复加；指向别人才算冲突。
    # 同一从者在库里可能有多个 id（100100 / 900900 都叫阿尔托莉雅），按名字判等。
    def _same_target(other_t: str, other_i: str) -> bool:
        if other_t != etype_one:
            return False
        if str(other_i) == eid:
            return True
        try:
            from ..core.db import load_entity

            a = load_entity(etype_one, eid)
            b = load_entity(etype_one, str(other_i))
            return bool(a and b and a.get("name") and a.get("name") == b.get("name"))
        except Exception:
            return False

    if entity_name_exists(alias):
        return await bot.send(f"「{alias}」是正式名，不能作为别名；直接发这个名字即可")

    builtin = alias_targets(alias)
    if builtin:
        if any(_same_target(t, i) for t, i in builtin):
            return await bot.send(
                f"「{alias}」本来就是{searcher.TYPE_CN[etype_one]}「{name}」的内置叫法，"
                "直接发就行")
        return await bot.send(
            f"「{alias}」已经被内置别名表指向别的条目了，换一个叫法吧")

    status = alias_store.add(scope, alias, etype_one, eid, name, by=ev.user_id)
    if status == "reserved":
        return await bot.send(f"「{alias}」是内置指令词，换一个吧")
    if status == "bad":
        return await bot.send("别名不能为空，且不超过 20 个字")
    if status == "exists":
        return await bot.send(f"「{alias}」已经指向 {searcher.TYPE_CN[etype_one]}「{name}」了")
    if status == "conflict":
        return await bot.send(
            f"「{alias}」已经被别的条目占用了，先发「fgo别名 删除 {alias}」再添加")
    return await bot.send(
        f"已记住：「{alias}」= {searcher.TYPE_CN[etype_one]}「{name}」✅\n"
        f"以后直接发 fgo{alias} 就行（全机器人共用，谁加的大家都能用）")
