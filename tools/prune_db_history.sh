#!/usr/bin/env bash
# 压缩 data/fgo.db 的历史版本：只保留最近 N 版，其余从历史里剔除并 gc。
#
#   bash tools/prune_db_history.sh          # 默认保留 3 版，先 dry-run 报告
#   bash tools/prune_db_history.sh --apply  # 真的执行（会改写历史，需要 force push）
#   bash tools/prune_db_history.sh --apply 5
#
# ⚠️ 执行后必须：
#     git push -f origin master && git push -f server master
#     服务器：cd /opt/ng-data/gscore/plugins/FGOUID && git fetch origin && git reset --hard origin/master
set -euo pipefail

KEEP=3
APPLY=0
for a in "$@"; do
  case "$a" in
    --apply) APPLY=1 ;;
    [0-9]*) KEEP="$a" ;;
  esac
done

cd "$(dirname "${BASH_SOURCE[0]}")/.."

mapfile -t COMMITS < <(git log --format=%H -- data/fgo.db)
TOTAL=${#COMMITS[@]}
echo "data/fgo.db 历史版本数：$TOTAL，保留最近 $KEEP 版"

if [ "$TOTAL" -le "$KEEP" ]; then
  echo "已经不超过 $KEEP 版，无需处理。"
  exit 0
fi

OLD=$((TOTAL - KEEP))
echo "将被剔除：$OLD 个更早的版本"
echo "当前仓库体积：$(du -sh .git | cut -f1)"

if [ "$APPLY" = "0" ]; then
  echo
  echo "（dry-run）加 --apply 才会真正执行。执行前会自动打一份 bundle 到 /tmp。"
  exit 0
fi

BUNDLE="/tmp/FGOUID-dbprune-$(date +%s).bundle"
echo "== 1. 备份整个仓库到 $BUNDLE =="
git bundle create "$BUNDLE" --all >/dev/null
echo "   $(du -h "$BUNDLE" | cut -f1)"

echo "== 2. 导出最近 $KEEP 版数据库 =="
TMPD="$(mktemp -d)"
for ((i = 0; i < KEEP; i++)); do
  git show "${COMMITS[$i]}:data/fgo.db" > "$TMPD/v$i.db"
  echo "   v$((i + 1)) ← ${COMMITS[$i]:0:8} ($(stat -c%s "$TMPD/v$i.db") bytes)"
done

echo "== 3. 从历史里剔除 data/fgo.db =="
FILTER_BRANCH_SQUELCH_WARNING=1 git filter-branch -f --index-filter \
  'git rm --cached --ignore-unmatch -q data/fgo.db' --prune-empty -- --all >/dev/null
rm -rf .git/refs/original

echo "== 4. 重新提交最近 $KEEP 版 =="
for ((i = KEEP - 1; i >= 0; i--)); do
  cp "$TMPD/v$i.db" data/fgo.db
  git add data/fgo.db
  git commit -q -m "data(db): 快照 $((KEEP - i))/$KEEP —— 历史压缩保留版"
done
rm -rf "$TMPD"

echo "== 5. gc =="
git reflog expire --expire=now --all
git gc --prune=now --quiet
echo "   现在仓库体积：$(du -sh .git | cut -f1)"

cat <<EOF

完成。接下来需要：
  git push -f origin master
  git push -f server master
  ssh 服务器：cd /opt/ng-data/gscore/plugins/FGOUID && git fetch origin && git reset --hard origin/master
备份：$BUNDLE
EOF
