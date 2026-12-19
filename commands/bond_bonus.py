from __future__ import annotations

from . import runtime as _runtime
from .runtime import (
    BOND_TTL,
    Bot,
    CLASS_CN,
    Event,
    NORMAL7,
    _bond_ce_lookup,
    _bond_parse,
    _bond_rank_impl,
    _bond_send,
    _rate_limited,
    scope_of,
    sv,
    time,
)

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
