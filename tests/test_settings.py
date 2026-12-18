# -*- coding: utf-8 -*-
"""偏好设置：默认值、按 scope 隔离、取值解析。"""
from core import settings


class _Ev:
    def __init__(self, uid="10001", gid=""):
        self.user_id = uid
        self.group_id = gid


def test_defaults():
    assert "image" not in settings.DEFAULTS
    assert "image" not in settings.CHOICES and "image" not in settings.LABELS
    assert settings.DEFAULTS["quality"] == "hd"      # 默认 PNG，WebP 在部分 QQ 客户端预览不了
    assert settings.DEFAULTS["rate"] == 12


def test_scope_of_group_vs_private():
    assert settings.scope_of(_Ev(gid="123")) == "g:123"
    assert settings.scope_of(_Ev(gid="")) == "u:10001"


def test_put_get_isolated_by_scope(tmp_data):
    settings.put("g:1", "notice", True)
    settings.put("g:2", "quality", "lite")
    assert settings.get("g:1", "notice") is True
    assert settings.get("g:2", "notice") is False     # 别的群不受影响
    assert settings.get("g:2", "quality") == "lite"


def test_all_of_merges_defaults(tmp_data):
    settings.put("u:9", "lang", "jp")
    cur = settings.all_of("u:9")
    assert cur["lang"] == "jp"
    assert cur["quality"] == settings.DEFAULTS["quality"]


def test_parse_quality():
    assert settings.parse_quality("高清") == "hd"
    assert settings.parse_quality("省流") == "lite"
    assert settings.parse_quality("乱写") is None


def test_hist_toggle_defaults_on_and_round_trips():
    from core import settings

    assert settings.hist_on() is True
    settings.set_hist(False)
    assert settings.hist_on() is False
    settings.set_hist(True)
    assert settings.hist_on() is True


def test_update_meta_keeps_model(tmp_path, monkeypatch):
    """update_meta 不能把 model 写空（曾因 load() 返回值理解错导致档案被清空）。"""
    from pathlib import Path

    from core import userprofile

    monkeypatch.setattr(userprofile, "_dir", lambda: tmp_path)
    userprofile.save("1", {"name": "测试", "lv": 150}, {"pools": 3})
    assert userprofile.update_meta("1", {"pools": 9}) is True
    model = userprofile.load("1")
    assert model and model["name"] == "测试" and model["lv"] == 150
    assert userprofile.load_meta("1")["pools"] == 9


def test_image_output_is_fixed_on_and_hidden_from_settings(tmp_data):
    """出图不再可改：旧配置 image=false 也忽略；设置卡/文字都列出图"""
    from core import settings_card

    ev = _Ev(uid="10001")
    settings.put("u:10001", "image", False)          # 旧版本遗留值
    assert settings.image_on(ev) is True
    text = settings.format_settings(ev)
    assert "出图" not in text and "fgo设置出图" not in text
    assert "fgo设置语言" in text and "fgo设置限频" in text

    model = settings_card.model_for(ev)
    labels = [i["k"] for i in model["items"]]
    assert "出图" not in labels and len(model["items"]) == 7
    assert all("出图" not in k for k, _ in settings_card.CMDS)

    html = settings_card.settings_html(model)
    assert "{{" not in html
    assert "FGOUID 设置" not in html and "数据来源" not in html
    assert '<footer class="foot"><div class="l1">版权所有　TYPE-MOON / FGO PROJECT</div></footer>' in html
    assert 'class="rule"' in html
    assert '<div class="orn"><i></i><b></b><i></i></div>' in html
    assert html.index('class="rule"') < html.index('class="orn"') < html.index('<footer class="foot">')
