#!/usr/bin/env bash
# 单元测试 + 静态检查
# pytest 配置在 tests/pytest.ini（插件根目录是包，不能让 pytest 从根目录起 rootdir）
set -e
cd "$(dirname "$0")/.."
PY="${PY:-python3}"
[ -x ../.venv/bin/python ] && PY=../.venv/bin/python

# 敏感信息门禁（当前树；pre-commit 查暂存区、CI 查历史）
"$PY" tools/check_sensitive.py

# pyflakes 只卡「未定义名字」这类会直接崩的错（未使用变量之类不卡）
if "$PY" -c "import pyflakes" 2>/dev/null; then
  bad=$("$PY" -m pyflakes core/*.py commands/*.py card/*.py __init__.py 2>&1 | grep -i "undefined name" || true)
  if [ -n "$bad" ]; then
    echo "✗ 静态检查发现未定义名字："
    echo "$bad"
    exit 1
  fi
fi

exec "$PY" -m pytest -c tests/pytest.ini tests "$@"
