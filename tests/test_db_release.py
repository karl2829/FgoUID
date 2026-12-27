# -*- coding: utf-8 -*-
"""DB 发布 manifest / schema / 关键表校验。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import db_release  # noqa: E402

from core.db_version import DB_SCHEMA_VERSION  # noqa: E402


def _create(path: Path, counts: dict[str, int]) -> None:
    import sqlite3

    con = sqlite3.connect(str(path))
    try:
        for table, n in counts.items():
            con.execute(f'CREATE TABLE "{table}" (x INTEGER)')
            con.executemany(f'INSERT INTO "{table}" VALUES (?)', [(i,) for i in range(n)])
        con.commit()
    finally:
        con.close()


def _counts(**kw) -> dict[str, int]:
    return {t: int(kw.get(t, 1)) for t in db_release.CRITICAL_TABLES}


def test_stamp_manifest_validate(tmp_path):
    p = tmp_path / "fgo.db"
    _create(p, _counts())
    db_release.stamp_schema(p)
    m = db_release.make_manifest(p, version="2026-12-27",
                                 wiki_commit="w", fgouid_commit="f")
    assert m["schema_version"] == DB_SCHEMA_VERSION
    assert m["counts"] == _counts()
    db_release.validate_release_db(p, m)


def test_manifest_rejects_bad_schema(tmp_path):
    p = tmp_path / "fgo.db"
    _create(p, _counts())
    db_release.stamp_schema(p)
    m = db_release.make_manifest(p, version="2026-12-27")
    m["schema_version"] = DB_SCHEMA_VERSION + 1
    with pytest.raises(db_release.ReleaseError):
        db_release.validate_release_db(p, m)


def test_compare_counts_rejects_large_drop(tmp_path):
    old = tmp_path / "old.db"
    new = tmp_path / "new.db"
    _create(old, _counts(servant_entities=100))
    _create(new, _counts(servant_entities=50))
    with pytest.raises(db_release.ReleaseError):
        db_release.compare_counts(old, new)
    new.unlink()
    _create(new, _counts(servant_entities=90))
    db_release.compare_counts(old, new)
