# -*- coding: utf-8 -*-
"""私聊抓包响应文件的短暂暂存。

QQ 文件消息不能附带指令文本；这里只保存「该私聊用户最后发送的文件」
（文件名 + QQ 下载链接/base64），等用户再发 `fgo导入` 时才读取和解析。
不在收到文件时自动建档，群聊不进入暂存。
"""
from __future__ import annotations

import base64
import ipaddress
import os
import socket
import time
import urllib.request
from pathlib import Path
from typing import Callable
from urllib.parse import urljoin, urlsplit

TTL = max(30, int(os.environ.get("FGOUID_IMPORT_FILE_TTL", "300")))
MAX_BYTES = max(1, int(os.environ.get("FGOUID_IMPORT_FILE_MAX_MB", "64"))) * 1024 * 1024


def _validate_public_url(url: str) -> None:
    """只允许公开 http(s) 地址，阻止访问本机/内网/链路本地地址。"""
    parts = urlsplit(str(url or "").strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("仅支持公开的 http/https 链接")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError as e:
        raise ValueError("链接端口非法") from e
    try:
        infos = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
    except OSError as e:
        raise ValueError("链接主机无法解析") from e
    if not infos:
        raise ValueError("链接主机无法解析")
    for info in infos:
        raw_ip = str(info[4][0]).split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(raw_ip)
        except ValueError:
            raise ValueError("链接主机地址非法")
        if not ip.is_global:
            raise ValueError("不允许访问内网/本机地址")


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urljoin(req.full_url, newurl)
        _validate_public_url(target)
        return super().redirect_request(req, fp, code, msg, headers, target)


_SAFE_OPENER = urllib.request.build_opener(_SafeRedirectHandler())


def _open_url(req: urllib.request.Request, timeout: float = 60.0,
              opener: Callable | None = None):
    if opener is not None:
        return opener(req, timeout=timeout)
    return _SAFE_OPENER.open(req, timeout=timeout)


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
        _validate_public_url(val)
        req = urllib.request.Request(val, headers={"User-Agent": "FGOUID/0.1"})
        with _open_url(req, timeout=timeout, opener=opener) as r:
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
