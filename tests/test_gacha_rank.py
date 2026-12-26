# -*- coding: utf-8 -*-
"""抽卡排行：本群登记 / 门槛 / 欧非排序 / 前 10 + 自己 / 卡面。"""
import time

from core import gacha_rank, gacha_rank_card, profile_store


def _model(draws=5000, rate=1.0, five=100, avg=80.0, name="测试"):
    return {"draws": draws, "rate": rate, "avg": avg, "coll_five": five,
            "name": name, "friend_code": "100"}


def _patch(monkeypatch, members, models, names=None):
    monkeypatch.setattr(profile_store, "uid_of", lambda qq: f"u{qq}")
    monkeypatch.setattr(gacha_rank.userprofile, "load",
                        lambda uid: models.get(uid))
    names = names or {}
    return {str(qq): names.get(str(qq), f"QQ{qq}") for qq in members}


def _build(members, mode="欧", me_uid=None, me_qq=None):
    return gacha_rank.build("g", mode, me_uid=me_uid, members=dict(members),
                            me_qq=me_qq)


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
    assert len(d["rows"]) == 10
    assert d["self"]["kind"] == "rank"
    assert d["self"]["rank"] == 12
    assert d["me_rank"] == 12
    assert d["truncated"] == 1

    inside = _build(members, me_uid="u12")
    assert len(inside["rows"]) == 10
    assert inside["rows"][0]["me"] and inside["rows"][0]["rank"] == 1
    assert inside["self"] is None

    h = gacha_rank_card.html(d, set())
    assert "另有 1 位达标未展示" in h
    assert "你的排名" in h and "第 12 名" in h
    assert "共 12 位达标" in h and "距前 10 还差 <b>2</b> 名" in h
    assert '<div class="mine mine-rank">' in h and 'class="mine-stats"' in h
    assert "100" in h and "抽/五星" in h
    assert h.count('<div class="row-in">') == 10
    assert "podium" not in h and "pcard" not in h
    assert "本群排行" in h and "本群欧皇榜" not in h and "本群非酋榜" not in h


def test_html_renders(monkeypatch):
    members = _patch(monkeypatch, {"1": 1}, {"u1": _model(7000, 1.23, name="[g]露娜")})
    d = _build(members, me_uid="u1")
    h = gacha_rank_card.html(d, {"group.png"})
    assert "#抽卡群排行" in h and "欧" in h
    assert "本群 1 位已绑定" in h and "1 位 &gt;3000 抽" in h
    assert "排行说明" not in h
    assert "出货率" in h and "五星总数" in h and "总抽数" in h
    assert 'class="av noimg"' in h          # 没有 QQ 头像 → 首字占位
    assert 'class="me-badge">我</span>' in h and 'class="avw me-av"' in h
    assert "<span class=\"y\">你</span>" not in h and "{{" not in h
    assert "群友在本群发送任意 fgo 指令即可加入排行" in h   # 冷启动提示

    h2 = gacha_rank_card.html(_build(members, "非"), set())
    assert "#抽卡群排行" in h2 and "非" in h2 and 'class="gav fallback"' in h2
    assert 'src="../assets/emblem.png"' in h2
    assert 'class="fei"' in h2


def test_text_fallbacks(monkeypatch):
    members = _patch(monkeypatch, {}, {})
    assert "还没有排行数据" in gacha_rank.text(_build(members))
    members = _patch(monkeypatch, {"1": 1}, {"u1": _model(1200)})
    txt = gacha_rank.text(_build(members))
    assert "还没有总抽数 > 3000" in txt and "1,200" in txt


def test_text_ranking(monkeypatch):
    members = _patch(monkeypatch, {"1": 1, "2": 1},
                     {"u1": _model(8000, 1.2, name="甲"), "u2": _model(4000, 1.1, name="乙")},
                     names={"1": "甲", "2": "乙"})
    txt = gacha_rank.text(_build(members, me_uid="u2"))
    assert "1. 甲" in txt and "1.20%" in txt and "乙" in txt and "←你" in txt


def test_avatar_map():
    d = {"gid": "133819066",
         "rows": [{"qq": "1000000000"}, {"qq": "123"}]}
    m = gacha_rank_card.avatar_map(d)
    assert m["group_133819066.png"] == "https://p.qlogo.cn/gh/133819066/133819066/640"
    assert "group.png" not in m
    assert m["qq_1000000000.png"].endswith("nk=1000000000&s=100")
    assert not gacha_rank_card.avatar_map({"gid": "abc"})
    # 不同群缓存名不同，不会串头像
    m2 = gacha_rank_card.avatar_map({"gid": "123456"})
    assert m2 == {"group_123456.png": "https://p.qlogo.cn/gh/123456/123456/640"}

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
    assert rating.progressive(0.75) == "#D64545"
    assert rating.progressive(0.90) == "#FFFFFF"
    assert rating.progressive(1.00) == "#FFF0C4"
    assert rating.progressive(1.10) == "#C49435"
    assert rating.progressive(1.30) == "#FFF06B"
    assert rating.progressive(1.50) == "#4FC3F7"


def test_rating_uses_rank_palette_for_every_tier():
    from core import rating

    for rate in (0.50, 0.75, 0.90, 1.00, 1.10, 1.30, 1.50):
        tier, _, color = rating.rating(rate)
        assert color == rating.progressive(rate)
        assert tier in rating.PROGRESSIVE


def test_grand_tier_uses_orange_gold_gradient():
    from core import rating

    s = rating.style(1.50)
    assert "linear-gradient(183deg,#ff5a2a,#fbe546)" in s
    assert "display:inline-block" in s
    assert "background-clip:text" in s
    assert "color:transparent" in s
    assert rating.style(1.30) == "color:#FFF06B"


def test_row_uses_tier_color_for_all_stats(monkeypatch):
    members = _patch(monkeypatch, {"1": 1}, {"u1": _model(7000, 1.36, name="甲")})
    h = gacha_rank_card.html(_build(members), set())
    # 四个数据 + 等级标签都用同一等级色（1.36 → 异闻带亮金）
    assert h.count('style="color:#FFF06B"') == 5
    assert '<div class="v" style="color:#FFF06B">1.36<s>%</s></div>' in h
    assert '<span style="color:#FFF06B">异闻带欧皇</span>' in h


def test_special_tiers_solid_colors(monkeypatch):
    # 冠位：橙红→金文字渐变（群友参考样式）
    members = _patch(monkeypatch, {"1": 1}, {"u1": _model(9000, 1.50)})
    h = gacha_rank_card.html(_build(members), set())
    assert "linear-gradient(183deg,#ff5a2a,#fbe546)" in h
    assert "background-clip:text" in h
    assert "color:transparent" in h

    # 终局：勃艮第红纯色
    members = _patch(monkeypatch, {"1": 1}, {"u1": _model(9000, 0.50)})
    h = gacha_rank_card.html(_build(members), set())
    assert "color:#800020" in h


def test_qq_nickname_used(monkeypatch):
    members = _patch(monkeypatch, {"1": 1},
                     {"u1": _model(8000, 1.2, name="游戏名")},
                     names={"1": "QQ昵称"})
    d = _build(members)
    assert d["rows"][0]["name"] == "QQ昵称"
    h = gacha_rank_card.html(d, set())
    assert "QQ昵称" in h and "游戏名" not in h


def test_self_bar_unqualified(monkeypatch):
    members = _patch(monkeypatch, {"1": 1}, {"u1": _model(1200)})
    d = _build(members, me_uid="u1", me_qq="1")
    assert d["self"]["kind"] == "unqualified"
    h = gacha_rank_card.html(d, set())
    assert "你的排名" in h and "未满 3000" in h and "1,200" in h
    assert "入榜进度" in h and "还差 1,801 抽" in h and "mine-prog" in h
    assert "未上榜" in gacha_rank.text(d)


def test_self_bar_unbound(monkeypatch):
    members = _patch(monkeypatch, {}, {})
    d = _build(members, me_uid=None, me_qq="9")
    assert d["self"]["kind"] == "unbound"
    h = gacha_rank_card.html(d, set())
    assert "你的状态" in h and "未绑定 FGOUID" in h
    assert 'class="mine-cta"' in h
    assert "未绑定 FGOUID" in gacha_rank.text(d)


def test_top3_uses_local_rank_assets(monkeypatch):
    members = _patch(monkeypatch, {"1": 1, "2": 1, "3": 1, "4": 1},
                     {"u1": _model(9000, 1.50), "u2": _model(8000, 1.40),
                      "u3": _model(7000, 1.30), "u4": _model(6000, 1.20)})
    h = gacha_rank_card.html(_build(members), set())
    assert 'src="../assets/rank_1.png"' in h
    assert 'src="../assets/rank_2.png"' in h
    assert 'src="../assets/rank_3.png"' in h
    assert 'src="../assets/rank_4.png"' not in h
    assert '<div class="rn">4</div>' in h


def test_mode_hero_backgrounds():
    """欧/非卡分别使用对应的咕哒子神社背景；两张素材随包存在。"""
    from pathlib import Path
    from core import gacha_rank_card

    root = Path(gacha_rank_card.__file__).resolve().parent.parent
    ou = gacha_rank_card.html({"mode": "欧", "members": 0, "rows": []}, set())
    fei = gacha_rank_card.html({"mode": "非", "members": 0, "rows": []}, set())
    assert 'src="../assets/gacha_rank_bg_ou.png"' in ou
    assert 'src="../assets/gacha_rank_bg_fei.png"' in fei
    assert "help_banner.png" not in ou and "help_banner.png" not in fei
    assert "top:-58px" not in ou and "height:400px" in ou
    for name in ("gacha_rank_bg_ou.png", "gacha_rank_bg_fei.png"):
        p = root / "assets" / name
        assert p.is_file(), p
        assert p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_rows_gold_frame_and_no_podium(monkeypatch):
    members = _patch(monkeypatch, {"1": 1, "2": 1, "3": 1},
                     {"u1": _model(9000, 1.50, name="甲"),
                      "u2": _model(8000, 1.40, name="乙"),
                      "u3": _model(7000, 1.30, name="丙")})
    d = _build(members, me_uid="u2")
    h = gacha_rank_card.html(d, set())
    assert "podium" not in h and "pcard" not in h
    assert h.count('<div class="row-in">') == 3
    assert 'class="row me"' in h and 'class="avw me-av"' in h and 'class="me-badge">我</span>' in h
    assert '<span class="y">你</span>' not in h
    assert 'src="../assets/rank_1.png"' in h and 'src="../assets/rank_3.png"' in h
    assert "selfbar" not in h
    assert "本群排行" in h and "本群欧皇榜" not in h and "本群非酋榜" not in h


def test_group_avatar_uses_per_gid_asset():
    """有群头像时用群号独立素材；没有时回退迦勒底纹章，不再显示「群」字占位。"""
    d = {"gid": "133819066", "mode": "欧", "members": 0, "rows": [], "generated_at": 0}
    h = gacha_rank_card.html(d, {"group_133819066.png"})
    assert 'src="../assets/group_133819066.png"' in h
    h2 = gacha_rank_card.html(d, {"group.png"})
    assert 'src="../assets/group_133819066.png"' not in h2
    assert 'class="gav fallback"' in h2 and 'src="../assets/emblem.png"' in h2
