#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨年冻结现有用户的上一游戏年度数据（一年一次）。

冻结项（缺才写，已有不覆盖，避免把下一年数据倒灌）：
  * meta.snapshots[year]  五星累计获得次数（缺时从 meta.coll_raw 重建）
  * meta.year_agg[year]   年度逐池聚合（有 sync.hist 才生成）
  * meta.prev_model       上一年的年度模型（model.year == year 时冻结）
  * meta.prev_saved_at    上一年模型对应的原数据时间

默认只 dry-run 打印汇总；确认后加 ``--apply`` 写入。写入保留原 saved_at。
用法：python3 tools/annual_snapshot.py --year 2026 [--apply]
"""
from __future__ import annotations

import argparse
import copy
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import recent_record, snapshot, userprofile  # noqa: E402


def snapshot_from_meta(meta: dict) -> dict[str, int]:
    """从已存的 coll_raw 重建五星累计次数快照（没有就返回空）。"""
    raw = (meta or {}).get("coll_raw") or {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, int] = {}
    for sid, row in raw.items():
        if not isinstance(row, dict):
            continue
        try:
            got = max(int(row.get("totalGetNum") or 0), int(row.get("getNum") or 0))
        except (TypeError, ValueError):
            continue
        if got > 0:
            out[str(sid)] = got
    return out


def plan_snapshot(model: dict, meta: dict, year: int, saved_at: int = 0,
                  now: int | None = None) -> dict:
    """返回该用户需要补写的 meta 字段；已存在的不覆盖。"""
    model = model or {}
    meta = meta or {}
    y = str(int(year))
    patch: dict = {}

    snaps = dict(meta.get("snapshots") or {})
    if not snaps.get(y):
        snap = snapshot_from_meta(meta)
        if snap:
            snaps[y] = snap
            ats = dict(meta.get("snapshots_at") or {})
            ats[y] = int(saved_at or now or time.time())
            keep = sorted(snaps)[-snapshot.KEEP_YEARS:]
            patch["snapshots"] = {k: snaps[k] for k in keep}
            patch["snapshots_at"] = {k: ats[k] for k in keep if k in ats}

    year_agg = dict(meta.get("year_agg") or {})
    hist = ((meta.get("sync") or {}).get("hist") or {})
    if y not in year_agg and hist:
        try:
            year_agg[y] = recent_record.year_summary(meta, int(year), now=now)
            patch["year_agg"] = {k: year_agg[k] for k in sorted(year_agg)[-3:]}
        except Exception:
            pass

    prev = meta.get("prev_model")
    if int(model.get("year") or 0) == int(year) and not (
            isinstance(prev, dict) and int(prev.get("year") or 0) == int(year)):
        archived = copy.deepcopy(model)
        archived.pop("_saved_at", None)
        patch["prev_model"] = archived
        if saved_at:
            patch["prev_saved_at"] = int(saved_at)

    return patch


def run(year: int, apply: bool = False, now: int | None = None) -> dict:
    stats = {"scanned": 0, "had_snapshot": 0, "added_snapshot": 0,
             "added_year_agg": 0, "added_prev_model": 0, "updated": 0,
             "skipped": 0, "errors": 0}
    for item in userprofile.list_all():
        stats["scanned"] += 1
        account = item.get("account") or item.get("uid")
        try:
            model = userprofile.load(account) or {}
            meta = userprofile.load_meta(account) or {}
            saved_at = int(item.get("saved_at") or 0)
            if ((meta.get("snapshots") or {}).get(str(int(year)))):
                stats["had_snapshot"] += 1
            patch = plan_snapshot(model, meta, int(year), saved_at=saved_at, now=now)
            if not patch:
                stats["skipped"] += 1
                continue
            if "snapshots" in patch:
                stats["added_snapshot"] += 1
            if "year_agg" in patch:
                stats["added_year_agg"] += 1
            if "prev_model" in patch:
                stats["added_prev_model"] += 1
            if apply:
                if not userprofile.update_meta_preserve_saved_at(account, patch):
                    stats["errors"] += 1
                    continue
                stats["updated"] += 1
        except Exception:
            stats["errors"] += 1
    return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, required=True, help="要冻结的上一游戏年度，如 2026")
    ap.add_argument("--apply", action="store_true", help="真正写入；默认仅 dry-run")
    ap.add_argument("--now", type=int, default=None, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    stats = run(int(a.year), apply=bool(a.apply), now=a.now)
    mode = "已写入" if a.apply else "dry-run（未写入）"
    parts = " ".join(f"{k}={v}" for k, v in stats.items())
    print(f"年度快照 {a.year} {mode}: {parts}")
    if stats["errors"]:
        print("有账号处理失败；请检查日志/权限后再重试；已有键不会覆盖。")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
