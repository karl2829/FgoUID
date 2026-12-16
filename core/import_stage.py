# -*- coding: utf-8 -*-
"""私聊抓包响应文件的短暂暂存。

QQ 文件消息不能附带指令文本；这里只保存「该私聊用户最后发送的文件」
（文件名 + QQ 下载链接/base64），等用户再发 `fgo导入` 时才读取和解析。
不在收到文件时自动建档，群聊不进入暂存。
"""
from __future__ import annotations

import base64
import os
import time
import urllib.request
from pathlib import Path
from typing import Callable

TTL = max(30, int(os.environ.get("FGOUID_IMPORT_FILE_TTL", "300")))
MAX_BYTES = max(1, int(os.environ.get("FGOUID_IMPORT_FILE_MAX_MB", "64"))) * 1024 * 1024

_STAGE: dict[tuple[str, str], dict] = {}


def _key(user_id: str, scope: str = "direct") -> tuple[str, str]:
    return (str(user_id), str(scope or "direct"))


def _prune(now: float | None = None) -> None:
    now = time.time() if now is None else float(now)
    for k, v in list(_STAGE.items()):
        if now - float(v.get("at") or 0) > TTL:
            _STAGE.pop(k, None)


def stage_file(user_id: str, file: str, file_name: str = "",
               file_type: str = "", scope: str = "direct",
               now: float | None = None) -> dict:
    """暂存文件元数据；同一用户只保留最新一份。"""
    now = time.time() if now is None else float(now)
    _prune(now)
    entry = {
        "user_id": str(user_id),
        "scope": str(scope or "direct"),
        "file": str(file or ""),
        "file_name": str(file_name or ""),
        "file_type": str(file_type or ""),
        "at": now,
    }
    _STAGE[_key(user_id, scope)] = entry
    return dict(entry)


def take_file(user_id: str, scope: str = "direct",
              now: float | None = None) -> dict | None:
    """取出并消费暂存文件；过期返回 None。"""
    now = time.time() if now is None else float(now)
    _prune(now)
    entry = _STAGE.pop(_key(user_id, scope), None)
    return dict(entry) if entry else None


def peek_file(user_id: str, scope: str = "direct",
              now: float | None = None) -> dict | None:
    now = time.time() if now is None else float(now)
    _prune(now)
    entry = _STAGE.get(_key(user_id, scope))
    return dict(entry) if entry else None


def reset_for_tests() -> None:
    _STAGE.clear()


def load_bytes(entry: dict, max_bytes: int | None = None,
               timeout: float = 60.0,
               opener: Callable | None = None) -> bytes:
    """读取暂存文件内容（URL 文件或 base64），带大小上限。"""
    limit = MAX_BYTES if max_bytes is None else max(1, int(max_bytes))
    val = str((entry or {}).get("file") or "").strip()
    if not val:
        raise ValueError("文件内容为空")
    if entry.get("file_type") == "url" or val.startswith(("http://", "https://")):
        req = urllib.request.Request(val, headers={"User-Agent": "FGOUID/0.1"})
        open_fn = opener or urllib.request.urlopen
        with open_fn(req, timeout=timeout) as r:  # type: ignore[union-attr]
            data = r.read(limit + 1)
        if len(data) > limit:
            raise ValueError(f"文件超过 {max(1, limit // 1024 // 1024)}MB 上限")
        return data
    if val.startswith("base64://") or entry.get("file_type") == "base64":
        if val.startswith("base64://"):
            val = val[len("base64://"):]
        try:
            data = base64.b64decode(val, validate=False)
        except Exception:
            data = val.encode("utf-8")
    else:
        data = val.encode("utf-8")
    if len(data) > limit:
        raise ValueError(f"文件超过 {max(1, limit // 1024 // 1024)}MB 上限")
    return data
