from __future__ import annotations

from . import runtime as _runtime
from .runtime import (
    Bot,
    Event,
    TEAMS_MAX,
    TEAMS_MIN,
    _rate_limited,
    _split_quest_servant,
    _teams_for,
    _teams_ops,
    _teams_query,
    _teams_quest_config,
    _teams_turn,
    re,
    sv,
)
@sv.on_command(("阵容", "配队", "队伍"), block=True)
async def fgo_teams(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    """Chaldea 玩家共享阵容：默认取当前活动最高难度周回本的前 3 队。"""

    arg = (ev.text or "").strip()

    # ⓪ 关卡配置 / 敌方配置：fgo阵容配置 / fgo阵容敌方配置（可带关卡参数）
    from ..core import quest_config_card as _qcard

    cfg_kind, cfg_arg = _qcard.parse_command_arg(arg)
    if cfg_kind:
        return await _teams_quest_config(bot, ev, cfg_arg, cfg_kind)

    # ① 查某队操作：fgo阵容 2操作 / fgo阵容 2详细操作
    m_ops = re.search(r"(\d{1,2})\s*(?:详细)?操作", arg)
    if m_ops:
        return await _teams_ops(bot, ev, int(m_ops.group(1)))

    # ② 数量：结尾的数字 1~8 = 显示几队（默认 4）
    per_page = None
    m_num = re.search(r"(?:^|\s)(\d{1,2})\s*$", arg)
    if m_num and TEAMS_MIN <= int(m_num.group(1)) <= TEAMS_MAX:
        per_page = int(m_num.group(1))
        arg = arg[:m_num.start()].strip()

    # ③ 追问：单个数字（1~2、6~15）= 看第 N 队的操作
    if arg.isdigit() and 1 <= int(arg) <= 15 and len(arg) <= 2:
        return await _teams_ops(bot, ev, int(arg))

    # ④ 没给关卡 → 当前活动最高难度
    if not arg:
        return await _teams_query(bot, ev, None, per_page=per_page)

    # ④ 口语化的「最高难度」也认（90++/90+/最高）
    if arg in ("最高难度", "最高", "顶配", "90++", "90+", "90+++", "90"):
        return await _teams_query(bot, ev, None, per_page=per_page)

    # ⑤ 先拆「关卡 + 从者」两段式（术冠 伊什塔尔）
    qpart, paired = _split_quest_servant(arg)
    if paired:
        if await _teams_for(bot, ev, qpart, paired, per_page=per_page):
            return
        # 拆错了（比如「弓 5星 伊什塔尔」）：整串再当从者查询试一次
        from ..core.db import find_servants as _fs

        svts = _fs(arg)
        if svts and len({r["name"] for r in svts}) == 1:
            return await _teams_query(bot, ev, None, per_page=per_page,
                                      svt_ids=tuple(int(r["id"]) for r in svts))
        return await bot.send(f"没找到关卡「{qpart}」，试试 fgo阵容 弓冠 或 fgo阵容 94150847")

    # ⑥ 先按从者名筛（从者在当前活动最高难度里出现过）
    from ..core.db import find_servants

    svts = find_servants(arg)
    exact = [r for r in svts if str(r["name"]) == arg]   # 名字完全一致就先只用这几条
    if exact:
        svts = exact
    if svts:
        names = {r["name"] for r in svts}
        if len(names) == 1:
            return await _teams_query(bot, ev, None, per_page=per_page,
                                      svt_ids=tuple(int(r["id"]) for r in svts))
        lines = [f"「{arg}」命中 {len(svts)} 位从者，加职阶或星级再试："]
        for r in svts[:8]:
            lines.append(f"· {r['name']}　{r['servant_class']} {r['rarity']}★")
        lines.append("例：fgo阵容 弓 5星 伊什塔尔")
        return await bot.send("\n".join(lines))

    # ⑦ 关卡名 / 活动名（含国服还没有的，走日服前瞻）
    if await _teams_for(bot, ev, arg, per_page=per_page):
        return
    await bot.send(
        f"没找到「{arg}」对应的关卡或从者。\n"
        "用法：fgo阵容（当前活动）／fgo阵容 弓冠／fgo阵容 94150847／"
        "fgo阵容 伊什塔尔／fgo阵容 术冠 伊什塔尔\n"
        "数量：fgo阵容 4 ／ fgo阵容 术冠 伊什塔尔 5（3~5 队，默认 3）")


@sv.on_command("冠位下一页", block=True)
async def fgo_teams_next(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    return await _teams_turn(bot, ev, 1)
