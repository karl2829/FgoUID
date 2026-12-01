# -*- coding: utf-8 -*-
"""羁绊加成卡：分页不超限、职阶限定礼装排最前、职阶筛选。"""
from core import bond_card


def test_default_rarity_filter():
    m = bond_card.model_for("2233", 0, show_all=False)
    assert m
    faces = [r for _, rows, *_ in m["pages"][0] for r in rows]
    assert faces and all(int(r["rarity"] or 0) >= 4 for r in faces)


def test_page_never_exceeds_limit():
    m = bond_card.model_for("2233", 0, show_all=True)
    for page in m["pages"]:
        assert sum(len(rows) for _, rows, *_ in page) <= bond_card.PER_PAGE


def test_class_filter_only_that_class():
    m = bond_card.model_for("2233", 0, show_all=True, only_cls="剑士")
    names = {t for t, _, *_ in m["pages"][0]}
    assert names == {"剑士"}


def test_ex_group_filter():
    ex1 = bond_card.EX1
    m = bond_card.model_for("2233", 0, show_all=True, only_cls=ex1)
    classes = {t for t, _, *_ in m["pages"][0]}
    assert classes <= set(ex1)


def test_class_reverse_lists_class_only_ce_first():
    m = bond_card.class_model("魔术师")
    first = m["pages"][0][0]
    ce = first[2]
    assert ce["cls_only"] == "魔术师"      # 手稿之翼这种职阶限定礼装排最前
    assert first[1] == []                  # 没有具体从者，用 ALL 图标代替
