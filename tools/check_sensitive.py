#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布前敏感信息门禁：检查当前树 / 暂存区 / git 历史。

用法：
    python3 tools/check_sensitive.py              # 当前工作树（已跟踪 + 未忽略的新文件）
    python3 tools/check_sensitive.py --staged     # git pre-commit：只查暂存内容
    python3 tools/check_sensitive.py --history    # 全部历史新增行（CI/发布前复核）

设计原则：
  * 只报告 文件/位置/规则，不回显敏感值，避免 CI 日志二次泄漏。
  * 当前树扫描与暂存检查是主要门禁；历史扫描用于定期复核（跳过游戏数据/素材等大目录）。
  * 明确的合成测试标识放在 ALLOW_SYNTHETIC_IDS；任何真实账号/主机/邮箱/密钥不要写入仓库。
  * 这是兜底门禁，不替代 GitHub Secret Scanning / Push Protection 和人工审查。
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_BYTES = 2_000_000
SELF_PATHS = {"tools/check_sensitive.py", "scripts/check_sensitive.py"}
ALLOW_SYNTHETIC_IDS = {"1000000000", "100000000001", "123456"}  # 已公开的合成测试值
ALLOW_EMAILS = {"git@" + "github.com"}
ALLOW_EMAIL_DOMAINS = {"example.com", "example.org", "users.noreply.github.com"}
IMAGE_TLDS = {"png", "jpg", "jpeg", "webp", "gif", "svg", "ttf", "otf", "woff", "woff2"}

SKIP_PREFIXES = (
    "data/cache/", "assets/", "card/", "raw/", "out/", ".venv/", "node_modules/",
    "__pycache__/", ".pytest_cache/", "card-render/out/", "card-render/assets/",
    "card-render/data/", "card-render/.venv/",
)
SKIP_FILES = {"data/fgo.db", "package-lock.json", "data/cache"}
HISTORY_SKIP_PREFIXES = SKIP_PREFIXES + ("data/", "entities/", "references/", "raw/")

RULES = [
    ("private_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("api_key", re.compile(r"\b(?:sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16})\b")),
    ("webhook", re.compile(r"https://(?:hooks\.slack\.com/services/|(?:canary\.|ptb\.)?discord(?:app)?\.com/api/webhooks/)\S+")),
    ("bearer", re.compile(r"(?i)\bAuthorization\s*[:=]\s*[\"']?(?:Bearer|Basic)\s+[A-Za-z0-9._~+/-]{12,}")),
    ("secret_assign", re.compile(
        r"""(?i)\b(?:password|passwd|pwd|api[_-]?key|secret|access[_-]?token|refresh[_-]?token|session[_-]?token|cookie|credentials?|auth[_-]?token)\b\s*[:=]\s*["']([^"'\n]{6,})["']""")),
    ("public_ip", re.compile(r"(?<![0-9.])(?:\d{1,3}\.){3}\d{1,3}(?![0-9.])")),
    ("home_path", re.compile(r"/home/[A-Za-z0-9_.-]+")),
    ("labeled_qq_uid", re.compile(r"(?i)\b(?:qq|uid)\s*[:=#]?\s*(\d{5,12})\b")),
    ("personal_email", re.compile(r"(?i)\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}\b")),
]


def _git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.DEVNULL)


def _is_test_path(rel: str) -> bool:
    return rel.startswith("tests/") or "/test_" in rel or rel.startswith("scripts/test_")


def _should_skip(rel: str, history: bool = False) -> bool:
    if rel in SKIP_FILES or rel in SELF_PATHS:
        return True
    prefixes = HISTORY_SKIP_PREFIXES if history else SKIP_PREFIXES
    return any(rel.startswith(p) for p in prefixes)


def _valid_public_ip(value: str) -> bool:
    octets = [int(x) for x in value.split(".")]
    if any(x > 255 for x in octets):
        return False
    if octets[0] in (0, 10, 127) or octets[0] >= 224:
        return False
    if octets[0] == 192 and octets[1] == 168:
        return False
    if octets[0] == 172 and 16 <= octets[1] <= 31:
        return False
    if octets[0] == 169 and octets[1] == 254:
        return False
    if octets[0] == 192 and octets[1] == 0 and octets[2] == 2:
        return False
    if octets[0] == 198 and octets[1] == 51 and octets[2] == 100:
        return False
    if octets[0] == 203 and octets[1] == 0 and octets[2] == 113:
        return False
    return True


def _line_rules(rel: str, line: str, history: bool = False) -> list[str]:
    if "sensitive-guard: allow" in line:
        return []
    hits: list[str] = []
    for name, rx in RULES:
        for m in rx.finditer(line):
            val = m.group(1) if rx.groups else m.group(0)
            if name == "secret_assign" and _is_test_path(rel):
                continue
            if name == "secret_assign" and val in {"<redacted>", "***REMOVED***"}:
                continue
            if name == "public_ip" and not _valid_public_ip(val):
                continue
            if name == "labeled_qq_uid" and val in ALLOW_SYNTHETIC_IDS:
                continue
            if name == "home_path" and val == "/home/user":
                continue  # 历史脱敏后的通用占位路径，不含真实用户名
            if name == "personal_email":
                low = val.lower()
                if low in ALLOW_EMAILS:
                    continue
                domain = low.rsplit("@", 1)[-1]
                if domain in ALLOW_EMAIL_DOMAINS:
                    continue
                if low.rsplit(".", 1)[-1] in IMAGE_TLDS:
                    continue
            hits.append(name)
            break
    return hits


def _scan_text(text: str, rel: str, history: bool = False) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if history and len(line) > 5000:
            continue
        for rule in _line_rules(rel, line, history):
            out.append((lineno, rule))
    return out


def _read_worktree(root: Path, rel: str) -> str | None:
    p = root / rel
    if not p.is_file():
        return None
    try:
        if p.stat().st_size > MAX_BYTES:
            return None
        data = p.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:4096]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def scan_worktree(root: Path) -> list[str]:
    files = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0")
    findings: list[str] = []
    for raw in sorted(set(x for x in files if x)):
        rel = raw.decode("utf-8", "replace")
        if _should_skip(rel):
            continue
        text = _read_worktree(root, rel)
        if text is None:
            continue
        for lineno, rule in _scan_text(text, rel):
            findings.append(f"{rel}:{lineno} [{rule}]")
    return findings


def scan_staged(root: Path) -> list[str]:
    raw_files = _git(root, "diff", "--cached", "--name-only", "--diff-filter=ACM", "-z").split(b"\0")
    findings: list[str] = []
    for raw in raw_files:
        if not raw:
            continue
        rel = raw.decode("utf-8", "replace")
        if _should_skip(rel):
            continue
        try:
            data = _git(root, "show", f":{rel}")
        except subprocess.CalledProcessError:
            continue
        if len(data) > MAX_BYTES or b"\0" in data[:4096]:
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, rule in _scan_text(text, rel):
            findings.append(f"{rel}:{lineno} [{rule}]")
    return findings


def scan_history(root: Path) -> list[str]:
    cmd = ["git", "-C", str(root), "log", "--all", "--format=COMMIT %H %ad %s", "--date=short",
           "-p", "--no-color", "--no-ext-diff", "--unified=0", "--diff-filter=AM"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                            encoding="utf-8", errors="replace")
    findings: list[str] = []
    commit, rel = "", ""
    assert proc.stdout is not None
    for line in proc.stdout:
        if line.startswith("COMMIT "):
            commit = line[7:].split(" ", 1)[0]
            rel = ""
            continue
        if line.startswith("+++ b/"):
            rel = line[6:].rstrip("\n")
            continue
        if not line.startswith("+") or line.startswith("+++") or not rel:
            continue
        if _should_skip(rel, history=True):
            continue
        text = line[1:].rstrip("\n")
        if len(text) > 5000:
            continue
        for rule in _line_rules(rel, text, history=True):
            findings.append(f"{commit[:10]} {rel} [{rule}]")
    proc.wait()
    return findings


def main() -> int:
    ap = argparse.ArgumentParser(description="敏感信息门禁（只报告位置，不回显值）")
    ap.add_argument("--root", default=str(ROOT), help="仓库根目录（默认脚本所在仓库）")
    ap.add_argument("--staged", action="store_true", help="只检查暂存区（pre-commit 用）")
    ap.add_argument("--history", action="store_true", help="检查历史新增行（较慢）")
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if args.staged and args.history:
        ap.error("--staged 与 --history 不能同时使用")
    if args.staged:
        findings, scope = scan_staged(root), "staged"
    elif args.history:
        findings, scope = scan_history(root), "history"
    else:
        findings, scope = scan_worktree(root), "worktree"
    if findings:
        print(f"✗ 敏感信息检查发现 {len(findings)} 处疑似内容（scope={scope}）：", file=sys.stderr)
        for item in findings[:200]:
            print(f"  {item}", file=sys.stderr)
        if len(findings) > 200:
            print(f"  ... 其余 {len(findings) - 200} 处省略", file=sys.stderr)
        print("处理：改为占位符/合成测试值/仓库外 ~/.config 配置；确认非敏感时在行尾加 `sensitive-guard: allow`。",
              file=sys.stderr)
        return 1
    print(f"✓ 敏感信息检查通过（scope={scope}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
