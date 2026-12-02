#!/usr/bin/env bash
# 礼装数据一条龙更新：拉 Atlas 导出 → fgo-wiki 重新生成 → 刷新 fgo.db
#
#   bash tools/update_ce.sh          # 全量（拉 + 生成 + 入库）
#   bash tools/update_ce.sh --check  # 只看差多少张，不动任何文件
#
# 注意：wiki 的 generate_ce.py 默认有 30 天缓存保护，这里固定用 --force。
set -euo pipefail

WIKI="${FGO_WIKI:-/home/mila/fgo-wiki}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PYTHON:-python3}"
CHECK=0
[ "${1:-}" = "--check" ] && CHECK=1

say() { printf '\033[1;36m%s\033[0m\n' "$*"; }
die() { printf '\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }

[ -d "$WIKI" ] || die "找不到 wiki 仓库：$WIKI（可用 FGO_WIKI=... 指定）"

# wiki 目录如果不是当前用户所有，用 sudo -u <owner> 跑
OWNER="$(stat -c '%U' "$WIKI")"
run_wiki() {
  if [ "$OWNER" = "$(id -un)" ]; then
    ( cd "$WIKI" && "$@" )
  else
    sudo -u "$OWNER" env HOME="$(dirname "$WIKI")" bash -lc "cd $(printf %q "$WIKI") && $(printf '%q ' "$@")"
  fi
}

say "== 1. 拉取 Atlas 礼装导出 =="
$PY - <<'PY'
import json, urllib.request
for srv in ("CN", "JP"):
    url = f"https://api.atlasacademy.io/export/{srv}/nice_equip.json"
    req = urllib.request.Request(url, headers={"User-Agent": "FGOUID/updater"})
    data = urllib.request.urlopen(req, timeout=180).read()
    open(f"/tmp/{srv.lower()}_nice_equip.json", "wb").write(data)
    n = len(json.loads(data))
    print(f"  {srv}: {n} 张")
PY

if [ "$CHECK" = "1" ]; then
  say "== 2. 对比本地 wiki 与线上差集（只读）=="
  $PY - <<PY
import json, os
wiki = "$WIKI"
cn = [e for e in json.load(open("/tmp/cn_nice_equip.json")) if int(e.get("rarity") or 0) >= 3]
jp = [e for e in json.load(open("/tmp/jp_nice_equip.json")) if int(e.get("rarity") or 0) >= 3]
cn_ids = {e["id"] for e in cn}
# 和 generate_ce.py 一致：CN 取 ≥3★，JP 只补 CN 没有的
want = {"CN": cn_ids, "JP": {e["id"] for e in jp} - cn_ids}
for srv in ("CN", "JP"):
    d = os.path.join(wiki, "raw", "craft-essences", srv)
    local = {int(f[:-5]) for f in os.listdir(d) if f.endswith(".json")}
    add = want[srv] - local
    print(f"  {srv}: 应存 {len(want[srv])} / 本地 {len(local)} / 待新增 {len(add)}")
PY
  exit 0
fi

say "== 2. fgo-wiki 重新生成礼装数据 =="
run_wiki "$PY" scripts/generate_ce.py --force

say "== 3. 刷新 fgo.db =="
$PY "$ROOT/tools/sync_ce.py"

say "== 4. 结果 =="
$PY - <<PY
import sqlite3
con = sqlite3.connect("$ROOT/data/fgo.db")
for region, n in con.execute("SELECT region, COUNT(*) FROM craft_essences GROUP BY region"):
    print(f"  {region}: {n}")
print("  合计:", con.execute("SELECT COUNT(*) FROM craft_essences").fetchone()[0])
PY
say "完成。别忘了 git add data/fgo.db 并提交。"
