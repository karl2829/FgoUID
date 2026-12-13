# -*- coding: utf-8 -*-
"""抽卡排行：本群登记 / 门槛 / 欧非排序 / 前 10 + 自己 / 卡面。"""
import time

from core import gacha_rank, gacha_rank_card, profile_store


def _model(draws=5000, rate=1.0, five=100, avg=80.0, name="测试"):
    return {"draws": draws, "rate": rate, "avg": avg, "coll_five": five,
            "name": name, "friend_code": "100"}


def _patch(monkeypatch, members, models):
    monkeypatch.setattr(profile_store, "uid_of", lambda qq: f"u{qq}")
    monkeypatch.setattr(gacha_rank.userprofile, "load",
                        lambda uid: models.get(uid))
    return set(members)


def _build(members, mode="欧", me_uid=None):
    return gacha_rank.build("g", mode, me_uid=me_uid, member_qqs=set(members))


def test_threshold_is_strict(monkeypatch):
    members = _patch(monkeypatch, {"1": 1, "2": 1, "3": 1},
                     {"u1": _model(3000), "u2": _model(3001), "u3": _model(8000)})
    d = _build(members)
    assert d["members"] == 3
    assert d["eligible"] == 2
    assert d["below"] == 1
    assert d["below_max"] == 3000
    assert [r["uid"] for r in d["rows"]] == ["u3", "u2"]


def test_sort_ou_and_fei(monkeypatch):
    members = _patch(monkeypatch, {"1": 1, "2": 1, "3": 1},
                     {"u1": _model(rate=1.30), "u2": _model(rate=0.90),
                      "u3": _model(rate=1.10)})
    ou = _build(members)
    fei = _build(members, "非")
    assert [r["uid"] for r in ou["rows"]] == ["u1", "u3", "u2"]
    assert [r["uid"] for r in fei["rows"]] == ["u2", "u3", "u1"]
    assert ou["mode"] == "欧" and fei["mode"] == "非"


def test_tie_break_by_draws(monkeypatch):
    members = _patch(monkeypatch, {"1": 1, "2": 1},
                     {"u1": _model(4000, 1.1), "u2": _model(9000, 1.1)})
    assert [r["uid"] for r in _build(members)["rows"]] == ["u2", "u1"]
    assert [r["uid"] for r in _build(members, "非")["rows"]] == ["u2", "u1"]


def test_top10_plus_me(monkeypatch):
    members, models = {}, {}
    for i in range(1, 13):
        members[str(i)] = 1
        models[f"u{i}"] = _model(rate=1.0 + i * 0.01)
    _patch(monkeypatch, members, models)
    d = _build(members, me_uid="u1")
    assert d["eligible"] == 12
    assert len(d["rows"]) == 11
    assert d["rows"][-1]["me"] and d["rows"][-1]["gap_before"]
    assert d["rows"][-1]["rank"] == 12
    assert d["me_rank"] == 12
    assert d["truncated"] == 1

    inside = _build(members, me_uid="u12")
    assert len(inside["rows"]) == 10
    assert inside["rows"][0]["me"] and inside["rows"][0]["rank"] == 1
    assert not any(r["gap_before"] for r in inside["rows"])

    h = gacha_rank_card.html(d, set())
    assert "另有 1 位达标未展示" in h


def test_html_renders(monkeypatch):
    members = _patch(monkeypatch, {"1": 1}, {"u1": _model(7000, 1.23, name="[g]露娜")})
    d = _build(members, me_uid="u1")
    h = gacha_rank_card.html(d, {"group.png"})
    assert "#抽卡群排行" in h and "欧" in h and "本群识别到 1 位已绑定玩家" in h
    assert "出货率" in h and "五星总数" in h and "总抽数" in h
    assert 'class="av noimg"' in h          # 没有 QQ 头像 → 首字占位
    assert "你" in h and "{{" not in h
    assert "群友在本群发送任意 fgo 指令即可加入排行" in h   # 冷启动提示

    h2 = gacha_rank_card.html(_build(members, "非"), set())
    assert "#抽卡群排行" in h2 and "非" in h2 and 'class="gav noimg"' in h2
    assert 'class="fei"' in h2


def test_text_fallbacks(monkeypatch):
    members = _patch(monkeypatch, {}, {})
    assert "还没有排行数据" in gacha_rank.text(_build(members))
    members = _patch(monkeypatch, {"1": 1}, {"u1": _model(1200)})
    txt = gacha_rank.text(_build(members))
    assert "还没有总抽数 > 3000" in txt and "1,200" in txt


def test_text_ranking(monkeypatch):
    members = _patch(monkeypatch, {"1": 1, "2": 1},
                     {"u1": _model(8000, 1.2, name="甲"), "u2": _model(4000, 1.1, name="乙")})
    txt = gacha_rank.text(_build(members, me_uid="u2"))
    assert "1. 甲" in txt and "1.20%" in txt and "乙" in txt and "←你" in txt


def test_avatar_map():
    d = {"gid": "133819066",
         "rows": [{"qq": "1000000000"}, {"qq": "123"}]}
    m = gacha_rank_card.avatar_map(d)
    assert m["group.png"] == "https://p.qlogo.cn/gh/133819066/133819066/640"
    assert m["qq_1000000000.png"].endswith("nk=1000000000&s=100")
    assert not gacha_rank_card.avatar_map({"gid": "abc"})

    h = gacha_rank_card.html({"gid": "1", "mode": "欧", "members": 0,
                              "rows": [], "generated_at": 0}, {"group.png"})
    assert "本群暂无总抽数达标的玩家" in h


def test_unbound_group_members_are_ignored(monkeypatch):
    members = _patch(monkeypatch, {"1": 1, "9": 1}, {"u1": _model(8000, 1.2)})
    monkeypatch.setattr(profile_store, "uid_of",
                        lambda qq: None if str(qq) == "9" else f"u{qq}")
    d = _build(members)
    assert d["members"] == 1 and d["eligible"] == 1

def test_tier_colors_progress():
    from core import rating

    # 每个等级一个纯色：红黑 → 红 → 纯白 → 白中带金 → 金 → 亮金 → 橙金
    assert rating.progressive(0.50) == "#800020"
    assert rating.stroke(0.50) == ("#B03A55", "0.5px")
    assert rating.progressive(0.75) == "#D64545"
    assert rating.progressive(0.90) == "#FFFFFF"
    assert rating.progressive(1.00) == "#FFF0C4"
    assert rating.progressive(1.10) == "#E3C36B"
    assert rating.progressive(1.30) == "#FFE17A"
    assert rating.progressive(1.50) == "#5BD6FF"
    assert rating.stroke(1.50) == ("#FFE066", "1.2px")
    assert "#FFD86B" in rating.shine(1.50) and "#5BD6FF" in rating.shine(1.50)
    assert rating.shine(1.30) == ""
    assert rating.stroke(1.30) == ("", "")


def test_row_uses_tier_color_for_all_stats(monkeypatch):
    members = _patch(monkeypatch, {"1": 1}, {"u1": _model(7000, 1.36, name="甲")})
    h = gacha_rank_card.html(_build(members), set())
    # 四个数据 + 等级标签都用同一等级色（1.36 → 异闻带亮金）
    assert h.count('style="color:#FFE17A"') == 5
    assert '<div class="v" style="color:#FFE17A">1.36<s>%</s></div>' in h
    assert '<span style="color:#FFE17A">异闻带欧皇</span>' in h


def test_special_tiers_have_shine_stroke(monkeypatch):
    # 冠位：亮蓝 + 金描边（蓝金、闪亮）
    members = _patch(monkeypatch, {"1": 1}, {"u1": _model(9000, 1.50)})
    h = gacha_rank_card.html(_build(members), set())
    assert 'background:linear-gradient(90deg,#FFD86B' in h
    assert "-webkit-text-stroke:1.2px #FFE066" in h

    # 终局：Oxblood 填充 + 暗红描边（深色底能看出红底）
    members = _patch(monkeypatch, {"1": 1}, {"u1": _model(9000, 0.50)})
    h = gacha_rank_card.html(_build(members), set())
    assert 'color:#800020' in h
    assert "-webkit-text-stroke:0.5px #B03A55" in h
