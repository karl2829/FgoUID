# -*- coding: utf-8 -*-
"""文档一致性检查：模块索引、必需章节、内部链接、代码路径。

这些检查不依赖运行时数据，纯文件校验；文档坏了 `tools/test.sh` 会红。
"""
from __future__ import annotations

import datetime as _dt
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
MODULES = DOCS / "modules"

REQUIRED_SECTIONS = (
    "## 0. 30 秒摘要",
    "## 1. 需求背景与目标",
    "## 3. 输入",
    "## 4. 输出",
    "## 5. 核心规则",
    "## 6. 实现方案",
    "## 8. 验证",
    "## 9. 已知限制与坑",
    "## 10. 变更记录",
)
STATUS = {"draft", "stable", "deprecated"}


def _module_docs() -> list[Path]:
    return sorted(p for p in MODULES.glob("*.md")
                  if p.name not in ("README.md", "_TEMPLATE.md"))


def _front_matter(text: str) -> dict[str, str]:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, "缺少 front-matter（--- 包裹）"
    out: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.lstrip().startswith("#"):
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def _list_field(raw: str) -> list[str]:
    raw = (raw or "").strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    return [x.strip().strip("'\"") for x in raw.split(",") if x.strip()]


def test_module_index_lists_all_modules():
    index = (MODULES / "README.md").read_text(encoding="utf-8")
    linked = set(re.findall(r"\]\(([a-z0-9-]+\.md)\)", index))
    actual = {p.name for p in _module_docs()}
    assert actual == linked, f"索引与实际模块不一致：缺 {actual - linked} / 多 {linked - actual}"


# 项目按 Asia/Shanghai 记日期；CI runner 可能是 UTC，不能直接用宿主机 date.today()
_CST = _dt.timezone(_dt.timedelta(hours=8))


def test_module_docs_have_required_sections_and_metadata():
    today = _dt.datetime.now(_CST).date()
    for p in _module_docs():
        text = p.read_text(encoding="utf-8")
        fm = _front_matter(text)
        for key in ("module", "title", "status", "updated", "code", "tests"):
            assert fm.get(key), f"{p.name} front-matter 缺 {key}"
        assert fm["status"] in STATUS, f"{p.name} status 非法：{fm['status']}"
        try:
            updated = _dt.date.fromisoformat(fm["updated"])
        except ValueError:
            raise AssertionError(f"{p.name} updated 不是 YYYY-MM-DD：{fm['updated']}")
        assert updated <= today, f"{p.name} updated 在未来：{updated}"
        for heading in REQUIRED_SECTIONS:
            assert heading in text, f"{p.name} 缺章节：{heading}"


def test_module_code_and_test_paths_exist():
    for p in _module_docs():
        fm = _front_matter(p.read_text(encoding="utf-8"))
        for field in ("code", "tests"):
            for rel in _list_field(fm.get(field, "")):
                if any(ch in rel for ch in "*?["):
                    continue          # 允许通配符
                assert (ROOT / rel.rstrip("/")).exists(), \
                    f"{p.name} 的 {field} 路径不存在：{rel}"


def test_docs_internal_md_links_exist():
    missing = []
    for p in DOCS.rglob("*.md"):
        for target in re.findall(r"\]\(([^)#]+\.md)(?:#[^)]*)?\)", p.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://")):
                continue
            if not (p.parent / target).resolve().exists():
                missing.append((str(p.relative_to(ROOT)), target))
    assert not missing, f"文档内链缺失：{missing[:10]}"


def test_adr_files_follow_format():
    adrs = sorted((DOCS / "adr").glob("[0-9][0-9][0-9][0-9]-*.md"))
    assert adrs, "adr/ 下没有 ADR 文件"
    for p in adrs:
        text = p.read_text(encoding="utf-8")
        assert text.startswith("# "), f"{p.name} 缺标题"
        for key in ("状态", "日期", "## 背景", "## 决定", "## 影响"):
            assert key in text, f"{p.name} 缺 {key}"
