# -*- coding: utf-8 -*-
"""同步编排脚本：步骤表完整、检查模式只读。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import sync_all  # noqa: E402


def test_every_step_script_exists():
    for script, _desc, _q in sync_all.STEPS:
        assert (ROOT / "tools" / script).is_file(), f"缺脚本 {script}"


def test_every_step_has_count_query():
    for script, desc, (table, sql) in sync_all.STEPS:
        assert table and sql.lower().startswith("select count(*)"), f"{script} 校验语句不对"


def test_check_mode_does_not_write(monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(sync_all.subprocess, "run", lambda *a, **k: called.append(a))
    monkeypatch.setenv("FGO_WIKI", str(tmp_path))     # 用临时目录当 wiki，避免依赖本机路径
    rc = sync_all.main(["sync_all.py", "--check", "voice"])
    assert rc == 0
    assert called == []          # 检查模式不执行任何同步脚本


def test_table_counts_are_readable():
    for _s, _d, (_t, sql) in sync_all.STEPS:
        assert sync_all._count(sql) is not None
