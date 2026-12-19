#!/usr/bin/env bash
# 一键部署：推远端 → 服务器 reset → 清渲染缓存 → 等同步 → 重启 → 校验导入
#
# 用法：
#   bash tools/deploy.sh              # 完整部署（会重启容器）
#   bash tools/deploy.sh --no-restart # 只更新代码+清缓存，不重启（纯文档/模板改动可先用）
#   bash tools/deploy.sh --dry-run    # 只打印将要执行的步骤
#
# 重启纪律：日志里有「同步进度 x/y」且 x<y 时**等它跑完**再重启，
# 否则会打断用户登录同步（用户会以为登录失败）。脚本会自动等待。
set -euo pipefail

SERVER="${FGOUID_SERVER:-${SERVER:-}}"
if [ -z "$SERVER" ] && [ -f "$HOME/.config/fgouid/server" ]; then
  SERVER="$(head -n 1 "$HOME/.config/fgouid/server" | tr -d '\r\n')"
fi
if [ -z "$SERVER" ]; then
  echo "未配置部署主机：设置 FGOUID_SERVER 或写入 ~/.config/fgouid/server" >&2
  exit 2
fi
KEY="${KEY:-$HOME/.ssh/id_ed25519_gscore}"
CONTAINER="${CONTAINER:-ng-gscore}"
PLUGIN_DIR="${PLUGIN_DIR:-/opt/ng-data/gscore/plugins/FGOUID}"
BARE_REPO="${BARE_REPO:-/opt/ng-data/repos/FGOUID.git}"
WAIT_MAX="${WAIT_MAX:-600}"      # 等同步最多 600 秒

RESTART=1; DRY=0
for a in "$@"; do
  case "$a" in
    --no-restart) RESTART=0 ;;
    --dry-run) DRY=1 ;;
    *) echo "未知参数: $a" >&2; exit 2 ;;
  esac
done

SSH=(ssh -i "$KEY" -o BatchMode=yes -o ConnectTimeout=15 "$SERVER")
run() {  # run "<说明>" <命令>
  echo "· $1"
  if [ "$DRY" = "1" ]; then echo "  (dry-run) $2"; return 0; fi
  "${SSH[@]}" "$2"
}

cd "$(dirname "$0")/.."

# ① 推两个远端（有本地提交才推）
echo "· 检查本地与远端"
for remote in origin server; do
  if git rev-parse --verify -q "$remote/master" >/dev/null 2>&1; then
    if [ -n "$(git log --oneline "$remote/master..HEAD" 2>/dev/null)" ]; then
      echo "  push $remote"
      [ "$DRY" = "1" ] || git push -q "$remote" master
    else
      echo "  $remote 已是最新"
    fi
  fi
done

# ② 服务器取代码
run "服务器 reset 到最新" "cd $PLUGIN_DIR && git fetch $BARE_REPO master -q && git reset --hard FETCH_HEAD -q && git log --oneline -1"

# ③ 清渲染缓存（改模板/样式必做）
run "清渲染缓存" "docker exec $CONTAINER sh -c 'rm -f /gsuid_core/data/FGOUID/cards/*.img /gsuid_core/data/FGOUID/*.img; ls /gsuid_core/data/FGOUID/cards/*.img /gsuid_core/data/FGOUID/*.img 2>/dev/null | wc -l'"

if [ "$RESTART" = "0" ]; then
  echo "· --no-restart：跳过同步检查与重启（代码已生效，模板缓存已清）"
  exit 0
fi

# ④ 等同步跑完
echo "· 检查登录同步状态"
waited=0
while :; do
  logs=$("${SSH[@]}" "docker logs $CONTAINER --since 5m 2>&1 | grep -E '同步进度|同步完成|开始首次' | tail -3" || true)
  echo "$logs" | sed 's/^/    /'
  # 最后一条若是「同步进度 x/y」且 x<y，继续等
  if echo "$logs" | grep -qE "同步进度 ([0-9]+)/([0-9]+)"; then
    last=$(echo "$logs" | grep -oE "同步进度 ([0-9]+)/([0-9]+)" | tail -1)
    x=$(echo "$last" | sed -E 's/.* ([0-9]+)\/([0-9]+)/\1/')
    y=$(echo "$last" | sed -E 's/.* ([0-9]+)\/([0-9]+)/\2/')
    if [ "$x" -lt "$y" ] && [ "$waited" -lt "$WAIT_MAX" ]; then
      echo "  → 同步中 $x/$y，等 20s（已等 ${waited}s）"
      sleep 20; waited=$((waited+20)); continue
    fi
  fi
  break
done
echo "  → 没有进行中的同步（或已跑完），可以重启"

# ⑤ 重启并校验
run "重启容器" "docker restart $CONTAINER"
# 等 WS 端口就绪（重启后立刻发指令会 ConnectionRefused）
echo "· 等待 WS 就绪"
for i in $(seq 1 20); do
  if "${SSH[@]}" "docker exec $CONTAINER python -c \"import socket;socket.create_connection(('127.0.0.1',8765),2)\"" >/dev/null 2>&1; then
    echo "  → 就绪（${i}0s 内）"; break
  fi
  sleep 3
done
run "校验插件导入" "docker logs $CONTAINER --since 2m 2>&1 | grep -E '插件FGOUID导入成功|Traceback|Error' | tail -5"
echo "· 完成"
