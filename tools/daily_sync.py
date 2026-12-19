#!/usr/bin/env python3
"""FGOUID 每日数据同步（默认 20:00，一天一次）。

**直接复用现成脚本，不重复实现**：
  1. `wiki/scripts/sync_all.py`     —— 从者 / 礼装 / 活动 / 道具 / 御主礼装 / 纹章 / 活动奖励
                                        （每个类型内部自己增量：basic 列表 diff、MC 步长探测）
  2. `FGOUID/tools/sync_all.py`     —— 把 wiki 数据落进 `data/fgo.db`（15 步）
  3. 提交两个仓库的数据变更并推到服务器（不重启容器：DB 是每次查询现开）

失败保护：
  * wiki 同步失败 → 不落库
  * 落库前备份 fgo.db；FGOUID 同步失败或数据异常（分母/卡片数骤降）→ 回滚，不部署

用法:
  python3 tools/daily_sync.py [--dry-run] [--no-deploy]
"""
from __future__ import annotations

import argparse
import fcntl
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent          # FGOUID/tools/ → FGOUID
ROOT = PKG.parent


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
DEPS = Path(os.environ.get("FGOUID_DEPS") or _cfg_text("deps")
            or (ROOT / ".deps")).expanduser()
LOCK = Path("/tmp/fgouid_daily_sync.lock")
BACKUP = Path("/tmp/fgo.db.daily.bak")
PY = sys.executable
SSH_KEY = Path.home() / ".ssh" / "id_ed25519_gscore"
SERVER = os.environ.get("FGOUID_SERVER") or _cfg_text("server")


def log(msg: str = "") -> None:
    print(msg, flush=True)


def _env() -> dict:
    env = dict(os.environ)
    # cron 环境没有代理变量，外网请求会挂死；本地代理是这台机器的既定配置
    for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        env.setdefault(k, "http://127.0.0.1:7890")
    env.setdefault("NO_PROXY", "localhost,127.0.0.1,::1")
    env.setdefault("no_proxy", "localhost,127.0.0.1,::1")
    env["FGO_WIKI"] = str(WIKI)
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


def deploy() -> None:
    """提交数据变更并推到服务器。只提交数据文件，不碰代码。"""
    wiki_changed = bool(subprocess.run(
        ["git", "status", "--porcelain", "entities", "data", "references"],
        cwd=str(WIKI), capture_output=True, text=True).stdout.strip())
    if wiki_changed:
        subprocess.run(["git", "add", "entities", "data", "references"], cwd=str(WIKI))
        if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=str(WIKI)).returncode != 0:
            msg = f"data: 每日同步 {time.strftime('%Y-%m-%d')}"
            subprocess.run(["git", "commit", "-q", "-m", msg], cwd=str(WIKI))
            r = subprocess.run(["git", "push", "-q", "origin", "main"], cwd=str(WIKI),
                               capture_output=True, text=True)
            log(f"  · wiki：{'推送成功' if r.returncode == 0 else '推送失败 ' + _tail(r.stderr, 3)}")

    db_changed = bool(subprocess.run(
        ["git", "status", "--porcelain", "data"],
        cwd=str(PKG), capture_output=True, text=True).stdout.strip())
    if db_changed:
        subprocess.run(["git", "add", "data"], cwd=str(PKG))
        if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=str(PKG)).returncode != 0:
            msg = f"data: 每日同步 {time.strftime('%Y-%m-%d')}"
            subprocess.run(["git", "commit", "-q", "-m", msg], cwd=str(PKG))
            for remote in ("origin", "server"):
                r = subprocess.run(["git", "push", "-q", remote, "master"], cwd=str(PKG),
                                   capture_output=True, text=True)
                log(f"  · fgo.db push {remote}：{'ok' if r.returncode == 0 else '失败 ' + _tail(r.stderr, 3)}")
            # 服务器取代码（DB 每查询现开，不需要重启容器）
            if not SERVER:
                log("  · 未配置部署主机（FGOUID_SERVER 或 ~/.config/fgouid/server），跳过服务器更新")
            else:
                cmd = (f"cd /opt/ng-data/gscore/plugins/FGOUID && "
                       f"git fetch /opt/ng-data/repos/FGOUID.git master -q && "
                       f"git reset --hard FETCH_HEAD -q && git log --oneline -1")
                r = subprocess.run(["ssh", "-i", str(SSH_KEY), "-o", "BatchMode=yes",
                                    "-o", "ConnectTimeout=15", SERVER, cmd],
                                   capture_output=True, text=True, timeout=120)
                log(f"  · 服务器：{'已更新 ' + _tail(r.stdout, 1) if r.returncode == 0 else '更新失败 ' + _tail(r.stderr, 3)}")
    if not wiki_changed and not db_changed:
        log("  · 没有数据变更")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只跑 wiki 增量并报告，不落库不部署")
    ap.add_argument("--no-deploy", action="store_true", help="落库但不提交/推送")
    ap.add_argument("--force-db", action="store_true", help="wiki 无变更也强制重建数据库")
    a = ap.parse_args()

    lockf = open(LOCK, "w")
    try:
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("另一个每日同步在跑，跳过")
        return 0

    log(f"== FGOUID 每日同步 {time.strftime('%Y-%m-%d %H:%M:%S')} ==")
    if not WIKI.is_dir():
        log(f"❌ wiki 不存在：{WIKI}")
        return 1

    log("① wiki 同步（增量）…")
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

    log("①.5 官网公告清洗（活动/卡池，保留一年）…")
    rc2, out2 = _run([PY, str(PKG / "tools" / "export_official.py")], PKG, timeout=1800)
    log(_tail(out2, 6))
    if rc2 != 0:
        log("⚠ 官网公告清洗失败，沿用上一版 official_announcements.json")

    # 只看实体（MD）与官网公告数据：每日同步脚本会刷新 data/*_sync_state.json 的时间戳，
    # 那不是新数据，不能因此触发整库重建
    wiki_changed = bool(subprocess.run(
        ["git", "status", "--porcelain", "entities", "data/official_announcements.json", "references"],
        cwd=str(WIKI), capture_output=True, text=True).stdout.strip())
    if a.dry_run:
        log(f"(dry-run) wiki 是否有变更：{wiki_changed}")
        return 0
    if not wiki_changed and not a.force_db:
        log("没有新增数据，跳过落库（--force-db 可强制重建）")
        return 0

    log("② 备份数据库")
    shutil.copy2(DB, BACKUP)

    log("③ 落库（FGOUID sync_all）…")
    rc, out = _run([PY, str(PKG / "tools" / "sync_all.py")], PKG, timeout=3600)
    log(_tail(out, 16))
    ok, why = _sanity()
    if rc != 0 or not ok:
        log(f"❌ 落库失败/数据异常（exit {rc}，{why}），回滚数据库")
        shutil.copy2(BACKUP, DB)
        return 1
    log(f"  · 校验通过：{why}")

    if a.no_deploy:
        log("完成（--no-deploy）")
        return 0

    log("④ 提交与部署")
    deploy()
    log("完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
