from __future__ import annotations

from . import runtime as _runtime
from .runtime import (
    Bot,
    Event,
    _qq_targets,
    _rate_limited,
    blacklist_mod,
    sv,
)
@sv.on_command(("拉黑", "屏蔽"), block=True)
async def fgo_block(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能用这个指令（GsCore 配置里的 masters）")
    raw = (ev.text or "").strip()
    act, _, rest = raw.partition(" ")
    if act in ("解除", "解黑", "移除", "删"):
        ev2 = ev
        ev2.text = rest
        return await fgo_unblock(bot, ev2)
    if act in ("列表", "名单", "list"):
        return await fgo_block_list(bot, ev)
    targets = _qq_targets(ev, ev.text or "")
    if not targets:
        return await bot.send("用法：fgo拉黑 <QQ号>　｜　fgo拉黑 解除 <QQ>　｜　fgo拉黑 列表")
    ok, skipped = [], []
    for q in targets:
        r = blacklist_mod.add(q)
        (ok if r == "ok" else skipped).append((q, r))
    lines = []
    if ok:
        lines.append(f"已拉黑 {len(ok)} 个：" + "、".join(q for q, _ in ok))
        lines.append("他们之后发 fgo 指令不会得到任何回复")
    for q, r in skipped:
        lines.append({"exists": f"{q} 已经在黑名单里了",
                      "admin": f"{q} 是机器人管理员，不能拉黑",
                      "bad": f"{q} 不是有效 QQ 号",
                      "fail": f"{q} 写入失败（可能是 GsCore 配置不可写）"}.get(r, f"{q} 失败"))
    await bot.send("\n".join(lines))


@sv.on_command(("解黑", "解除屏蔽"), block=True)
async def fgo_unblock(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能用这个指令（GsCore 配置里的 masters）")
    targets = _qq_targets(ev, ev.text or "")
    if not targets:
        return await bot.send("用法：fgo解黑 <QQ号>")
    done, missing = [], []
    for q in targets:
        (done if blacklist_mod.remove(q) == "ok" else missing).append(q)
    lines = []
    if done:
        lines.append("已解除：" + "、".join(done))
    if missing:
        lines.append("不在名单里：" + "、".join(missing))
    await bot.send("\n".join(lines))


@sv.on_command(("黑名单", "拉黑列表"), block=True)
async def fgo_block_list(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能看这个（GsCore 配置里的 masters）")
    await bot.send(blacklist_mod.describe())


@sv.on_command(("添加白名单", "加白名单", "加入白名单", "加白"), block=True)
async def fgo_allow_add(bot: Bot, ev: Event):
    """把 QQ 加进「记住我」白名单（管理员）。"""
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能用这个指令（GsCore 配置里的 masters）")
    from ..core import self_login

    raw = (ev.text or "").strip()
    if raw in ("", "列表", "名单", "list"):
        return await bot.send(self_login.describe_allow())
    targets = _qq_targets(ev, raw)
    if not targets:
        return await bot.send("用法：fgo添加白名单 <QQ号>　｜　fgo删除白名单 <QQ>　｜　fgo白名单列表")
    ok, skipped = [], []
    for q in targets:
        r = self_login.allow_add(q)
        if r == "ok":
            ok.append(q)
        else:
            skipped.append((q, r))
    lines = []
    if ok:
        lines.append(f"已加入白名单 {len(ok)} 个：" + "、".join(ok))
        lines.append("他们发 fgo确认 记住我 时会记住 access_key")
    for q, r in skipped:
        lines.append({"exists": f"{q} 已经在白名单里了",
                      "env": f"{q} 已在环境变量白名单里",
                      "bad": f"{q} 不是有效 QQ 号",
                      "fail": f"{q} 写入失败（数据目录不可写？）"}.get(r, f"{q} 失败"))
    await bot.send("\n".join(lines))


@sv.on_command(("删除白名单", "移除白名单", "取消白名单", "解白"), block=True)
async def fgo_allow_remove(bot: Bot, ev: Event):
    """把 QQ 移出「记住我」白名单（管理员）。"""
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能用这个指令（GsCore 配置里的 masters）")
    from ..core import self_login

    targets = _qq_targets(ev, ev.text or "")
    if not targets:
        return await bot.send("用法：fgo删除白名单 <QQ号>　｜　fgo白名单列表")
    done, skipped = [], []
    for q in targets:
        r = self_login.allow_remove(q)
        if r == "ok":
            done.append(q)
        else:
            skipped.append((q, r))
    lines = []
    if done:
        lines.append("已移出白名单：" + "、".join(done))
    for q, r in skipped:
        lines.append({"env": f"{q} 在环境变量白名单里，指令删不掉（改 FGOUID_REMEMBER_UIDS）",
                      "missing": f"{q} 不在白名单里",
                      "bad": f"{q} 不是有效 QQ 号",
                      "fail": f"{q} 写入失败（数据目录不可写？）"}.get(r, f"{q} 失败"))
    await bot.send("\n".join(lines))


@sv.on_command(("白名单列表", "记住列表", "记住白名单"), block=True)
async def fgo_allow_list(bot: Bot, ev: Event):
    """看「记住我」白名单（管理员）。"""
    if _rate_limited(bot, ev):
        return
    if not blacklist_mod.is_admin(ev.user_id):
        return await bot.send("只有机器人管理员能用这个指令（GsCore 配置里的 masters）")
    from ..core import self_login

    await bot.send(self_login.describe_allow())
