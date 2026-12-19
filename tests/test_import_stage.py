# -*- coding: utf-8 -*-
"""私聊抓包文件暂存与读取。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from core import import_json, import_stage

ROOT = Path(__file__).resolve().parent.parent


def setup_function():
    import_stage.reset_for_tests()


def test_stage_and_take_latest_and_expiry():
    import_stage.stage_file("100", "https://example/1.txt", "a.txt", "url", now=100)
    import_stage.stage_file("100", "https://example/2.txt", "b.txt", "url", now=110)
    e = import_stage.take_file("100", now=111)
    assert e is not None and e["file_name"] == "b.txt"
    assert import_stage.take_file("100", now=112) is None

    import_stage.stage_file("100", "https://example/3.txt", "c.txt", "url", now=200)
    assert import_stage.take_file("100", now=200 + import_stage.TTL + 1) is None


def test_stage_is_scoped_and_private_key():
    import_stage.stage_file("100", "https://example/a", "a.txt", "url", scope="direct", now=10)
    assert import_stage.take_file("100", scope="group", now=11) is None
    assert import_stage.take_file("200", scope="direct", now=11) is None
    assert import_stage.take_file("100", scope="direct", now=11)["file_name"] == "a.txt"


def test_load_bytes_url_limit_and_base64(monkeypatch):
    monkeypatch.setattr(import_stage, "_validate_public_url", lambda url: None)

    class _Resp:
        def __init__(self, data): self.data = data
        def read(self, n=-1): return self.data[:n] if n >= 0 else self.data
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_open(req, timeout=60):
        return _Resp(b"x" * 20)

    entry = {"file": "https://example/response.txt", "file_type": "url"}
    assert import_stage.load_bytes(entry, max_bytes=20, opener=fake_open) == b"x" * 20
    with pytest.raises(ValueError):
        import_stage.load_bytes(entry, max_bytes=19, opener=fake_open)

    e2 = {"file": "base64://eyJjYWNoZSI6e319", "file_type": "base64"}
    assert import_stage.load_bytes(e2) == b'{"cache":{}}'


def test_load_bytes_rejects_private_and_non_http_urls():
    for url in ("http://127.0.0.1/x", "http://10.0.0.8/x",
                "http://169.254.169.254/latest", "http://localhost/x",
                "file:///tmp/x"):
        with pytest.raises(ValueError):
            import_stage.load_bytes({"file": url, "file_type": "url"})


def test_import_json_strips_http_response_headers():
    import base64
    import gzip

    payload = json.dumps({"cache": {"replaced": {"userGame": [{"userId": 123}]}}},
                         separators=(",", ":")).encode()
    b64 = base64.b64encode(payload)
    # 抓包工具导出：保留 HTTP 头，正文已经是解码后的 base64（截图里的格式）
    raw = (b"HTTP/1.1 200 OK\r\nServer: Tengine\r\n"
           b"Transfer-Encoding: chunked\r\nContent-Encoding: gzip\r\n\r\n" + b64)
    assert import_json.parse(raw)["userGame"][0]["userId"] == 123

    # 原始 chunked + gzip 的 HTTP 响应
    gz = gzip.compress(payload)
    chunked = f"{len(gz):x}\r\n".encode() + gz + b"\r\n0\r\n\r\n"
    raw2 = (b"HTTP/1.1 200 OK\nTransfer-Encoding: chunked\n"
            b"Content-Encoding: gzip\n\n" + chunked)
    assert import_json.parse(raw2)["userGame"][0]["userId"] == 123

    # 换行折行的 base64 也要能解
    wrapped = b"HTTP/1.1 200 OK\n\n" + base64.encodebytes(payload)
    assert import_json.parse(wrapped)["userGame"][0]["userId"] == 123

    # HTTP 包装的非 login JSON：解码成功但不是 topLogin
    bad = (b"HTTP/1.1 200 OK\n\n" +
           base64.b64encode(b'{"cache":{"replaced":{"userGachaDrawHistory":[]}}}'))
    with pytest.raises(ValueError):
        import_json.parse(bad)


def test_import_json_url_encoded_base64_and_bare_gzip():
    import base64
    import gzip
    import urllib.parse

    payload = b'{"cache":{"replaced":{"userGame":[{"userId":456}]}}}'
    # 国服/台服：base64 后整体 URL 编码（Chaldea decoder: URL decode -> base64）
    raw = urllib.parse.quote_from_bytes(base64.b64encode(payload), safe="").encode()
    assert import_json.parse(raw)["userGame"][0]["userId"] == 456

    # 带 HTTP 响应头 + URL 编码 base64
    http_raw = (b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\n\r\n" + raw)
    assert import_json.parse(http_raw)["userGame"][0]["userId"] == 456

    # 裸 gzip（下载代理已给压缩内容、没有 HTTP 头）也要能解
    assert import_json.parse(gzip.compress(payload))["userGame"][0]["userId"] == 456
    # chunked + gzip 的裸 HTTP 响应
    gz = gzip.compress(payload)
    chunked = f"{len(gz):x}\r\n".encode() + gz + b"\r\n0\r\n\r\n"
    raw2 = b"HTTP/1.1 200 OK\nTransfer-Encoding: chunked\nContent-Encoding: gzip\n\n" + chunked
    assert import_json.parse(raw2)["userGame"][0]["userId"] == 456


def test_import_sync_meta_from_toplogin_user_gacha():
    from core import import_meta

    rep = {"userGacha": [
        {"gachaId": 7, "num": 12, "tenNum": 1, "updatedAt": 100, "extra": "x"},
        {"gachaId": 8, "num": 0},
        {"gachaId": "bad", "num": 3},
    ]}
    meta = import_meta.sync_meta(rep, now=1234)
    assert meta["at"] == 1234
    assert meta["nums"] == {"7": 12, "8": 0}
    assert meta["hist"] == {}
    assert meta["hist_incomplete"] is False
    assert meta["hist_range"]["rows"] == 0
    assert meta["gacha_raw"][0]["gachaId"] == 7
    assert "extra" not in meta["gacha_raw"][0]


def test_import_writes_sync_meta_and_journey_before_save():
    src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "commands").glob("*.py")))
    i = src.index("async def fgo_import(")
    body = src[i:src.index('@sv.on_fullmatch(("日常"', i)]
    assert 'meta["sync"] = import_meta.sync_meta(rep)' in body
    assert 'model["journey"] = journey_mod.build(rep, model, meta)' in body
    assert body.index('model["journey"]') < body.index("userprofile.save(account, model, meta)")


def test_import_json_parses_wrapped_toplogin():
    raw = b'{"cache":{"replaced":{"userGame":[{"userId":123}]}}}'
    rep = import_json.parse(raw)
    assert rep["userGame"][0]["userId"] == 123
    with pytest.raises(ValueError):
        import_json.parse(b'{"cache":{"replaced":{"userGachaDrawHistory":[]}}}')


def test_only_private_file_handler_and_staged_consumption_exist():
    src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "commands").glob("*.py")))
    assert '@sv.on_file("txt", block=False, prefix=False)' in src
    assert '@sv.on_file("json", block=False, prefix=False)' in src
    assert '@sv.on_file("php", block=False, prefix=False)' in src
    # 文件处理器只接收私聊
    start = src.index("async def fgo_import_file")
    body = src[start:src.index('@sv.on_command(("导入"', start)]
    assert 'ev.user_type) != "direct"' in body or "ev.user_type != \"direct\"" in body
    assert "import_stage.stage_file" in body
    assert "import_json" not in body and "userprofile" not in body  # 文件到达时不解析、不建档
    # 导入命令消费暂存文件；直接贴 JSON 时区服前缀不能再塞进正文
    imp = src[src.index("async def fgo_import("):]
    assert "import_stage.take_file" in imp
    assert "import_stage.load_bytes" in imp
    assert 'raw = text[text.index("{"):].encode()' in imp


def test_import_json_rejects_decompression_bomb(monkeypatch):
    import gzip

    big = b'{"cache":{"replaced":{"userGame":[{"userId":1}]}}}' + b" " * 5000
    monkeypatch.setattr(import_json, "MAX_DECODED_BYTES", 1024)
    with pytest.raises(import_json.DecodeLimitError):
        import_json.parse(gzip.compress(big))
