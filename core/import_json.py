# -*- coding: utf-8 -*-
"""导入外部抓包/导出数据（A 路线）：不扫码也能出卡。

支持的输入：
1. Reqable/Charles 抓到的 login 响应原文（国服/台服常见 URL 编码 + base64，可能带多层 gzip/zlib）；
   也支持带 HTTP 响应头的抓包导出（Transfer-Encoding: chunked / Content-Encoding: gzip）
2. 已解码的 JSON：{"cache": {"replaced": ...}} 或 {"response": [...]}
3. 我们自己的 topLogin 缓存（直接是 replaced 字典）
"""
from __future__ import annotations

import base64
import gzip
import io
import json
import os
import re
from urllib.parse import unquote_to_bytes
import zlib

MAX_DECODED_BYTES = max(
    1, int(os.environ.get("FGOUID_IMPORT_MAX_DECODED_MB", "64"))
) * 1024 * 1024


class DecodeLimitError(ValueError):
    """导入数据在解码/解压后超过安全上限。"""


def _check_size(blob: bytes, stage: str = "解码") -> None:
    if len(blob) > MAX_DECODED_BYTES:
        raise DecodeLimitError(
            f"导入数据{stage}后超过 {max(1, MAX_DECODED_BYTES // 1024 // 1024)}MB 上限"
        )


def _decompress_gzip(blob: bytes) -> bytes:
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as f:
        out = f.read(MAX_DECODED_BYTES + 1)
        if len(out) > MAX_DECODED_BYTES or f.read(1):
            raise DecodeLimitError(
                f"导入数据解压后超过 {max(1, MAX_DECODED_BYTES // 1024 // 1024)}MB 上限"
            )
    return out


def _decompress_zlib(blob: bytes) -> bytes:
    d = zlib.decompressobj()
    out = d.decompress(blob, MAX_DECODED_BYTES + 1)
    if len(out) > MAX_DECODED_BYTES or d.unconsumed_tail:
        raise DecodeLimitError(
            f"导入数据解压后超过 {max(1, MAX_DECODED_BYTES // 1024 // 1024)}MB 上限"
        )
    if not d.eof:
        raise ValueError("zlib 数据不完整")
    rest = d.flush()
    out += rest
    _check_size(out, "解压")
    return out


def _try_json(blob: bytes) -> dict | None:
    try:
        data = json.loads(blob.decode("utf-8", "replace"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _split_http(raw: bytes) -> tuple[bytes, dict[str, str]]:
    """剥离抓包工具导出的 HTTP 响应头；没有响应头时原样返回。"""
    raw = raw.lstrip(b"\xef\xbb\xbf\r\n\t ")
    if not re.match(rb"(?i)^HTTP/\d(?:\.\d)?\s+\d{3}", raw):
        return raw, {}
    m = re.search(rb"\r?\n\r?\n", raw)
    if not m:
        raise ValueError("HTTP 响应缺少响应头结束空行")
    head = raw[:m.start()].decode("latin-1", "replace")
    headers: dict[str, str] = {}
    for line in head.splitlines()[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return raw[m.end():], headers


def _dechunk(body: bytes) -> bytes:
    """解 HTTP/1.1 Transfer-Encoding: chunked 正文。"""
    out = bytearray()
    pos, n = 0, len(body)
    while pos < n:
        eol = body.find(b"\n", pos)
        if eol < 0:
            raise ValueError("chunked 数据不完整")
        line = body[pos:eol].strip().rstrip(b"\r").split(b";", 1)[0]
        try:
            size = int(line, 16)
        except Exception as e:  # noqa: BLE001
            raise ValueError("chunked 长度非法") from e
        pos = eol + 1
        if size == 0:
            break
        if pos + size > n:
            raise ValueError("chunked 数据不完整")
        out.extend(body[pos:pos + size])
        pos += size
        if body[pos:pos + 2] == b"\r\n":
            pos += 2
        elif body[pos:pos + 1] == b"\n":
            pos += 1
    return bytes(out)


def _looks_chunked(body: bytes) -> bool:
    eol = body.find(b"\n")
    if eol < 0:
        return False
    line = body[:eol].strip().rstrip(b"\r").split(b";", 1)[0]
    return bool(re.fullmatch(rb"[0-9a-fA-F]{1,16}", line))


def _decode_payload_inner(raw: bytes) -> dict:
    raw = raw.strip()
    _check_size(raw, "读取")
    data = _try_json(raw)
    if data:
        return data
    # base64 层层解，最多 5 层（gzip/zlib 混合）
    cur = raw
    for _ in range(5):
        try:
            cur = base64.b64decode(cur + b"==", validate=False)
        except Exception:
            break
        _check_size(cur)
        data = _try_json(cur)
        if data:
            return data
        if b"%" in cur:
            try:
                decoded = unquote_to_bytes(cur)
                _check_size(decoded)
                data = _try_json(decoded)
                if data:
                    return data
            except DecodeLimitError:
                raise
            except Exception:
                pass
        if re.match(rb"(?i)^HTTP/\d(?:\.\d)?\s+\d{3}", cur):
            try:
                return decode_payload(cur)
            except DecodeLimitError:
                raise
            except ValueError:
                pass
        for opener in (_decompress_gzip, _decompress_zlib):
            try:
                inner = opener(cur)
            except DecodeLimitError:
                raise
            except Exception:
                continue
            _check_size(inner, "解压")
            data = _try_json(inner)
            if data:
                return data
            cur = inner
    raise ValueError("无法解析这段数据，请确认是召唤记录/login 的响应")


def decode_payload(raw: bytes) -> dict:
    """尽量把任意包装的响应解成 dict。

    支持裸 JSON / URL 编码 / 多层 base64 / gzip / zlib，也支持带 HTTP 响应头的
    抓包导出文件（Transfer-Encoding: chunked、Content-Encoding: gzip 等）。
    国服/台服的原始响应通常是「URL 编码 + Base64」，这里补齐 URL 解码层。
    """
    _check_size(raw, "读取")
    body, headers = _split_http(raw)
    _check_size(body, "读取")
    te = (headers.get("transfer-encoding") or "").lower()
    enc = (headers.get("content-encoding") or "").lower()

    queue: list[bytes] = []
    seen: set[bytes] = set()

    def _add(blob: bytes) -> None:
        _check_size(blob)
        if blob and blob not in seen:
            seen.add(blob)
            queue.append(blob)

    _add(body)
    # URL 编码（国服/台服抓包常见）：%2F %2B %3D 等；最多剥两层
    for start in list(queue):
        cur = start
        for _ in range(2):
            if b"%" not in cur:
                break
            try:
                nxt = unquote_to_bytes(cur)
            except Exception:
                break
            if nxt == cur:
                break
            _add(nxt)
            cur = nxt
    # chunked / gzip / zlib 传输层解包；再补一次 URL 解码
    for start in list(queue):
        variants = [start]
        if "chunked" in te:
            try:
                if _looks_chunked(start):
                    variants.append(_dechunk(start))
            except ValueError:
                pass
        for v in variants:
            _add(v)
            if v[:2] == b"\x1f\x8b" or "gzip" in enc:
                try:
                    _add(_decompress_gzip(v))
                except DecodeLimitError:
                    raise
                except Exception:
                    pass
            if v[:1] == b"x" or "deflate" in enc:
                try:
                    _add(_decompress_zlib(v))
                except DecodeLimitError:
                    raise
                except Exception:
                    pass
    for start in list(queue):
        if b"%" in start:
            try:
                _add(unquote_to_bytes(start))
            except Exception:
                pass

    first_err: ValueError | None = None
    for blob in queue:
        try:
            return _decode_payload_inner(blob)
        except DecodeLimitError:
            raise
        except ValueError as e:
            if first_err is None:
                first_err = e
        # 有时最外层是 base64，里面才是 URL 编码/HTTP 响应
        if blob[:2] == b"\x1f\x8b":
            pass
    # 若 URL 解码后是 gzip/base64 套娃，最后再按原 inner 规则尝试
    for blob in queue:
        try:
            b64 = base64.b64decode(blob + b"==", validate=False)
        except Exception:
            continue
        _check_size(b64)
        if b"%" in b64:
            try:
                b64 = unquote_to_bytes(b64)
            except Exception:
                continue
            _check_size(b64)
        try:
            return _decode_payload_inner(b64)
        except DecodeLimitError:
            raise
        except ValueError:
            continue
    raise first_err or ValueError("无法解析这段数据，请确认是召唤记录/login 的响应")


def to_replaced(data: dict) -> dict:
    """归一化成 cache.replaced 结构（附带 __updated__）。"""
    if "cache" in data:
        cache = data.get("cache") or {}
        rep = dict(cache.get("replaced") or {})
        rep["__updated__"] = cache.get("updated") or {}
        if rep.get("userGame"):
            return rep
    if "response" in data:
        # 少数导出的结构：把 response 里的表摊平
        rep = {}
        for row in data.get("response") or []:
            for k, v in (row.get("success") or {}).items():
                if isinstance(v, list):
                    rep[k] = v
        if rep.get("userGame"):
            return rep
    if data.get("userGame"):
        return dict(data, __updated__=data.get("__updated__") or {})
    # Chaldea 导出：server 字段 + 表名
    for key in ("server", "data", "result"):
        sub = data.get(key)
        if isinstance(sub, dict):
            try:
                return to_replaced(sub)
            except ValueError:
                continue
    raise ValueError("结构里没有 userGame，应该不是 FGO 账号数据")


def parse(raw: bytes) -> dict:
    return to_replaced(decode_payload(raw))
