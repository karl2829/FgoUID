from __future__ import annotations

from .runtime import (
    Bot,
    Event,
    MessageSegment,
    _rate_limited,
    asyncio,
    image_on,
    logger,
    quality_of,
    re,
    sv,
)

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
