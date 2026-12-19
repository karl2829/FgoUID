# -*- coding: utf-8 -*-
"""原子落盘：同目录临时文件 → fsync → 权限 → os.replace。

用户档案、索引、会话文件都含用户数据/凭据，必须避免写到一半被中断留下损坏文件。
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path


def write_bytes(path: str | Path, data: bytes, *, mode: int = 0o600) -> None:
    """原子写入 bytes；失败时不破坏原文件，并清理临时文件。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent)
    )
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, target)
        try:
            dfd = os.open(target.parent, os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        except OSError:
            pass
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def write_text(path: str | Path, text: str, *, mode: int = 0o600,
               encoding: str = "utf-8") -> None:
    write_bytes(path, str(text).encode(encoding), mode=mode)
