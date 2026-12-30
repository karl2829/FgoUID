#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 FGOUID 的 Mila 帮助源导出到 fgo-wiki 的 help/fgouid/。

- 源：本仓库 docs/mila-help/*.md（唯一源，面向群友的公开使用说明）
- 目标：<fgo-wiki-root>/help/fgouid/*.md（Mila 的 fgo_wiki 只读工具会扫描）
- 本工具只做确定性的文件镜像，不调用 LLM、不执行 git、不改 fgo-wiki 其它文件。

用法：
    python3 tools/export_mila_help.py --write <fgo-wiki-root>
    python3 tools/export_mila_help.py --check <fgo-wiki-root>
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = ROOT / "docs" / "mila-help"
TARGET_REL = Path("help") / "fgouid"
FILE_MODE = 0o644
DIR_MODE = 0o755


def source_files(source_dir: Path = SOURCE_DIR) -> list[Path]:
    source = Path(source_dir)
    if not source.is_dir():
        raise FileNotFoundError(f"帮助源目录不存在：{source}")
    files = sorted(
        p for p in source.iterdir()
        if p.is_file() and p.suffix == ".md"
    )
    if not files:
        raise FileNotFoundError(f"帮助源目录没有 Markdown：{source}")
    return files


def target_dir(wiki_root: str | Path) -> Path:
    root = Path(wiki_root).expanduser()
    if not root.is_dir():
        raise FileNotFoundError(f"fgo-wiki 根目录不存在：{root}")
    return root.resolve() / TARGET_REL


def _safe_name(name: str) -> str:
    # 源目录只取直接子文件；这里再做一层防御，避免导出工具被改坏时越出目标目录。
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        raise ValueError(f"非法帮助文件名：{name!r}")
    return name


def write(wiki_root: str | Path, source_dir: Path = SOURCE_DIR) -> dict:
    """镜像帮助源到目标目录，返回写入/删除数量。只改 help/fgouid/*.md。"""
    files = source_files(source_dir)
    target = target_dir(wiki_root)
    target.mkdir(parents=True, exist_ok=True)
    target.parent.chmod(DIR_MODE)
    target.chmod(DIR_MODE)

    wanted = {_safe_name(p.name) for p in files}
    removed = 0
    for old in target.iterdir():
        if old.is_file() and old.suffix == ".md" and old.name not in wanted:
            old.unlink()
            removed += 1

    for source in files:
        name = _safe_name(source.name)
        dest = target / name
        tmp = target / f".{name}.tmp"
        tmp.write_bytes(source.read_bytes())
        os.chmod(tmp, FILE_MODE)
        os.replace(tmp, dest)
    return {"target": str(target), "written": len(files), "removed": removed}


def check(wiki_root: str | Path, source_dir: Path = SOURCE_DIR) -> dict:
    """只读比较源与目标；返回 missing / extra / different 列表。"""
    files = source_files(source_dir)
    target = target_dir(wiki_root)
    wanted = {_safe_name(p.name): p for p in files}
    actual = {
        p.name: p for p in target.iterdir()
        if p.is_file() and p.suffix == ".md"
    } if target.is_dir() else {}
    missing = sorted(set(wanted) - set(actual))
    extra = sorted(set(actual) - set(wanted))
    different = sorted(
        name for name in set(wanted) & set(actual)
        if wanted[name].read_bytes() != actual[name].read_bytes()
    )
    return {
        "target": str(target),
        "source_count": len(wanted),
        "target_count": len(actual),
        "missing": missing,
        "extra": extra,
        "different": different,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--write", metavar="FGO_WIKI_ROOT",
                       help="镜像导出到 <root>/help/fgouid/；会删除该目录里源中已不存在的 *.md")
    group.add_argument("--check", metavar="FGO_WIKI_ROOT",
                       help="只读比对；缺失、内容漂移或多余旧文件时返回非零")
    args = ap.parse_args(argv)
    try:
        if args.write is not None:
            result = write(args.write)
            print(f"✓ 已导出 {result['written']} 个帮助文件 → {result['target']}"
                  f"（清理旧文件 {result['removed']} 个）")
            return 0
        result = check(args.check)
        problems = []
        if result["missing"]:
            problems.append("缺少：" + "、".join(result["missing"]))
        if result["extra"]:
            problems.append("目标多出：" + "、".join(result["extra"]))
        if result["different"]:
            problems.append("内容不一致：" + "、".join(result["different"]))
        if problems:
            print(f"✗ help/fgouid 与帮助源不一致：{result['target']}", file=sys.stderr)
            for line in problems:
                print("  " + line, file=sys.stderr)
            print("  重新导出：python3 tools/export_mila_help.py --write <fgo-wiki-root>",
                  file=sys.stderr)
            return 1
        print(f"✓ help/fgouid 与帮助源一致（{result['source_count']} 个文件）：{result['target']}")
        return 0
    except (OSError, ValueError) as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
