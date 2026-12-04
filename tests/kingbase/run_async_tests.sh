#!/usr/bin/env bash
#
# Kingbase 异步双模回归测试 Runner
#
# 依次执行：
#   1. MySQL 模式异步用例（tests.kingbase.mysql.test_async_mysql_orm）
#   2. Oracle 模式异步用例（tests.kingbase.oracle.test_async_oracle_orm）
#
# 容错约定：
#   - MySQL 用例失败则立即以 exit 1 退出，不再执行 Oracle 用例
#   - 全部通过时打印绿色成功提示
#
# 环境变量（均已提供默认值，可按需覆盖）：
#   KINGBASE_HOST / KINGBASE_USER / KINGBASE_PASSWORD
#   KINGBASE_PORT      默认 54323（MySQL V9R3C18）
#   KINGBASE_DB        默认 test（MySQL 模式）
#   KINGBASE_ORACLE_PORT 默认 54324（Oracle V9R2C16）
#   KINGBASE_ORACLE_DB 默认 kingbase-oracle
#   PYTHON_BIN         优先使用显式指定的 Python 解释器
set -u

cd "$(dirname "$0")/../.." || exit 1

if [[ -n "${KINGBASE_TEST_ENV_FILE:-}" || -z "${KINGBASE_USER:-}" || -z "${KINGBASE_PASSWORD:-}" ]]; then
    config="${KINGBASE_TEST_ENV_FILE:-$(pwd)/tests/kingbase/.env.unified.local}"
    if [[ -f "$config" ]]; then
        set -a
        source "$config"
        set +a
    fi
fi

if command -v tput >/dev/null 2>&1 && tput colors >/dev/null 2>&1; then
    GREEN="\033[0;32m"
    RED="\033[0;31m"
    YELLOW="\033[0;33m"
    RESET="\033[0m"
else
    GREEN=""
    RED=""
    YELLOW=""
    RESET=""
fi

if [[ -z "${PYTHON_BIN:-}" ]]; then
    if [[ -x .venv/bin/python ]]; then
        PYTHON_BIN=.venv/bin/python
    elif [[ -x ../../peewee-4.0.5/.venv/bin/python ]]; then
        PYTHON_BIN=../../peewee-4.0.5/.venv/bin/python
    else
        PYTHON_BIN=python3
    fi
fi

# ---- 公共连接参数 ----
export KINGBASE_HOST="${KINGBASE_HOST:-127.0.0.1}"
export KINGBASE_USER="${KINGBASE_USER:-wang}"
export KINGBASE_PASSWORD="${KINGBASE_PASSWORD:?Set KINGBASE_PASSWORD before running tests}"

# ---- MySQL 模式环境 ----
export KINGBASE_PORT="${KINGBASE_PORT:-${KINGBASE_MYSQL_PORT:-54323}}"
export KINGBASE_DB="${KINGBASE_DB:-test}"
MYSQL_MODULE="tests.kingbase.mysql.test_async_mysql_orm"

# ---- Oracle 模式环境 ----
# 注意：测试基座 tests/kingbase/_common.py 对 MySQL/Oracle 统一读取
# KINGBASE_PORT。因此 Oracle 步骤只在自身调用时临时覆盖 KINGBASE_PORT，
# 绝不能写成顶层 export，否则会污染 MySQL 步骤（正是上一次踩的坑）。
export KINGBASE_ORACLE_PORT="${KINGBASE_ORACLE_PORT:-54324}"
export KINGBASE_ORACLE_DB="${KINGBASE_ORACLE_DB:-kingbase-oracle}"
ORACLE_MODULE="tests.kingbase.oracle.test_async_oracle_orm"

echo -e "${YELLOW}[1/2] Running MySQL async regression: ${MYSQL_MODULE}${RESET}"
echo "  -> ${KINGBASE_USER}@${KINGBASE_HOST}:${KINGBASE_PORT}/${KINGBASE_DB}"
if ! KINGBASE_PORT="${KINGBASE_PORT}" \
        "${PYTHON_BIN}" -m unittest "${MYSQL_MODULE}"; then
    echo -e "${RED}[FAIL] MySQL async regression failed, aborting (exit 1).${RESET}"
    exit 1
fi
echo -e "${GREEN}[OK] MySQL async regression passed.${RESET}"

echo
echo -e "${YELLOW}[2/2] Running Oracle async regression: ${ORACLE_MODULE}${RESET}"
echo "  -> ${KINGBASE_USER}@${KINGBASE_HOST}:${KINGBASE_ORACLE_PORT}/${KINGBASE_ORACLE_DB}"
if ! KINGBASE_PORT="${KINGBASE_ORACLE_PORT}" \
        KINGBASE_ORACLE_DB="${KINGBASE_ORACLE_DB}" \
        "${PYTHON_BIN}" -m unittest "${ORACLE_MODULE}"; then
    echo -e "${RED}[FAIL] Oracle async regression failed (exit 1).${RESET}"
    exit 1
fi

echo
echo -e "${GREEN}========================================${RESET}"
echo -e "${GREEN}[PASS] Kingbase async regression (MySQL + Oracle) all green.${RESET}"
echo -e "${GREEN}========================================${RESET}"
