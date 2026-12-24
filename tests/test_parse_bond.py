# -*- coding: utf-8 -*-
"""指令参数解析：羁绊加成 / 别名（纯函数，不依赖 gsuid_core）。"""
import pytest

from core import parsing


@pytest.mark.parametrize("arg,name,cls,show_all", [
    ("献给幸福的新娘", "献给幸福的新娘", "", False),
    ("献给幸福的新娘 剑", "献给幸福的新娘", "剑士", False),
    ("查询献给幸福的新娘 剑", "献给幸福的新娘", "剑士", False),
    ("献给幸福的新娘 全部", "献给幸福的新娘", "", True),
    ("术", "", "魔术师", False),
    ("ex1", "", parsing.EX1, False),
])
def test_bond_parse(arg, name, cls, show_all):
    got_name, got_cls, got_all = parsing.bond_parse(arg)
    assert got_name == name
    assert got_cls == cls
    assert got_all is show_all


def test_bond_parse_glued_suffix():
    """别名+后缀连写也要拆得开（灵衣加成礼装ex）。"""
    name, cls, _ = parsing.bond_parse("献给幸福的新娘ex")
    assert name == "献给幸福的新娘" and cls == parsing.BOND_GROUPS["ex"]


def test_bond_parse_ex_group_contents():
    assert parsing.BOND_GROUPS["ex"] == parsing.EX1 + parsing.EX2
    assert "盾兵" in parsing.EX1 and "伪装者" in parsing.EX2
    assert "月之癌" in parsing.EX1 and "他人格" in parsing.EX2 and "兽" in parsing.EX2


def test_bond_class_labels_match_bond_bonus_svt_cn_values():
    """解析结果必须和 bond_bonus_svt.cls 实际中文标签一致，不能混用英文。"""
    assert parsing.BOND_CLS["月"] == "月之癌"
    assert parsing.BOND_CLS["mooncancer"] == "月之癌"
    assert parsing.BOND_CLS["ae"] == "他人格"
    assert parsing.BOND_CLS["丑"] == "他人格"
    assert parsing.BOND_CLS["伪"] == "伪装者"
    assert parsing.BOND_CLS["兽"] == "兽"
    assert parsing.BOND_CLS["降"] == "降临者"
    _, cls, _ = parsing.bond_parse("献给幸福的新娘 ex")
    assert cls == parsing.BOND_GROUPS["ex"]


@pytest.mark.parametrize("arg,action,rest", [
    ("添加 摩根 老婆", "add", "摩根 老婆"),
    ("添加别名 摩根 老婆", "add", "摩根 老婆"),
    ("添加摩根 老婆", "add", "摩根 老婆"),
    ("别名 添加 摩根 老婆", "add", "摩根 老婆"),
    ("删除 老婆", "del", "老婆"),
    ("奥伯龙", "query", "奥伯龙"),
    ("", "list", ""),
    ("列表", "list", ""),
])
def test_alias_parse(arg, action, rest):
    assert parsing.alias_parse(arg) == (action, rest)
