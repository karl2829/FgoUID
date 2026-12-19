# -*- coding: utf-8 -*-
"""排名/统计前三名徽章：三张资产存在、尺寸一致、互不相同（金银铜+1/2/3）。"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def test_rank_assets_are_192_and_distinct():
    data = []
    for i in (1, 2, 3):
        p = ROOT / "assets" / f"rank_{i}.png"
        assert p.is_file()
        raw = p.read_bytes()
        assert raw[:8] == b"\x89PNG\r\n\x1a\n"
        with Image.open(p) as im:
            assert im.size == (192, 192)
            assert im.mode == "RGBA"
        data.append(raw)
    assert len(set(data)) == 3
