#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$repo_root"

config="${KINGBASE_TEST_ENV_FILE:-$repo_root/tests/kingbase/.env.unified.local}"
if [[ ! -f "$config" ]]; then
    echo "Missing local connection config: $config" >&2
    exit 2
fi

set -a
source "$config"
set +a

: "${KINGBASE_HOST:?Set KINGBASE_HOST in the local config}"
: "${KINGBASE_USER:?Set KINGBASE_USER in the local config}"
: "${KINGBASE_PASSWORD:?Set KINGBASE_PASSWORD in the local config}"
: "${KINGBASE_MYSQL_PORT:?Set KINGBASE_MYSQL_PORT in the local config}"
: "${KINGBASE_ORACLE_PORT:?Set KINGBASE_ORACLE_PORT in the local config}"
: "${KINGBASE_SQLSERVER_PORT:?Set KINGBASE_SQLSERVER_PORT in the local config}"
: "${KINGBASE_MYSQL_ADMIN_DB:?Set KINGBASE_MYSQL_ADMIN_DB in the local config}"
: "${KINGBASE_ORACLE_ADMIN_DB:?Set KINGBASE_ORACLE_ADMIN_DB in the local config}"
: "${KINGBASE_SQLSERVER_ADMIN_DB:?Set KINGBASE_SQLSERVER_ADMIN_DB in the local config}"

python_bin="${PYTHON_BIN:-$repo_root/.venv/bin/python}"
if [[ ! -x "$python_bin" && -z "${PYTHON_BIN:-}" ]]; then
    python_bin="$repo_root/../../peewee-4.0.5/.venv/bin/python"
fi
if [[ ! -x "$python_bin" ]]; then
    echo "Python interpreter not found: $python_bin" >&2
    exit 2
fi

status=0
run_case() {
    local mode="$1" port="$2" db_key="$3" admin_db="$4"
    local positive_method="$5" negative_method="$6"
    echo "[$mode] synchronous connection and invalid-connection checks"
    if ! env KINGBASE_PORT="$port" "$db_key=$admin_db" \
        "$python_bin" -m unittest -v \
        "tests.kingbase.test_sync_connection_modes.TestSyncConnectionModes.$positive_method" \
        "tests.kingbase.test_sync_connection_modes.TestSyncConnectionModes.$negative_method"; then
        status=1
    fi
}

run_case mysql "$KINGBASE_MYSQL_PORT" KINGBASE_DB \
    "$KINGBASE_MYSQL_ADMIN_DB" test_mysql_connect_and_mode test_mysql_invalid_connections
run_case oracle "$KINGBASE_ORACLE_PORT" KINGBASE_ORACLE_DB \
    "$KINGBASE_ORACLE_ADMIN_DB" test_oracle_connect_and_mode test_oracle_invalid_connections
run_case sqlserver "$KINGBASE_SQLSERVER_PORT" KINGBASE_SQLSERVER_DB \
    "$KINGBASE_SQLSERVER_ADMIN_DB" test_sqlserver_connect_and_mode test_sqlserver_invalid_connections

exit "$status"
