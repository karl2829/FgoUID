# -*- coding: utf-8 -*-
"""问题反馈：模块解析、落盘、列表。"""
from core import feedback


class _Ev:
    def __init__(self, uid="10001", gid="20002"):
        self.user_id = uid
        self.group_id = gid


def test_parse_known_module():
    assert feedback.parse("阵容 弓冠点下一页卡住") == ("阵容", "弓冠点下一页卡住")
    assert feedback.parse("从者卡 摩根三技能显示 0") == ("从者卡", "摩根三技能显示 0")


def test_parse_alias_module():
    assert feedback.parse("抽卡 十连没记录") == ("抽卡记录", "十连没记录")
    assert feedback.parse("衣服 技能数值不对") == ("御主衣服", "技能数值不对")


def test_parse_unknown_module_falls_back():
    mod, text = feedback.parse("图鉴数量和游戏对不上")
    assert mod == "其他" and text.startswith("图鉴")


def test_parse_empty():
    assert feedback.parse("") == ("", "")


def test_add_and_count(tmp_data):
    n1 = feedback.add(_Ev(), "阵容", "第一个问题")
    n2 = feedback.add(_Ev(), "档案", "第二个问题")
    assert (n1, n2) == (1, 2)
    assert feedback.count() == 2
    rows = feedback.recent(10)
    assert [r["module"] for r in rows] == ["阵容", "档案"]
    assert rows[0]["uid"] == "10001"


def test_prompt_lists_format_and_modules():
    text = feedback.format_prompt()
    assert "fgo问题 <模块> <问题描述>" in text
    assert "阵容" in text and "其他" in text
