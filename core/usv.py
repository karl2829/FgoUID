# -*- coding: utf-8 -*-
"""``userSvt`` 多副本行 → ``meta["usv_raw"]`` 的合并口径。

同一 ``svtId`` 在 ``userSvt`` 里可能有多行（满宝后多出的副本、另练的一只）。
合并时：

* ``createdAt`` 取最早的有效时间（首次获取）
* ``treasureDeviceLv1`` 累加（真实宝具等级）
* ``lv`` 取最高（另一只练度更高的副本不能被低等级行覆盖）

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
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        try:
            sid = int(r["svtId"])
        except (TypeError, ValueError, KeyError):
            continue
        row = {k: r.get(k) for k in FIELDS}
        old = out.get(str(sid))
        if old:
            times = [t for t in (_int(old.get("createdAt")),
                                 _int(row.get("createdAt"))) if t > 0]
            if times:
                row["createdAt"] = min(times)
            row["treasureDeviceLv1"] = (
                _int(old.get("treasureDeviceLv1"), 1)
                + _int(row.get("treasureDeviceLv1"), 1)
            )
            row["lv"] = max(_int(old.get("lv")), _int(row.get("lv")))
        out[str(sid)] = row
    return out
