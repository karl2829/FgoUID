# -*- coding: utf-8 -*-
"""Mila（fgo_wiki / scope=help）帮助源：覆盖检查与确定性导出回归。"""
from __future__ import annotations

import ast
import html
import re
import stat
from pathlib import Path

from tools import export_mila_help as mh

ROOT = Path(__file__).resolve().parent.parent
HELP_DIR = ROOT / "docs" / "mila-help"


def _norm(value: str) -> str:
    return re.sub(r"[\s`]", "", html.unescape(value)).lower()


def _literal_values(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.Tuple, ast.List)):
        out: list[str] = []
        for elt in node.elts:
            out.extend(_literal_values(elt))
        return out
    return []


def _decorator_commands() -> set[str]:
    out: set[str] = set()
    wanted = {"on_command", "on_fullmatch", "on_keyword", "on_startswith"}
    for path in sorted((ROOT / "commands").glob("*.py")):
        if path.name == "__init__.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                    continue
                if dec.func.attr not in wanted or not dec.args:
                    continue
                for val in _literal_values(dec.args[0]):
                    if val.strip():
                        out.add(val.strip())
    return out


def _space_commands() -> set[str]:
    out: set[str] = set()
    tree = ast.parse((ROOT / "commands" / "runtime.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if not (isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "_SPACE_CMD"
                        for t in node.targets)
                and isinstance(node.value, ast.Dict)):
            continue
        for key in node.value.keys:
            if isinstance(key, ast.Constant) and isinstance(key.value, str) and key.value.strip():
                out.add(key.value.strip())
    return out


def _help_card_commands() -> set[str]:
    text = (ROOT / "core" / "help_card.py").read_text(encoding="utf-8")
    out: set[str] = set()
    for match in re.finditer(r'"k":\s*"([^"]+)"', text):
        title = html.unescape(match.group(1))
        for token in re.findall(r"fgo[^\s/|，,。；;]+", title):
            out.add(token)
    return out


def _settings_card_commands() -> set[str]:
    text = (ROOT / "core" / "settings_card.py").read_text(encoding="utf-8")
    out: set[str] = set()
    for match in re.finditer(r'\(\s*"(fgo[^"]+)"\s*,', text):
        token = html.unescape(match.group(1)).split()[0]
        if token:
            out.add(token)
    return out


def _help_text() -> str:
    files = sorted(HELP_DIR.glob("*.md"))
    assert files, "缺少 docs/mila-help/*.md"
    return "\n".join(p.read_text(encoding="utf-8") for p in files)


def test_help_covers_registered_commands_and_aliases():
    tokens = (_decorator_commands() | _space_commands()
              | _help_card_commands() | _settings_card_commands())
    hay = _norm(_help_text())

    def present(token: str) -> bool:
        t = _norm(token)
        if t.startswith("fgo"):
            return t in hay
        return ("fgo" + t) in hay

    missing = sorted(t for t in tokens if not present(t))
    assert not missing, "Mila 帮助源缺少这些用户可见指令/别名：" + "、".join(missing)


def test_help_explains_admin_install_and_privacy():
    admin = (HELP_DIR / "admin.md").read_text(encoding="utf-8")
    all_text = _help_text()

    for phrase in ("仅管理员", "masters", "fgo设置", "fgo下载资源", "fgo拉黑",
                   "fgo添加白名单", "fgo问题列表", "fgo公告测试"):
        assert phrase in admin, f"admin.md 缺少：{phrase}"
    for phrase in ("安装", "重启 core", "fgo测试", "fgo帮助", "fgo摩根"):
        assert phrase in admin, f"admin.md 缺少安装/验证说明：{phrase}"
    for phrase in ("私聊", "不要发到群里", "不要发给 Mila", "密码", "登出"):
        assert phrase in all_text, f"帮助源缺少隐私提示：{phrase}"


def test_help_exporter_mirrors_and_checks(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "README.md").write_text("# 测试帮助\n\nfgo导入\n", encoding="utf-8")
    (source / "commands.md").write_text("# 指令\n\nfgo卡池\n", encoding="utf-8")

    root = tmp_path / "wiki"
    root.mkdir()
    (root / "help").mkdir()
    (root / "help" / "other.md").write_text("# 不该被改\n", encoding="utf-8")

    result = mh.write(root, source)
    target = root / "help" / "fgouid"
    assert result["written"] == 2
    assert (target / "README.md").read_text(encoding="utf-8").startswith("# 测试帮助")
    assert stat.S_IMODE((target / "README.md").stat().st_mode) == 0o644
    assert stat.S_IMODE(target.stat().st_mode) == 0o755
    assert (root / "help" / "other.md").read_text(encoding="utf-8") == "# 不该被改\n"
    clean = mh.check(root, source)
    assert not clean["missing"] and not clean["extra"] and not clean["different"]

    (target / "README.md").write_text("changed", encoding="utf-8")
    (target / "stale.md").write_text("# stale\n", encoding="utf-8")
    bad = mh.check(root, source)
    assert bad["different"] == ["README.md"]
    assert bad["extra"] == ["stale.md"]

    # 重新导出：恢复内容并清理目标目录内的旧 .md，不动 help/ 其它文件
    mh.write(root, source)
    assert mh.check(root, source) == {
        "target": str(target), "source_count": 2, "target_count": 2,
        "missing": [], "extra": [], "different": [],
    }
    assert (root / "help" / "other.md").exists()


def test_exporter_cli_check_returns_nonzero_on_drift(tmp_path):
    root = tmp_path / "wiki"
    root.mkdir()
    assert mh.main(["--write", str(root)]) == 0
    assert mh.main(["--check", str(root)]) == 0
    (root / "help" / "fgouid" / "README.md").write_text("drift\n", encoding="utf-8")
    assert mh.main(["--check", str(root)]) == 1
