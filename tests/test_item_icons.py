# -*- coding: utf-8 -*-
"""道具图标统一缓存名。"""
from __future__ import annotations

from core import item_icons


def test_cache_name_is_url_hash_and_stable():
    a = item_icons.cache_name("https://static.atlasacademy.io/CN/Items/46.png")
    b = item_icons.cache_name("https://static.atlasacademy.io/CN/Items/46.png")
    c = item_icons.cache_name("https://static.atlasacademy.io/CN/Items/100.png")
    assert a == b
    assert a != c
    assert a.startswith("item_") and a.endswith(".png")
    assert len(a) == len("item_") + 12 + len(".png")
    assert item_icons.cache_name("") == ""


def test_asset_for_id_uses_item_names_url():
    iid = 46
    url = item_icons.url_for_id(iid)
    assert url
    assert item_icons.asset_for_id(iid) == item_icons.cache_name(url)


def test_url_for_id_falls_back_to_jp_icon():
    url = item_icons.url_for_id(99_999_999)
    assert url.endswith("/JP/Items/99999999.png")
    assert item_icons.asset_for_id(99_999_999) == item_icons.cache_name(url)


def test_magic_prism_icon_comes_from_item_3_not_item_7():
    # 道具 id 3 是魔力棱镜，图标 URL 是 Items/7.png；
    # id 7 是圣晶石（aniplexPlusChargeStone），图标 URL 是 Items/6.png。
    assert item_icons.url_for_id(3).endswith("/Items/7.png")
    assert item_icons.url_for_id(7).endswith("/Items/6.png")
    assert item_icons.asset_for_id(3) != item_icons.asset_for_id(7)
