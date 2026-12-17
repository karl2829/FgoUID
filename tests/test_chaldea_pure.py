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


def test_schedule_broad_dates_and_variants(tmp_path, monkeypatch):
    import datetime
    rows = [{
        "name": "测试击退战", "aliases": ["测试柱子战"],
        "start": "2026-12-17", "end": "2026-12-31",
        "query": "测试击退战",
        "variants": {"剑": {"qid": 12345}, "ex1": {"qid": 67890},
                     "额外": {"query": "测试额外"}},
    }]
    f = tmp_path / "schedule.json"
    f.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(chaldea, "SCHEDULE", f)
    ts = lambda s: datetime.datetime.strptime(s, "%Y-%m-%d %H:%M").timestamp()
    assert chaldea.scheduled_event(ts("2026-12-17 00:00"))["name"] == "测试击退战"
    assert chaldea.scheduled_event(ts("2026-12-31 23:59"))["name"] == "测试击退战"
    assert chaldea.scheduled_event(ts("2027-01-01 00:00")) is None

    m = chaldea.match_schedule("测试柱子战 剑士")
    assert m["variant"] == "剑" and m["qid"] == 12345
    assert chaldea.match_schedule("测试击退战 saber")["qid"] == 12345
    assert chaldea.match_schedule("测试击退战 ex1")["qid"] == 67890
    m2 = chaldea.match_schedule("测试击退战 额外")
    assert m2["query"] == "测试额外" and m2["qid"] is None
    m3 = chaldea.match_schedule("测试击退战 弓")
    assert m3["qid"] is None and m3["query"] == "测试击退战 弓"


def test_schedule_has_upcoming_raid_aliases():
    m = chaldea.match_schedule("终章击退战 剑")
    assert m and m["name"] == "终章击退战" and m["variant"] == "剑" and m["qid"] == 4000836
    m2 = chaldea.match_schedule("终章柱子战 弓")
    assert m2 and m2["variant"] == "弓" and m2["qid"] == 4000830
    m3 = chaldea.match_schedule("终章柱子战 狂")
    assert m3 and m3["variant"] == "狂" and m3["qid"] == 4000806
    assert chaldea.match_schedule("终章击退战 狂 α")["qid"] == 4000806
    assert chaldea.match_schedule("终章击退战 狂 ζ")["qid"] == 4000806
    assert chaldea.match_schedule("终章击退战 伪")["qid"] == 4000848


def test_atlas_permanent_event_not_treated_as_current():
    now = 1_000_000_000
    assert not chaldea.event_is_current(
        {"startedAt": now - 86400, "endedAt": 2_000_000_000}, now)
    assert chaldea.event_is_current(
        {"startedAt": now - 86400, "endedAt": now + 86400}, now)


def test_jp_term_translation_for_raid_names():
    assert chaldea._jp_name("終章 撃退戦 剣士") == "终章 击退战 剑士"


def test_schedule_has_flower_event():
    import datetime
    ts = lambda s: datetime.datetime.strptime(s, "%Y-%m-%d %H:%M").timestamp()
    assert chaldea.scheduled_event(ts("2027-01-01 00:00"))["name"] == \
        "カルデアン・フロラリア あなたの花が咲く頃に"
    assert chaldea.scheduled_event(ts("2027-02-28 23:59"))["name"] == \
        "カルデアン・フロラリア あなたの花が咲く頃に"
    assert chaldea.scheduled_event(ts("2027-03-01 00:00")) is None
    m = chaldea.match_schedule("カルデアン・フロラリア")
    assert m and m["qid"] == 94152910
    m2 = chaldea.match_schedule("カルデアン･フロラリア あなたの花が咲く頃に")
    assert m2 and m2["qid"] == 94152910
    assert chaldea.match_schedule("フロラリア")["qid"] == 94152910


def test_slot_reads_grand_bond_skill_change(monkeypatch):
    monkeypatch.setattr(chaldea, "svt_info", lambda sid: {"name": "测试从者", "rarity": 5})
    monkeypatch.setattr(chaldea, "svt_class_key", lambda sid: "caster")
    monkeypatch.setattr(chaldea, "_equips", lambda svt: [])
    for flag in (True, False):
        d = chaldea._slot({
            "svtId": 100100, "grandSvt": True,
            "classBoardData": {"grandBondEquipSkillChange": flag},
        })
        assert d["grand_bond_skill_change"] is flag
    assert chaldea._slot({"svtId": 100100})["grand_bond_skill_change"] is False


def test_equips_preserve_slot_numbers(monkeypatch):
    monkeypatch.setattr(chaldea, "ce_name", lambda cid: f"ce-{cid}")
    equips = chaldea._equips({
        "equip1": {"id": 1, "lv": 15, "limitBreak": True},
        "equip2": {"id": None, "lv": 0},
        "equip3": {"id": 3, "lv": 10, "limitBreak": False},
    })
    assert [(e["id"], e["slot"]) for e in equips] == [(1, 1), (3, 3)]
