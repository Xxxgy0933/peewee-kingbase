#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

if [[ -n "${KINGBASE_TEST_ENV_FILE:-}" || -z "${KINGBASE_USER:-}" || -z "${KINGBASE_PASSWORD:-}" ]]; then
    config="${KINGBASE_TEST_ENV_FILE:-$REPO_ROOT/tests/kingbase/.env.unified.local}"
    if [[ -f "$config" ]]; then
        set -a
        source "$config"
        set +a
    fi
fi

: "${KINGBASE_HOST:?Set KINGBASE_HOST for the test instance}"
: "${KINGBASE_MYSQL_PORT:?Set KINGBASE_MYSQL_PORT for the MySQL-mode test instance}"
: "${KINGBASE_MYSQL_ADMIN_DB:?Set KINGBASE_MYSQL_ADMIN_DB for the MySQL-mode admin database}"
: "${KINGBASE_ORACLE_PORT:?Set KINGBASE_ORACLE_PORT for the Oracle-mode test instance}"
: "${KINGBASE_ORACLE_ADMIN_DB:?Set KINGBASE_ORACLE_ADMIN_DB for the Oracle-mode admin database}"
: "${KINGBASE_USER:?Set KINGBASE_USER for the test instances}"
: "${KINGBASE_PASSWORD:?Set KINGBASE_PASSWORD for the test instances}"

PYTHON_BIN="${PYTHON_BIN:-python3}"

echo "[SYNC] Isolated MySQL and Oracle feature, reflection and migration regression"
"${PYTHON_BIN}" -m tests.kingbase.run_schema_tests
