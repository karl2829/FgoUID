#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档新鲜度巡检：模块文档的 updated 是否落后于它引用的代码。

用法：
    python3 tools/check_docs.py            # 只警告，退出码 0
    python3 tools/check_docs.py --strict   # 有过期文档则退出码 1

判定：取模块 front-matter 里 code: 各路径的最后一次 git 提交日期（取最大），
若 updated 早于该日期，说明代码改了文档没跟上，打印警告。

注意：在浅克隆/无 git 环境下会跳过（打印提示）。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODULES = ROOT / "docs" / "modules"


def _front_matter(text: str) -> dict[str, str]:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    out: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.lstrip().startswith("#"):
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def _list_field(raw: str) -> list[str]:
    raw = (raw or "").strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    return [x.strip().strip("'\"") for x in raw.split(",") if x.strip()]


def _last_commit_date(path: str) -> _dt.date | None:
    try:
        r = subprocess.run(
            ["git", "-C", str(ROOT), "log", "-1", "--format=%cs", "--", path],
            capture_output=True, text=True, timeout=10,
        )
    except Exception:
        return None
    s = r.stdout.strip()
    if r.returncode != 0 or not s:
        return None
    try:
        return _dt.date.fromisoformat(s)
    except ValueError:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    if not (ROOT / ".git").exists():
        print("⚠ 不是 git 仓库，跳过巡检")
        return 0

    stale = []
    for p in sorted(MODULES.glob("*.md")):
        if p.name in ("README.md", "_TEMPLATE.md"):
            continue
        fm = _front_matter(p.read_text(encoding="utf-8"))
        updated = fm.get("updated", "")
        try:
            doc_date = _dt.date.fromisoformat(updated)
        except ValueError:
            print(f"⚠ {p.name}: updated 非法（{updated}）")
            stale.append(p.name)
            continue
        dates = [_last_commit_date(x) for x in _list_field(fm.get("code", ""))]
        dates = [d for d in dates if d]
        if not dates:
            continue
        last = max(dates)
        if doc_date < last:
            print(f"⚠ {p.name}: 文档 updated={doc_date} 落后于代码最后提交 {last}")
            stale.append(p.name)

    if not stale:
        print("✅ 模块文档与代码提交日期一致")
        return 0
    print(f"\n共 {len(stale)} 份文档可能过期：{'、'.join(stale)}")
    return 1 if args.strict else 0


if __name__ == "__main__":
    sys.exit(main())
