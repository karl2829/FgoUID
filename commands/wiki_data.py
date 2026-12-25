from __future__ import annotations

from .runtime import (
    Bot,
    CLASS_CN,
    Event,
    MessageSegment,
    _CLS_FULL,
    _CLS_ORDER,
    _bond_rank_impl,
    _coins_impl,
    _rate_limited,
    _send_art_arg,
    _send_servant_material_card,
    _send_detail_arg,
    _send_tokou_category_arg,
    _send_tokou_index_card,
    _send_tokou_object_arg,
    _send_trait_arg,
    _send_trait_index_card,
    _split_region,
    candidate_text,
    find_ces,
    find_mystic_codes,
    find_servants,
    image_on,
    logger,
    parse_servant_query,
    quality_of,
    re,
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
    if name.startswith("素材规划"):
        from .profile import _send_servant_material_plan

        return await _send_servant_material_plan(bot, ev, name[len("素材规划"):].strip())
    if name.startswith("素材"):
        return await _send_servant_material_public(bot, ev, name[len("素材"):].strip())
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

async def _send_servant_material_public(bot: Bot, ev: Event, arg: str, *,
                                        allow_cno: bool = True,
                                        silent: bool = False) -> None:
    """公共从者素材需求；不读登录快照。后缀式只认名称/别名（allow_cno=False）。"""
    if not arg:
        return await bot.send(
            "用法：fgo从者素材 <从者名/编号> ／ fgo<从者名>素材\n"
            "例如：fgo从者素材 领主洛格雷斯 / fgo领主洛格雷斯素材")
    rows = find_servants(arg, allow_cno=allow_cno)
    if not rows:
        if silent:
            return
        return await bot.send(f"未找到从者：{arg}")
    if len(rows) > 1:
        shown = parse_servant_query(arg)[0] or arg
        return await bot.send(candidate_text(rows, shown))
    await _send_servant_material_card(bot, ev, rows[0], personal=False)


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

@sv.on_command(("羁绊礼装从者", "羁绊礼装"), block=True)
async def fgo_bond_ce(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from ..core.db import bond_ce_of, bond_ce_owner, find_ce, find_servants

    arg = (ev.text or "").strip()
    if not arg:
        return await bot.send(
            "用法：fgo羁绊礼装从者 <礼装名或从者名>\n"
            "· 查礼装 → 归属从者：fgo羁绊礼装从者 星之王冠\n"
            "· 查从者 → 羁绊礼装：fgo羁绊礼装从者 阿尔托莉雅")

    # ① 先当从者：列他的羁绊礼装（同名不同职阶按职阶/编号区分）
    svts = find_servants(arg)
    exact = [r for r in svts if str(r["name"]) == arg]   # 名字完全一致就先只用这几条
    if exact:
        svts = exact
    if svts:
        names = {r["name"] for r in svts}
        if len(names) > 1:
            lines = [f"「{arg}」命中 {len(names)} 位从者，写全名或加职阶再试："]
            for r in svts[:8]:
                lines.append(f"· {r['name']}　{CLASS_CN.get(str(r['servant_class']).lower(), '')}"
                             f" {r['rarity']}★")
            return await bot.send("\n".join(lines))
        row = svts[0]
        ces = bond_ce_of(row["id"])
        if not ces:
            return await bot.send(f"「{row['name']}」还没有羁绊礼装（羁绊礼装随羁绊等级开放）")
        lines = [f"{row['name']} 的羁绊礼装："]
        for c in ces:
            lines.append(f"· No.{c['ce_id']}　{c['name']}")
        lines.append(f"想看效果直接发 fgo{ces[0]['name']}")
        return await bot.send("\n".join(lines))

    # ② 再当礼装：查归属从者
    ce = find_ce(arg)
    owner = bond_ce_owner(ce["id"]) if ce else ""
    if owner:
        rows = [r for r in find_servants(owner) if str(r["id"]) == owner] or find_servants(owner)
        name = rows[0]["name"] if rows else f"svtId {owner}"
        cls = CLASS_CN.get(str(rows[0]["servant_class"]).lower(), "") if rows else ""
        return await bot.send(
            f"「{ce['name']}」是 {name}{('（' + cls + '）') if cls else ''} 的羁绊礼装")
    if ce:
        return await bot.send(f"「{ce['name']}」不是羁绊礼装，没有归属从者")
    return await bot.send(f"没找到「{arg}」对应的从者或礼装")

@sv.on_command(("待强化", "强化列表", "强化待办"), block=True)
async def fgo_strengthen_list(bot: Bot, ev: Event):
    """日服已开强化本、国服还没开的从者列表（数据来自 fgo-wiki 契约）。"""
    if _rate_limited(bot, ev):
        return
    if image_on(ev):
        try:
            from ..core import strengthen_card

            model = strengthen_card.build()
            if model.get("total"):
                png = await strengthen_card.get_strengthen_png(model, quality_of(ev))
                if png:
                    return await bot.send(MessageSegment.image(png))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"[FGOUID] 待强化卡渲染失败，降级文字：{e}")
    from ..core.db import _conn

    con = _conn()
    try:
        rows = con.execute(
            "SELECT svt_name_cn, cls, rarity FROM svt_strengthening GROUP BY svt_id"
        ).fetchall()
    finally:
        con.close()
    if not rows:
        return await bot.send("目前没有「日服已强化、国服未开」的从者。")
    by_cls: dict[str, list[tuple[str, int]]] = {}
    for name, cls, rarity in rows:
        by_cls.setdefault(str(cls or ""), []).append((str(name or ""), int(rarity or 0)))
    lines = [f"【待强化】共 {len(rows)} 位（日服已开强化，国服尚未实装）", ""]
    for cls in _CLS_ORDER:
        items = by_cls.get(cls) or []
        if not items:
            continue
        items.sort(key=lambda x: -x[1])
        lines.append(f"· {_CLS_FULL.get(cls, cls)}（{len(items)}）："
                     + "、".join(n for n, _ in items))
    lines += ["", "查细则：fgo强化 <从者名/别名>（如 fgo强化 特斯拉）"]
    await bot.send("\n".join(lines))

@sv.on_command(("强化", "强化详情"), block=True)
async def fgo_strengthen_detail(bot: Bot, ev: Event):
    """某个从者的待强化细则：技能/宝具、国服当前效果、日服强化后效果、强化本。"""
    if _rate_limited(bot, ev):
        return
    q, _region = _split_region((ev.text or "").strip())
    if not q:
        return await bot.send("用法：fgo强化 <从者名/别名>，例如 fgo强化 特斯拉")
    rows = find_servants(q)
    if not rows:
        return await bot.send(f"未找到从者：{q}")
    if len(rows) > 1:
        # 同名多职阶时，只要其中一位有待强化就直接用它，免去报职阶
        from ..core.db import _conn as _c0

        con0 = _c0()
        try:
            hit = [str(r["id"]) for r in rows if con0.execute(
                "SELECT 1 FROM svt_strengthening WHERE svt_id = ? LIMIT 1",
                (str(r["id"]),)).fetchone()]
        finally:
            con0.close()
        if len(hit) == 1:
            rows = [r for r in rows if str(r["id"]) == hit[0]]
        else:
            shown = parse_servant_query(q)[0] or q
            return await bot.send(candidate_text(rows, shown))
    sid = str(rows[0]["id"])
    from ..core.db import _conn

    con = _conn()
    try:
        ent = con.execute(
            "SELECT svt_name_cn, svt_name_jp, cls, rarity FROM svt_strengthening"
            " WHERE svt_id = ? LIMIT 1", (sid,)).fetchone()
        items = con.execute(
            "SELECT kind, num, name_cn, name_jp, quest_id, detail_cn, detail_jp,"
            " quest_name, opened_date FROM svt_strengthening WHERE svt_id = ?"
            " ORDER BY kind, num", (sid,)).fetchall()
        qnames = {}
        if items:
            qids = [int(i[4]) for i in items if int(i[4] or 0)]
            if qids:
                for r in con.execute(
                        "SELECT id, name FROM quest_names WHERE id IN (%s)"
                        % ",".join("?" * len(qids)), qids):
                    qnames[int(r[0])] = str(r[1] or "")
    finally:
        con.close()
    if not items:
        return await bot.send(f"{rows[0].get('name') or q} 目前没有待强化（或国服已实装强化）。")
    name = ent[0] if ent else (rows[0].get("name") or q)
    lines = [f"【{name}】待强化 {len(items)} 项（日服已开、国服未开）"]
    for kind, num, ncn, njp, qid, dcn, djp, qname, qdate in items:
        label = "技能" if str(kind) == "skill" else "宝具"
        qid = int(qid or 0)
        qn = qname or qnames.get(qid)
        when = f"（{qdate} 开放）" if qdate else ""
        lines.append("")
        lines.append(f"· {label}{num}：{ncn} → {njp or ncn}")
        lines.append(f"  强化本：{qn or (f'#{qid}' if qid else '未知')}{when}")
        if dcn:
            lines.append(f"  国服：{dcn}")
        if djp:
            lines.append(f"  日服：{djp}")
    lines += ["", f"看日服卡：fgo{rows[0]['name'] or q} 日"]
    await bot.send("\n".join(lines))
