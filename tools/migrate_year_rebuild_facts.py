# -*- coding: utf-8 -*-
"""一次性迁移：从已废弃的年度重建侧车只提取固定事件，然后删除旧侧车。

用法（在 FGOUID 的部署环境）：
    python tools/migrate_year_rebuild_facts.py [uid ...]
不传 uid 时遍历当前所有已建账号。只保留旧侧车 supplement 中
src=pick/self/bag 且 svt_id 非零的固定事件；年度 known/inferred/年度总数、
旧模型补出的 up/normal 等一律丢弃。
"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import gacha_facts, store, userprofile  # noqa: E402


def legacy_path(account: str) -> Path:
    region, num = userprofile.split_account(account)
    num = userprofile._safe_name(num)
    root = store.data_dir() / "year_rebuild"
    if region:
        return root / userprofile._safe_name(region) / f"{num}.json.gz"
    return root / f"{num}.json.gz"


def load_legacy(account: str) -> dict | None:
    try:
        data = json.loads(gzip.decompress(legacy_path(account).read_bytes()))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def migrate_one(account: str) -> tuple[int, int]:
    old_path = legacy_path(account)
    legacy = load_legacy(account)
    if legacy is None:
        return 0, 0
    facts = gacha_facts.extract_legacy(legacy)
    items = facts.get("supplement") or []
    if items:
        gacha_facts.save(account, facts)
    # 迁移成功后删除旧侧车；旧文件不再被任何生产路径读取。
    try:
        old_path.unlink()
    except FileNotFoundError:
        pass
    return len(legacy.get("supplement") or []), len(items)


def main(argv: list[str]) -> int:
    accounts = list(argv) or [u["account"] for u in userprofile.list_all()]
    total_old = total_kept = 0
    for account in accounts:
        old, kept = migrate_one(account)
        total_old += old
        total_kept += kept
    root = store.data_dir() / "year_rebuild"
    try:
        for d in sorted((p for p in root.rglob("*") if p.is_dir()),
                        key=lambda p: len(p.parts), reverse=True):
            try:
                d.rmdir()
            except OSError:
                pass
        try:
            root.rmdir()
        except OSError:
            pass
    except FileNotFoundError:
        pass
    print(f"migrated accounts={len(accounts)} old_supplement={total_old} kept_fixed_events={total_kept}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
