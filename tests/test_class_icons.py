# -*- coding: utf-8 -*-
"""职阶图标统一：别名映射、文件存在性、Eresh 兽阶回归。"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from PIL import Image

from core.class_icons import ASSETS, CANONICAL_CLASSES, icon_name, normalize_class

ROOT = Path(__file__).resolve().parent.parent


def test_normalize_class_aliases():
    assert normalize_class("BeastEresh") == "beast"
    assert normalize_class("BeastIV") == "beast"
    assert normalize_class("beastIIIR") == "beast"
    assert normalize_class("beast") == "beast"
    assert normalize_class("loreGrandCaster") == "caster"
    assert normalize_class("grandCaster") == "caster"
    assert normalize_class("U-OlgaMarieStellarCollection") == "unknown"
    assert normalize_class("UnBeast") == "unknown"
    assert normalize_class("dummy-class") == "unknown"
    assert normalize_class("alterEgo") == "alterego"
    assert normalize_class("moonCancer") == "mooncancer"


def test_icon_name_tiers_and_fallbacks():
    assert icon_name("saber", 5) == "cls_saber.png"
    assert icon_name("saber", 4) == "cls_saber.png"
    assert icon_name("saber", 3) == "cls_saber_silver.png"
    assert icon_name("saber", 2) == "cls_saber_bronze.png"
    assert icon_name("saber", 1) == "cls_saber_bronze.png"
    assert icon_name("BeastEresh", 5) == "cls_beast.png"
    assert icon_name("BeastIV", 3) == "cls_beast_silver.png"
    assert icon_name("U-OlgaMarieFlareCollection", 5) == "cls_unknown.png"
    assert icon_name("dummy-class", 3) == "cls_unknown.png"
    for name in ("cls_saber.png", "cls_saber_silver.png", "cls_beast.png",
                 "cls_beast_silver.png", "cls_beast_bronze.png", "cls_unknown.png"):
        p = ASSETS / name
        assert p.is_file(), name
        with Image.open(p) as im:
            assert im.size == (176, 176)


def test_all_canonical_classes_have_all_three_tiers():
    """15 个规范职阶 × 金/银/铜都必须有 176px 解包生成素材。"""
    for cls in sorted(CANONICAL_CLASSES):
        for tier in ("gold", "silver", "bronze"):
            name = f"cls_{cls}.png" if tier == "gold" else f"cls_{cls}_{tier}.png"
            p = ASSETS / name
            assert p.is_file(), name
            with Image.open(p) as im:
                assert im.size == (176, 176)
                assert im.mode == "RGBA"
    with Image.open(ASSETS / "cls_unknown.png") as im:
        assert im.size == (176, 176)


def test_every_db_class_has_icons():
    db = ROOT / "data" / "fgo.db"
    assert db.is_file(), db
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        classes = [r[0] for r in con.execute(
            "SELECT DISTINCT servant_class FROM servant_entities WHERE servant_class IS NOT NULL")]
    finally:
        con.close()
    assert classes
    for cls in classes:
        for rarity in (5, 4, 3, 2, 1):
            name = icon_name(cls, rarity)
            assert (ASSETS / name).is_file(), (cls, rarity, name)


def test_card_and_templates_point_to_canonical_assets():
    assert (ROOT / "card" / "templates" / "servant_card_data.html").read_text(
        encoding="utf-8").find("../../assets/{{CLASS_ICON}}") >= 0
    assert not (ROOT / "card" / "assets" / "saber_gold.png").exists()
    assert not (ROOT / "assets" / "cls_13.png").exists()
    assert not (ROOT / "assets" / "cls_1.png").exists()
