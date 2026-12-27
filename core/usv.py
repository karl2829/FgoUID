# -*- coding: utf-8 -*-
"""``userSvt`` 多副本行 → ``meta["usv_raw"]`` 的合并口径。

同一 ``svtId`` 在 ``userSvt`` 里可能有多行（满宝后多出的副本、另练的一只）。
合并时：

* ``createdAt`` 取最早的有效时间（首次获取）
* ``treasureDeviceLv1`` 累加（总持有数）
* ``lv`` 取最高（另一只练度更高的副本不能被低等级行覆盖）
* ``np_max`` 取单只副本的最高宝具等级（不是累加值；满宝 = 5）
* ``np_lv`` 是最高宝具那只副本的等级（同宝具取等级最高），供年度从者展示

其它字段保留最后一次出现的行的值。
"""
from __future__ import annotations

FIELDS = ("createdAt", "updatedAt", "lv", "exp", "treasureDeviceLv1",
          "skillLv1", "skillLv2", "skillLv3", "limitCount")


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def merge_rows(rows) -> dict[str, dict]:
    """合并 ``rep["userSvt"]`` 的多副本行，返回以 ``str(svtId)`` 为键的字典。"""
    out: dict[str, dict] = {}
    best: dict[int, tuple[int, int]] = {}
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        try:
            sid = int(r["svtId"])
        except (TypeError, ValueError, KeyError):
            continue
        row = {k: r.get(k) for k in FIELDS}
        np_this = _int(row.get("treasureDeviceLv1"), 1)
        lv_this = _int(row.get("lv"))
        cand = (np_this, lv_this)
        if sid not in best or cand > best[sid]:
            best[sid] = cand
        old = out.get(str(sid))
        if old:
            times = [t for t in (_int(old.get("createdAt")),
                                 _int(row.get("createdAt"))) if t > 0]
            if times:
                row["createdAt"] = min(times)
            row["treasureDeviceLv1"] = (
                _int(old.get("treasureDeviceLv1"), 1)
                + np_this
            )
            row["lv"] = max(_int(old.get("lv")), lv_this)
        out[str(sid)] = row
    for sid, (np_max, np_lv) in best.items():
        merged = out.get(str(sid))
        if merged is not None:
            merged["np_max"] = np_max
            merged["np_lv"] = np_lv
    return out
