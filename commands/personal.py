from __future__ import annotations

from . import runtime as _runtime
from .runtime import (
    BOND_TTL,
    Bot,
    CLASS_CN,
    Event,
    MessageSegment,
    NORMAL7,
    _CLS_FULL,
    _CLS_ORDER,
    _bond_ce_lookup,
    _bond_parse,
    _bond_rank_impl,
    _bond_send,
    _rate_limited,
    _split_region,
    asyncio,
    candidate_text,
    find_servants,
    image_on,
    logger,
    parse_servant_query,
    quality_of,
    scope_of,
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


@sv.on_command(("羁绊户口", "户口"), block=True)
async def fgo_bond_rank_cmd(bot: Bot, ev: Event):
    """羁绊户口：按「能吃几张羁绊加成礼装」分组（新名字；旧的 fgo从者羁绊户口 仍走 从者 路由）。"""
    if _rate_limited(bot, ev):
        return
    await _bond_rank_impl(bot, ev, (ev.text or "").strip())


@sv.on_command(("羁绊加成", "羁绊加成礼装"), block=True)
async def fgo_bond_bonus(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    from ..core.db import (bond_bonus_for_svt, bond_bonus_list, bond_bonus_one,
                          bond_bonus_servants, find_servants)

    scope = scope_of(ev)
    arg = (ev.text or "").strip()

    # 翻页
    if arg in ("下一页", "下页", "next"):
        st = _runtime._BOND_STATE.get(scope)
        if not st or time.time() - st["ts"] > BOND_TTL:
            return await bot.send("先查一张礼装吧：fgo羁绊加成 献给幸福的新娘")
        st["ts"] = time.time()
        return await _bond_send(bot, ev, st["ce_no"], st["page"] + 1,
                                st.get("all", False), st.get("cls", ""))

    name, cls, show_all = _bond_parse(arg)

    # 无参数：列出全部限定条件礼装
    if not name and not cls:
        rows = bond_bonus_list()
        if not rows:
            return await bot.send("羁绊加成礼装数据还没同步（跑 tools/sync_bond_bonus.py）")
        lines = ["羁绊加成礼装（按从者特性生效，满破 +20%）："]
        for r in rows:
            tag = "（日服）" if r["server"] == "日服" else ""
            lines.append(f"· No.{r['ce_no']}　{r['name']}　{r['cond']}　{r['total']} 名{tag}")
        lines.append("查详情：fgo羁绊加成 献给幸福的新娘 剑")
        lines.append("按职阶反查（戴冠战用）：fgo羁绊加成 术")
        lines.append("特殊职阶：fgo羁绊加成 献给幸福的新娘 ex")
        return await bot.send("\n".join(lines))

    # ① 只给职阶：反查这个职阶下所有生效的羁绊加成礼装
    if not name and cls:
        return await _bond_send(bot, ev, "", 0, True, cls)

    # ② 礼装 → 达标从者（默认常规七骑 + 5★/4★，ex 看特殊职阶）
    ce = _bond_ce_lookup(name, scope)
    if ce:
        return await _bond_send(bot, ev, ce["ce_no"], 0,
                                show_all or bool(cls), cls or NORMAL7)

    # ② 从者 → 能吃到哪些
    svts = find_servants(name or arg)
    exact = [r for r in svts if str(r["name"]) == (name or arg)]
    if exact:
        svts = exact
    if svts:
        names = {r["name"] for r in svts}
        if len(names) > 1:
            lines = [f"「{name or arg}」命中 {len(names)} 位从者，写全名再试："]
            lines += [f"· {r['name']}　{CLASS_CN.get(str(r['servant_class']).lower(), '')}"
                      f" {r['rarity']}★" for r in svts[:8]]
            return await bot.send("\n".join(lines))
        row = svts[0]
        ces = bond_bonus_for_svt(row["id"])
        if not ces:
            return await bot.send(f"「{row['name']}」吃不到限定条件型羁绊加成礼装")
        lines = [f"{row['name']} 能吃到："]
        for c in ces:
            lines.append(f"· No.{c['ce_no']}　{c['name']}　{c['cond']}　{c['mx']}")
        lines.append("（指条件限定礼装；无条件的通用礼装对谁都生效）")
        return await bot.send("\n".join(lines))

    return await bot.send(
        f"没找到「{name or arg}」。\n"
        "用法：fgo羁绊加成 献给幸福的新娘　/　加职阶 fgo羁绊加成 献给幸福的新娘 剑\n"
        "　　　加「全部」看三星以下：fgo羁绊加成 献给幸福的新娘 全部")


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
