from __future__ import annotations

from .runtime import (
    Bot,
    Event,
    TYPE_WORDS,
    _alias_parse,
    _alias_query,
    _rate_limited,
    alias_store,
    scope_of,
    searcher,
    sv,
)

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
