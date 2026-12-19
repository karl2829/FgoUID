from __future__ import annotations

from .runtime import (
    Bot,
    Event,
    _waifu_impl,
    sv,
)

@sv.on_fullmatch(("今日老公", "今日老公", "老公"), block=True)
async def fgo_husband(bot: Bot, ev: Event):
    return await _waifu_impl(bot, ev, kind="husband")

@sv.on_fullmatch(("今日老婆", "今日老婆", "老婆"), block=True)
async def fgo_waifu(bot: Bot, ev: Event):
    return await _waifu_impl(bot, ev, kind="wife")
