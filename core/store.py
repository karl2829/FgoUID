# -*- coding: utf-8 -*-
"""运行时数据目录（``<gsuid_core>/data/FGOUID``）与只读数据包分开。

仓库 ``data/fgo.db`` 是冻结的 bootstrap 库；实际查询使用数据目录里的运行时
``fgo.db``（缺失时从 bootstrap 复制，随后由 GitHub Release 自动更新）。
用户抽卡记录/预热进度/运行时 DB 这类**会写**的东西一律落在 GsCore 的资源目录里，
这样插件更新（git pull）不会覆盖用户数据。
"""
from __future__ import annotations

import tempfile
from pathlib import Path


def data_dir() -> Path:
    """可写数据目录；没有 GsCore 时退到临时目录（开发期自测用）。"""
    try:
        from gsuid_core.data_store import get_res_path

        p = get_res_path("FGOUID")
        p.mkdir(parents=True, exist_ok=True)
        return p
    except Exception:
        p = Path(tempfile.gettempdir()) / "FGOUID"
        p.mkdir(parents=True, exist_ok=True)
        return p


def file(name: str) -> Path:
    return data_dir() / name


def keep_recent(folder: Path, pattern: str, keep: int = 20) -> None:
    """同前缀卡片缓存保留最近 N 个（让切换礼装/特性/查询条件后能命中旧缓存）。"""
    try:
        files = sorted(folder.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
        for p in files[max(0, int(keep)):]:
            p.unlink(missing_ok=True)
    except Exception:
        pass
