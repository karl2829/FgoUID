#!/usr/bin/env python3
"""FGOUID 每日数据同步（默认 20:00，一天一次）。

流程：
  1. fgo-wiki 增量同步 → 生成 data/*.json / entities；
  2. FGOUID 从 wiki 重建 `data/fgo.db`（仓库里的 data/fgo.db 只是冻结 bootstrap，
     跑完会恢复，不会提交到 master）；
  3. 完整门禁：SQLite integrity、关键表数量对比、schema、测试、文档、敏感检查；
  4. 发布 DB 产物：GitHub Release（manifest.json + fgo.db），并更新服务器
     GsCore 数据目录下的运行时 DB（校验后原子替换，保留上一版）；
  5. FGOUID master 不接收每日 DB 提交。

失败保护：
  * wiki 同步失败 → 不落库；60 秒后整轮重试一次，单步内部也会重试
  * 落库前备份 DB；落库/门禁/发布失败 → 恢复本地 bootstrap DB，不发布
  * 服务器代码 schema 不兼容 → 不发布 DB 产物，等插件代码先部署

失败补偿（定时任务）：
  * 标准 20:00 运行失败（exit != 0）会写失败标记
    `~/.config/fgouid/daily_sync_failed.json`，并追加告警到
    `~/fgo/logs/daily_sync_alerts.log`（可配通用 webhook，见 MAINTENANCE §2.1.3）；
  * cron 在 20:30 / 21:00 / 21:30 / 22:00 运行 `--retry-if-failed`，
    仅当当天存在失败标记才补跑一轮；最多 5 次（首次 + 4 次补跑）；
  * 成功（或补跑成功）清除标记并记录恢复；失败达到上限后停止自动补跑并告警；
  * `--dry-run` / `--no-deploy` / `--force-db` 等手工模式不写失败标记，不触发自动补跑。

用法:
  python3 tools/daily_sync.py [--dry-run] [--no-deploy] [--force-db]
  python3 tools/daily_sync.py --retry-if-failed   # 仅供 cron 补跑使用
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent          # FGOUID/tools/ → FGOUID
ROOT = PKG.parent
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import db_release  # noqa: E402


def _cfg_text(name: str) -> str:
    """读 ~/.config/fgouid/<name> 单行配置；不进仓库。"""
    p = Path.home() / ".config" / "fgouid" / name
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                return line
    except OSError:
        pass
    return ""


WIKI = Path(os.environ.get("FGO_WIKI") or _cfg_text("wiki")
            or (Path.home() / "fgo-wiki")).expanduser()
DB = PKG / "data" / "fgo.db"
META = PKG / "data" / "meta.json"
DEPS = Path(os.environ.get("FGOUID_DEPS") or _cfg_text("deps")
            or (ROOT / ".deps")).expanduser()
LOCK = Path("/tmp/fgouid_daily_sync.lock")
BACKUP = Path("/tmp/fgo.db.daily.bak")
META_BACKUP = Path("/tmp/fgo_meta.daily.bak")
BUILD_KEEP = Path("/tmp/fgo.db.daily.build")
PENDING = Path.home() / ".config" / "fgouid" / "db_publish_pending"
FAILED = Path.home() / ".config" / "fgouid" / "daily_sync_failed.json"
ALERT_LOG = ROOT / "logs" / "daily_sync_alerts.log"
MAX_ATTEMPTS = 5
LOCK_SKIPPED = -1
_CST = timezone(timedelta(hours=8))
PY = sys.executable
SSH_KEY = Path.home() / ".ssh" / "id_ed25519_gscore"
SERVER = os.environ.get("FGOUID_SERVER") or _cfg_text("server")
CONTAINER = os.environ.get("FGOUID_CONTAINER") or _cfg_text("container") or "ng-gscore"
KEEP_RELEASES = int(os.environ.get("FGOUID_DB_KEEP_RELEASES") or _cfg_text("db_keep_releases") or "7")


def log(msg: str = "") -> None:
    print(msg, flush=True)


def _today_str() -> str:
    return datetime.now(_CST).date().isoformat()


def _read_failure() -> dict:
    try:
        data = json.loads(FAILED.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _write_failure(marker: dict) -> None:
    try:
        FAILED.parent.mkdir(parents=True, exist_ok=True)
        tmp = FAILED.with_suffix(FAILED.suffix + ".tmp")
        tmp.write_text(json.dumps(marker, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, FAILED)
    except OSError as e:
        log(f"⚠ 写失败标记失败：{e}")


def _clear_failure() -> None:
    try:
        FAILED.unlink(missing_ok=True)
    except OSError as e:
        log(f"⚠ 清理失败标记失败：{e}")


def _alert_webhook_url() -> str:
    url = os.environ.get("FGOUID_ALERT_WEBHOOK", "").strip()
    if url:
        return url
    return _cfg_text("alert_webhook")


def _alert(message: str) -> None:
    """本地告警日志 + 可选通用 webhook（POST JSON {"text": ...}），失败不影响同步。"""
    stamp = datetime.now(_CST).strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{stamp}] {message}"
    log(line)
    try:
        ALERT_LOG.parent.mkdir(parents=True, exist_ok=True)
        with ALERT_LOG.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    url = _alert_webhook_url()
    if not url:
        return
    try:
        payload = json.dumps({"text": message, "source": "FGOUID-daily-sync",
                              "date": _today_str()}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url, data=payload, method="POST",
            headers={"Content-Type": "application/json",
                     "User-Agent": "FGOUID-daily-sync/1.0"})
        with urllib.request.urlopen(req, timeout=10):
            pass
    except Exception as e:  # noqa: BLE001
        log(f"⚠ 告警 webhook 发送失败：{type(e).__name__}: {e}")


def _env() -> dict:
    env = dict(os.environ)
    # cron 环境没有代理变量，外网请求会挂死；本地代理是这台机器的既定配置
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        env.setdefault(k, "http://127.0.0.1:7890")
    env.setdefault("NO_PROXY", "localhost,127.0.0.1,::1")
    env.setdefault("no_proxy", "localhost,127.0.0.1,::1")
    env["FGO_WIKI"] = str(WIKI)
    env.setdefault("FGO_SYNC_ATTEMPTS", "5")
    env["PY"] = sys.executable
    env["PYTHONPATH"] = f"{DEPS}:{env.get('PYTHONPATH', '')}".rstrip(":")
    return env


def _tail(text: str, n: int = 8) -> str:
    lines = (text or "").strip().splitlines()
    return "\n".join(lines[-n:])


def _run(cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str]:
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                           timeout=timeout, env=_env())
    except subprocess.TimeoutExpired:
        return 124, "timeout"
    out = (p.stdout or "") + (p.stderr or "")
    return p.returncode, out


def _git(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(cwd),
                          capture_output=True, text=True)


def _count(sql: str) -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        return int(con.execute(sql).fetchone()[0])
    finally:
        con.close()


def _sanity() -> tuple[bool, str]:
    """落库后的最低限度校验，防止半截数据被部署。"""
    try:
        total = _count("SELECT COUNT(*) FROM servant_entities WHERE cn_released=1")
        five = _count("SELECT COUNT(*) FROM servant_entities WHERE cn_released=1 AND rarity=5"
                      " AND (gacha IS NULL OR gacha NOT IN ('不可获得','enemyCollectionDetail'))")
        cards = _count("SELECT COUNT(*) FROM servant_card_entities WHERE current_data IS NOT NULL")
        off_e = _count("SELECT COUNT(*) FROM official_events")
        off_g = _count("SELECT COUNT(*) FROM official_gacha")
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        try:
            import json as _json
            import zlib as _zlib

            row = con.execute("SELECT current_data AS data FROM servant_card_entities WHERE id='800100'").fetchone()
            forms = len((_json.loads(_zlib.decompress(row[0])).get("forms") or [])) if row else 0
        finally:
            con.close()
    except Exception as e:  # noqa: BLE001
        return False, f"校验查询失败：{e}"
    if total < 400 or five < 150 or cards < 400:
        return False, f"数量异常 CN={total} 五星={five} 卡片={cards}"
    if forms != 3:
        return False, f"玛修手工卡被破坏（forms={forms}，应为 3）"
    if off_e < 1 or off_g < 1:
        return False, f"官网公告数据为空（events={off_e} gacha={off_g}）"
    return True, (f"CN 从者 {total} / 五星 {five} / 卡片 {cards} / 玛修 forms {forms}"
                  f" / 官网活动 {off_e} / 卡池 {off_g}")


def _repo_clean_master() -> tuple[bool, str]:
    branch = _git(["rev-parse", "--abbrev-ref", "HEAD"], PKG).stdout.strip()
    if branch != "master":
        return False, f"FGOUID 当前分支是 {branch or '?'}，不是 master"
    status = _git(["status", "--porcelain"], PKG).stdout.strip()
    if status:
        return False, "FGOUID 工作区不干净，拒绝自动发布"
    head = _git(["rev-parse", "HEAD"], PKG).stdout.strip()
    remote = _git(["ls-remote", "origin", "refs/heads/master"], PKG)
    if remote.returncode != 0:
        return False, f"无法读取 origin/master：{_tail(remote.stderr, 2)}"
    remote_head = ((remote.stdout or "").split() or [""])[0]
    if remote_head and head and remote_head != head:
        return False, "FGOUID HEAD 与 origin/master 不一致；先推送代码再发布数据"
    return True, head


def _wiki_has_changes() -> bool:
    status = _git(["status", "--porcelain", "entities", "data", "references"],
                  WIKI).stdout.strip()
    if status:
        return True
    # 覆盖上次 push 失败留下的本地提交：origin/main..HEAD
    ahead = _git(["rev-list", "--count", "origin/main..HEAD"], WIKI).stdout.strip()
    return bool(ahead and ahead.isdigit() and int(ahead) > 0)


def _deploy_wiki() -> bool:
    """提交并推送 wiki 数据；失败返回 False（不发布 DB）。"""
    if not _wiki_has_changes():
        return True
    _git(["add", "entities", "data", "references"], WIKI)
    if _git(["diff", "--cached", "--quiet"], WIKI).returncode != 0:
        msg = f"data: 每日同步 {time.strftime('%Y-%m-%d')}"
        _git(["commit", "-q", "-m", msg], WIKI)
    r = _git(["push", "-q", "origin", "main"], WIKI)
    if r.returncode != 0:
        log(f"  · wiki：推送失败 {_tail(r.stderr, 3)}")
        return False
    log("  · wiki：推送成功")
    return True


def _git_commit(cwd: Path) -> str:
    return _git(["rev-parse", "HEAD"], cwd).stdout.strip()


def _run_gates() -> bool:
    log("④ 门禁：测试 / 文档 / 敏感 / DB 校验…")
    rc, out = _run(["bash", str(PKG / "tools" / "test.sh"), "-q"], PKG, timeout=1800)
    if rc != 0:
        log(f"❌ 测试失败（exit {rc}）\n{_tail(out, 30)}")
        return False
    log("  · tests 通过")
    rc, out = _run([PY, str(PKG / "tools" / "check_docs.py"), "--strict"], PKG, timeout=120)
    if rc != 0:
        log(f"❌ 文档检查失败\n{_tail(out, 20)}")
        return False
    log("  · docs 通过")
    try:
        db_release.check_integrity(DB)
        db_release.compare_counts(BACKUP, DB)
    except Exception as e:  # noqa: BLE001
        log(f"❌ DB 校验失败：{e}")
        return False
    log("  · DB integrity / 关键表数量通过")
    return True


def _parse_args(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只跑 wiki 增量并报告，不落库不部署")
    ap.add_argument("--no-deploy", action="store_true", help="落库并跑门禁，但不发布产物/不改线上")
    ap.add_argument("--force-db", action="store_true", help="wiki 无变更也强制重建数据库")
    ap.add_argument("--retry-if-failed", action="store_true",
                    help="仅当当天存在失败标记时补跑一轮（cron 失败补偿）")
    return ap.parse_args(argv)


def _sync_once(a) -> int:
    lockf = open(LOCK, "w")
    try:
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("另一个每日同步在跑，跳过")
        return LOCK_SKIPPED

    log(f"== FGOUID 每日同步 {time.strftime('%Y-%m-%d %H:%M:%S')} ==")
    if not WIKI.is_dir():
        log(f"❌ wiki 不存在：{WIKI}")
        return 1
    ok_repo, repo_msg = _repo_clean_master()
    if not ok_repo:
        log(f"❌ {repo_msg}")
        return 1
    log(f"  · FGOUID master 干净：{repo_msg[:10]}")

    log("① wiki 同步（增量；含官网公告清洗）…")
    rc, out = _run([PY, str(WIKI / "scripts" / "sync_all.py")], WIKI, timeout=3600)
    if rc != 0:
        log(f"⚠ wiki 同步失败（exit {rc}），60 秒后重试一次…")
        log(_tail(out, 20))
        time.sleep(60)
        rc, out = _run([PY, str(WIKI / "scripts" / "sync_all.py")], WIKI, timeout=3600)
    log(_tail(out, 80 if rc != 0 else 12))
    if rc != 0:
        try:
            lp = ROOT / "logs" / "wiki_sync_last.log"
            lp.parent.mkdir(parents=True, exist_ok=True)
            lp.write_text(out or "", encoding="utf-8")
            log(f"（完整 wiki 同步输出：{lp}）")
        except OSError:
            pass
        log(f"❌ wiki 同步失败（exit {rc}），本轮不落库")
        return 1

    wiki_changed = _wiki_has_changes()
    pending = PENDING.is_file()
    if a.dry_run:
        log(f"(dry-run) wiki 是否有变更：{wiki_changed}；上次发布待重试：{pending}")
        return 0
    if not wiki_changed and not a.force_db and not pending:
        log("没有新增数据，跳过落库（--force-db 可强制重建）")
        return 0
    if pending:
        log("  · 检测到上次 DB 发布未完成，本轮强制重试")

    log("② 备份 bootstrap 数据库")
    shutil.copy2(DB, BACKUP)
    if META.is_file():
        shutil.copy2(META, META_BACKUP)
    built = False
    keep_ok = False
    try:
        log("③ 落库（FGOUID sync_all）…")
        rc, out = _run([PY, str(PKG / "tools" / "sync_all.py")], PKG, timeout=3600)
        log(_tail(out, 16))
        built = True
        ok, why = _sanity()
        if rc != 0 or not ok:
            log(f"❌ 落库失败/数据异常（exit {rc}，{why}），回滚数据库")
            return 1
        log(f"  · 基础校验通过：{why}")

        if not _run_gates():
            log("❌ 门禁未通过，不发布")
            return 1

        if a.no_deploy:
            shutil.copy2(DB, BUILD_KEEP)
            log(f"完成（--no-deploy）；构建出的 DB 保留在 {BUILD_KEEP}")
            keep_ok = True
            return 0

        log("⑤ 发布 DB 产物与运行时 DB…")
        if not _deploy_wiki():
            log("❌ wiki 推送失败，停止发布 DB")
            return 1
        try:
            PENDING.parent.mkdir(parents=True, exist_ok=True)
            PENDING.write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
        except OSError:
            pass
        db_release.stamp_schema(DB)
        version = time.strftime("%Y%m%d")
        manifest = db_release.make_manifest(
            DB, version=version, wiki_commit=_git_commit(WIKI),
            fgouid_commit=_git_commit(PKG))
        log(f"  · manifest：db={version} schema={manifest['schema_version']} "
            f"size={manifest['size']} sha256={manifest['sha256'][:12]}…")

        if SERVER:
            try:
                db_release.check_server_schema(SERVER, int(manifest["schema_version"]),
                                               container=CONTAINER)
            except Exception as e:  # noqa: BLE001
                log(f"❌ 线上代码与 DB schema 不兼容：{e}")
                return 1

        rel = db_release.publish_release(DB, manifest, keep=KEEP_RELEASES)
        log(f"  · GitHub Release：{rel['tag']} 已发布")

        if SERVER:
            db_release.server_update_db(SERVER, DB, manifest, container=CONTAINER)
            log("  · 服务器运行时 DB 已校验并原子替换")
        else:
            log("  · 未配置部署主机，跳过服务器运行时 DB 更新")

        shutil.copy2(DB, BUILD_KEEP)
        try:
            PENDING.unlink(missing_ok=True)
        except OSError:
            pass
        log("完成")
        keep_ok = True
        return 0
    except Exception as e:  # noqa: BLE001
        log(f"❌ 发布失败：{e}")
        return 1
    finally:
        if built:
            try:
                if not keep_ok:
                    shutil.copy2(DB, BUILD_KEEP)
                shutil.copy2(BACKUP, DB)
                if META_BACKUP.is_file():
                    shutil.copy2(META_BACKUP, META)
                log("  · 已恢复仓库中的冻结 bootstrap DB / meta.json")
            except Exception as e:  # noqa: BLE001
                log(f"⚠ 恢复 bootstrap DB 失败：{e}")


def main(argv=None) -> int:
    a = _parse_args(argv)
    manual = a.dry_run or a.no_deploy or a.force_db
    tracked = a.retry_if_failed or not manual
    prior_attempts = 0

    if a.retry_if_failed:
        marker = _read_failure()
        if not marker or str(marker.get("date") or "") != _today_str():
            return 0
        prior_attempts = int(marker.get("attempts") or 0)
        if prior_attempts < 1 or prior_attempts >= MAX_ATTEMPTS:
            return 0
        log(f"（失败补偿重试第 {prior_attempts} 次后，再次执行；上次失败："
            f"{marker.get('failed_at', '?')}）")

    rc = _sync_once(a)
    if rc == LOCK_SKIPPED:
        return 0

    if not tracked:
        return rc

    if rc == 0:
        old = _read_failure()
        _clear_failure()
        if old:
            _alert(f"FGOUID 每日数据同步已恢复（上次失败：{old.get('failed_at', '?')}）")
        return 0

    attempts = (prior_attempts + 1) if a.retry_if_failed else 1
    marker = {
        "date": _today_str(),
        "failed_at": datetime.now(_CST).isoformat(timespec="seconds"),
        "attempts": attempts,
        "max_attempts": MAX_ATTEMPTS,
        "exit_code": int(rc),
    }
    _write_failure(marker)
    if attempts == 1:
        _alert(f"FGOUID 每日数据同步失败（exit {rc}，第 1/{MAX_ATTEMPTS} 次）；"
               "将在 20:30 / 21:00 / 21:30 / 22:00 自动补跑，详见 logs/daily_sync.log")
    elif attempts >= MAX_ATTEMPTS:
        _alert(f"FGOUID 每日数据同步连续失败 {attempts} 次（exit {rc}），自动补跑已停止；"
               "需要人工处理，详见 logs/daily_sync.log")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
