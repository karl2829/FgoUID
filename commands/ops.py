from __future__ import annotations

from . import runtime as _runtime
from ..core.prewarm import DEFAULT_BUDGET, DEFAULT_TIERS, FULL_TIERS
from .runtime import (
    Bot,
    Event,
    HELP_IMG,
    HELP_TEXT,
    MessageSegment,
    _feedback_list,
    _qq_targets,
    _rate_limited,
    _session_left,
    asyncio,
    blacklist_mod,
    get_help_png,
    image_on,
    is_admin,
    logger,
    prewarm_estimate,
    prewarm_status,
    quality_of,
    sv,
)

@sv.on_fullmatch("测试", block=True)
async def fgo_ping(bot: Bot, ev: Event):
    await bot.send("FGOUID 插件链路正常 ✅")

@sv.on_fullmatch("", block=True)
async def fgo_bare(bot: Bot, ev: Event):
    return await fgo_help(bot, ev)

@sv.on_fullmatch("帮助", block=True)
async def fgo_help(bot: Bot, ev: Event):
    if _rate_limited(bot, ev):
        return
    if not image_on(ev):
        return await bot.send(HELP_TEXT)
    # 三级降级：服务器端渲染 → 仓库内预渲染图 → 纯文字
    try:
        png = await get_help_png(quality_of(ev))
    except Exception as e:
        logger.warning(f"[FGOUID] 帮助图渲染失败，降级：{e}")
        png = None
    if png:
        return await bot.send(MessageSegment.image(png))
    if HELP_IMG.is_file():
        return await bot.send(MessageSegment.image(HELP_IMG))
    await bot.send(HELP_TEXT)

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
    """在后台下载素材（仅管理员）：默认 T0+T1 基础热点，全部才带其余素材。"""
    if _rate_limited(bot, ev):
        return
    if not is_admin(ev):
        return await bot.send("仅管理员可触发素材下载（GsCore masters）。")
    arg = (ev.text or "").strip()
    if arg in ("状态", "status"):
        st = prewarm_status(DEFAULT_TIERS)
        lines = [
            f"T0+T1 基础素材：{st['files_done']}/{st['files_total']} 个文件已就绪，"
            f"剩余 {st['files_pending']} 个（约 {st['bytes_remaining'] / 1024 / 1024:.0f}MB）。",
        ]
        if st["failed"]:
            lines.append(f"失败冷却中：{st['failed']} 个"
                         "（发 fgo下载资源 重试 可清除冷却）。")
        if _runtime.is_prewarm_running():
            lines.append("后台下载进行中。")
        return await bot.send("\n".join(lines))
    if arg in ("重试", "retry"):
        if _runtime.is_prewarm_running():
            return await bot.send("后台下载进行中，稍后再重试失败项。")
        n = _runtime.prewarm_clear_failed(DEFAULT_TIERS)
        return await bot.send(f"已清除 {n} 条失败冷却，重新发 fgo下载资源 开始补下。")
    full = arg in ("全部", "all")
    tiers = FULL_TIERS if full else DEFAULT_TIERS
    budget = 180 * 60 if full else DEFAULT_BUDGET
    if arg.isdigit():                      # 自定义时间预算（分钟）
        budget = max(1, min(int(arg), 240)) * 60
    st = prewarm_status(tiers)
    if st["files_pending"] <= 0:
        return await bot.send(f"素材已经全部就绪（{st['files_total']} 个文件）。")
    if _runtime.is_prewarm_running():
        return await bot.send(f"后台下载进行中：{st['files_done']}/{st['files_total']}，"
                              "完成后会汇报。")
    est = prewarm_estimate(st["bytes_remaining"], st["bps"])
    if _runtime.start_prewarm(tiers, budget, bot) is None:
        return await bot.send("后台下载已在运行，完成后会汇报。")
    mb = st["bytes_remaining"] / 1024 / 1024
    scope = "全部素材（T0-T4）" if full else "T0+T1 基础素材（头像+道具图标+技能图标+五星单张立绘）"
    await bot.send(f"开始后台下载{scope}：{st['files_pending']} 个文件 / 约 {mb:.0f}MB，"
                   f"预计约 {est} 分钟。\n下载完成后汇报结果。")

@sv.on_fullmatch(("诊断", "自检"), block=True)
async def fgo_diag(bot: Bot, ev: Event):
    """出问题先发这个：数据版本 / 素材 / 渲染 / 账号状态。"""
    if _rate_limited(bot, ev):
        return
    from ..core import diag, profile_store

    uid = profile_store.uid_of(ev.user_id)
    try:
        text = diag.report(uid, _session_left(str(ev.user_id)))
    except Exception as e:
        logger.warning(f"[FGOUID] 自检失败：{e}")
        return await bot.send("自检执行失败，把这条反馈给我：fgo问题 其他 自检失败")
    await bot.send(text)
