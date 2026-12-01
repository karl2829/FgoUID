# -*- coding: utf-8 -*-
"""测试夹具：把可写数据目录指到 tmp，避免污染真实运行目录。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def tmp_data(tmp_path, monkeypatch):
    """每个用例一个干净的 data 目录（settings/waifu/feedback 都写这里）。"""
    from core import store

    monkeypatch.setattr(store, "data_dir", lambda: tmp_path)
    yield tmp_path
