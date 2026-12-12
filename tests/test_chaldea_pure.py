# -*- coding: utf-8 -*-
"""Chaldea：纯函数（不联网）——队伍载荷解码、日文名转写、关卡 ID 解析。"""
import base64
import gzip
import json

from core import chaldea


def _pack(obj) -> str:
    raw = gzip.compress(json.dumps(obj, ensure_ascii=False).encode())
    return "G" + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def test_decode_team_roundtrip():
    team = {"questId": 94150847, "onFieldSvts": [{"svtId": 100100}], "backupSvts": []}
    assert chaldea.decode_team(_pack(team)) == team


def test_decode_team_requires_stripping_prefix():
    """首字符是格式标记，不剥掉会解压失败——踩过的坑。"""
    packed = _pack({"a": 1})
    assert chaldea.decode_team(packed) == {"a": 1}


def test_jp_name_terms():
    assert "术士" in chaldea._jp_name("キャスター")
    assert "钻研战" in chaldea._jp_name("研鑽戦")


def test_parse_quest_spec_id():
    qid, phase = chaldea.parse_quest_spec("94150847")
    assert qid == 94150847 and phase is None


def test_parse_quest_spec_url():
    url = "https://example.com/quest/94150847/1"
    qid, phase = chaldea.parse_quest_spec(url)
    assert qid == 94150847


def test_parse_quest_spec_invalid():
    assert chaldea.parse_quest_spec("弓冠") is None


def test_grand_words_extra_1_2():
    assert chaldea.GRAND_WORDS["ex1"] == ("额外职阶Ⅰ",)
    assert chaldea.GRAND_WORDS["ex2"] == ("额外职阶Ⅱ",)
    assert chaldea.GRAND_WORDS["额外Ⅰ"] == ("额外职阶Ⅰ",)
