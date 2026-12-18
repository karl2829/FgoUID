# -*- coding: utf-8 -*-
"""立绘缓存文件名的唯一规则（随机立绘 / 热点预热共用）。"""
from __future__ import annotations

import hashlib


def art_cache_name(servant_id: str, url: str, canonical_url: str = "") -> str:
    """返回某张立绘在 art_v2 缓存里的文件名。

    - 与 ``art_url`` 相同的再临立绘用 ``art_<sid>.png``（兼容老婆卡/旧路径）；
    - 其余再临/灵衣按 URL 哈希：``art_<sid>_<sha1[:10]>.png``。
    """
    sid = str(servant_id)
    if canonical_url and url == canonical_url:
        return f"art_{sid}.png"
    return f"art_{sid}_{hashlib.sha1(str(url).encode('utf-8')).hexdigest()[:10]}.png"
