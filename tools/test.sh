#!/usr/bin/env bash
# 单元测试：pytest 配置在 tests/pytest.ini（插件根目录是包，不能让 pytest 从根目录起 rootdir）
set -e
cd "$(dirname "$0")/.."
PY="${PY:-python3}"
[ -x ../.venv/bin/python ] && PY=../.venv/bin/python
exec "$PY" -m pytest -c tests/pytest.ini tests "$@"
