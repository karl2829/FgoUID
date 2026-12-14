#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""已退役：日服/国服卡模型不再分表，统一由 ``sync_cards_all.py`` 写入。

``data/servant_cards.json`` 一项里同时含 CN/JP 两个投影，落库为
``servant_card_entities(id, current_data, latest_data)``；不再单独读
``servant_cards_jp.json``，也不再写 ``servant_cards(region='JP')``。

保留这个文件名只为兼容旧文档/旧 cron，参数不再处理，一律转调
``sync_cards_all.py``。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

TARGET = Path(__file__).with_name("sync_cards_all.py")


def _passthrough(argv: list[str]) -> list[str]:
    """只转发新脚本认识的参数（--wiki / --check），旧参数静默忽略。"""
    out: list[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--wiki" and i + 1 < len(argv):
            out += [a, argv[i + 1]]
            i += 2
            continue
        if a.startswith("--wiki=") or a == "--check":
            out.append(a)
        i += 1
    return out


def main(argv: list[str] | None = None) -> int:
    args = _passthrough(list(sys.argv[1:] if argv is None else argv))
    print(f"[retired] {Path(__file__).name} 已并入 {TARGET.name}，转调中……")
    return subprocess.call([sys.executable, str(TARGET), *args])


if __name__ == "__main__":
    raise SystemExit(main())
