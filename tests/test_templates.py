# -*- coding: utf-8 -*-
"""模板静态检查：每个 {{占位符}} 都要在渲染它的代码里出现过。

今天踩过的坑（模板改了键名、代码没改）在本地就能拦住，
不用等线上渲染出来才发现「降级成文字」。
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TPL_DIRS = [ROOT / "templates", ROOT / "card" / "templates"]
PY_FILES = [p for p in ROOT.rglob("*.py") if ".venv" not in str(p)]

PLACEHOLDER = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")


def _templates():
    for d in TPL_DIRS:
        if d.is_dir():
            for p in sorted(d.glob("*.html")):
                yield p


def _sources() -> str:
    return "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in PY_FILES)


def test_every_template_has_placeholders_or_is_static():
    for tpl in _templates():
        text = tpl.read_text(encoding="utf-8")
        assert "<html" in text or "<!DOCTYPE" in text, f"{tpl.name} 不像完整页面"


def test_all_placeholders_are_filled_somewhere():
    """模板里的每个占位符，都要在某个 .py 里以字符串形式出现。"""
    src = _sources()
    missing = []
    for tpl in _templates():
        for key in sorted(set(PLACEHOLDER.findall(tpl.read_text(encoding="utf-8")))):
            # 代码里一般是 "KEY": ... 或 .replace("{{KEY}}", ...) 或 'KEY'
            if f'"{key}"' in src or f"'{key}'" in src or f"{{{{{key}}}}}" in src:
                continue
            missing.append(f"{tpl.name}: {{{{{key}}}}}")
    assert not missing, "以下占位符在代码里找不到填充逻辑：\n" + "\n".join(missing)


def test_no_lowercase_placeholders():
    """占位符统一大写，避免和 CSS/JS 里的 {{ }} 混在一起。"""
    for tpl in _templates():
        text = tpl.read_text(encoding="utf-8")
        bad = [k for k in re.findall(r"\{\{([a-zA-Z][A-Za-z0-9_]*)\}\}", text) if not k.isupper()]
        assert not bad, f"{tpl.name} 有小写占位符：{bad}"


def test_render_builders_fill_everything():
    """能离线构造的两张卡：实际跑一遍渲染函数，确认没有残留占位符。"""
    from core import timeline, timeline_card, waifu_card

    tl = timeline.build({"monthly_five": {"2026-08": [2, 3]},
                         "monthly_draws": {"2026-08": 300},
                         "monthly_bag": {"2026-08": 1},
                         "coll_five": 480, "draws": 39275, "rate": 1.15})
    html = timeline_card.timeline_html(tl)
    assert "{{" not in html and "五 星 出 货" in html

    model = {
        "date": "2026-12-01", "title": "今 日 老 婆", "name": "测试", "name_jp": "",
        "class": "裁定者", "icon": "cls_ruler.png", "stars": 5,
        "quote": "测试台词", "pool": 291, "art": "art_1.png", "sid": "1",
    }
    html = waifu_card.waifu_html(model)
    assert "{{" not in html and "测试台词" in html
    # 老公卡换蓝色主题
    model["title"] = "今 日 老 公"
    assert "card male" in waifu_card.waifu_html(model)


def test_footer_sources_use_strict_official_names_and_middot():
    """页尾数据来源只允许六个官方名，多来源用「・」连接（不用「·」/括号说明）。"""
    allowed = {"fgo-wiki", "Atlas Academy API", "Mooncell", "Chaldea", "游戏登录快照", "游戏官网"}
    for tpl in _templates():
        for line in tpl.read_text(encoding="utf-8").splitlines():
            if "数据来源" not in line or "{{SOURCES}}" in line:
                continue
            seg = line.split("数据来源", 1)[1].split("｜", 1)[0]
            seg = re.sub(r"<[^>]*>", "", seg)
            seg = seg.replace("\u3000", " ").strip()
            assert "·" not in seg and "＋" not in seg and "（" not in seg, (tpl.name, line)
            parts = [x.strip() for x in seg.split("・") if x.strip()]
            assert parts, (tpl.name, line)
            assert all(x in allowed for x in parts), (tpl.name, parts)
