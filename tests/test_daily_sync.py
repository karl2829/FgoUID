# -*- coding: utf-8 -*-
"""daily_sync 失败补偿：失败标记、补跑次数、恢复清理与手工模式隔离。"""
from __future__ import annotations

import json

from tools import daily_sync as ds


def _setup(monkeypatch, tmp_path):
    failed = tmp_path / "daily_sync_failed.json"
    alert_log = tmp_path / "daily_sync_alerts.log"
    alerts: list[str] = []
    monkeypatch.setattr(ds, "FAILED", failed)
    monkeypatch.setattr(ds, "ALERT_LOG", alert_log)
    monkeypatch.setattr(ds, "_alert", lambda msg: alerts.append(msg))
    monkeypatch.setattr(ds, "_today_str", lambda: "2026-12-28")
    monkeypatch.setattr(ds, "_retry_catchup_needed", lambda: False)
    return failed, alerts


def _marker(attempts: int, day: str = "2026-12-28") -> str:
    return json.dumps({"date": day, "failed_at": f"{day}T20:00:00+08:00",
                       "attempts": attempts, "max_attempts": ds.MAX_ATTEMPTS,
                       "exit_code": 1})


def test_failure_writes_marker_and_first_alert(monkeypatch, tmp_path):
    failed, alerts = _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(ds, "_sync_once", lambda a: 1)
    assert ds.main([]) == 1
    marker = json.loads(failed.read_text(encoding="utf-8"))
    assert marker["attempts"] == 1 and marker["date"] == "2026-12-28"
    assert marker["max_attempts"] == ds.MAX_ATTEMPTS
    assert len(alerts) == 1 and "失败" in alerts[0]
    assert "21:00" in alerts[0]


def test_retry_without_marker_does_nothing(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path)
    called = []
    monkeypatch.setattr(ds, "_sync_once", lambda a: called.append(a) or 0)
    assert ds.main(["--retry-if-failed"]) == 0
    assert called == []


def test_retry_failure_increments_until_exhausted(monkeypatch, tmp_path):
    failed, alerts = _setup(monkeypatch, tmp_path)
    failed.write_text(_marker(4), encoding="utf-8")
    monkeypatch.setattr(ds, "_sync_once", lambda a: 1)
    assert ds.main(["--retry-if-failed"]) == 1
    marker = json.loads(failed.read_text(encoding="utf-8"))
    assert marker["attempts"] == ds.MAX_ATTEMPTS
    assert any("连续失败" in x for x in alerts)

    called = []
    monkeypatch.setattr(ds, "_sync_once", lambda a: called.append(a) or 0)
    assert ds.main(["--retry-if-failed"]) == 0
    assert called == []          # 达到上限后不再补跑
    assert failed.is_file()


def test_retry_success_clears_marker_and_alerts_recovery(monkeypatch, tmp_path):
    failed, alerts = _setup(monkeypatch, tmp_path)
    failed.write_text(_marker(2), encoding="utf-8")
    monkeypatch.setattr(ds, "_sync_once", lambda a: 0)
    assert ds.main(["--retry-if-failed"]) == 0
    assert not failed.exists()
    assert any("已恢复" in x for x in alerts)


def test_stale_marker_is_not_retried(monkeypatch, tmp_path):
    failed, alerts = _setup(monkeypatch, tmp_path)
    failed.write_text(_marker(1, day="2026-12-27"), encoding="utf-8")
    called = []
    monkeypatch.setattr(ds, "_sync_once", lambda a: called.append(a) or 0)
    assert ds.main(["--retry-if-failed"]) == 0
    assert called == []
    assert failed.is_file() and alerts == []


def test_manual_modes_do_not_write_marker(monkeypatch, tmp_path):
    failed, alerts = _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(ds, "_sync_once", lambda a: 1)
    for flag in ("--dry-run", "--no-deploy", "--force-db"):
        assert ds.main([flag]) == 1
        assert not failed.exists()
    assert alerts == []


def test_lock_skipped_does_not_clear_or_count(monkeypatch, tmp_path):
    failed, alerts = _setup(monkeypatch, tmp_path)
    failed.write_text(_marker(1), encoding="utf-8")
    monkeypatch.setattr(ds, "_sync_once", lambda a: ds.LOCK_SKIPPED)
    assert ds.main(["--retry-if-failed"]) == 0
    marker = json.loads(failed.read_text(encoding="utf-8"))
    assert marker["attempts"] == 1 and alerts == []


def test_alert_appends_local_log(monkeypatch, tmp_path):
    alert_log = tmp_path / "alerts.log"
    monkeypatch.setattr(ds, "ALERT_LOG", alert_log)
    monkeypatch.setattr(ds, "_alert_webhook_url", lambda: "")
    ds._alert("测试失败")
    text = alert_log.read_text(encoding="utf-8")
    assert "测试失败" in text


def test_retry_catchup_runs_without_failure_marker(monkeypatch, tmp_path):
    """无当天失败标记但 wiki 有新发布提交时，补跑 cron 也要构建。"""
    _setup(monkeypatch, tmp_path)
    monkeypatch.setattr(ds, "_retry_catchup_needed", lambda: True)
    called = []
    monkeypatch.setattr(ds, "_sync_once", lambda a: called.append(a) or 0)
    assert ds.main(["--retry-if-failed"]) == 0
    assert len(called) == 1


def test_wiki_ready_requires_main_clean_and_pushed(monkeypatch, tmp_path):
    from types import SimpleNamespace

    monkeypatch.setattr(ds, "WIKI", tmp_path)

    def git_reply(branch="main", dirty="", head="abc123", remote="abc123"):
        replies = {
            "rev-parse --abbrev-ref HEAD": branch,
            "status --porcelain -- entities data references": dirty,
            "rev-parse HEAD": head,
            "rev-parse origin/main": remote,
        }

        def fake(args, cwd):
            out = replies.get(" ".join(args), "")
            return SimpleNamespace(stdout=out, stderr="", returncode=0)
        return fake

    monkeypatch.setattr(ds, "_git", git_reply())
    assert ds._wiki_ready()[0] is True
    monkeypatch.setattr(ds, "_git", git_reply(dirty=" M data/x"))
    assert ds._wiki_ready()[0] is False
    monkeypatch.setattr(ds, "_git", git_reply(head="abc123", remote="def456"))
    assert ds._wiki_ready()[0] is False
    monkeypatch.setattr(ds, "_git", git_reply(branch="feature"))
    assert ds._wiki_ready()[0] is False


def test_wiki_state_roundtrip(monkeypatch, tmp_path):
    monkeypatch.setattr(ds, "WIKI_STATE", tmp_path / "last_wiki_commit")
    assert ds._read_wiki_state() == ""
    ds._write_wiki_state("deadbeef")
    assert ds._read_wiki_state() == "deadbeef"
