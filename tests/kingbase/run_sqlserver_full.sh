#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$repo_root"

config="${KINGBASE_SQLSERVER_TEST_ENV_FILE:-$repo_root/tests/kingbase/.env.v9r4c19-sqlserver.local}"
if [[ ! -f "$config" ]]; then
    echo "Missing protected SQL Server test config: $config" >&2
    exit 2
fi

set -a
source "$config"
set +a

export KINGBASE_HOST="$KINGBASE_SQLSERVER_HOST"
export KINGBASE_SQLSERVER_PORT
# V9R4C19 allows CREATE DATABASE from master, not template1.
export KINGBASE_SQLSERVER_ADMIN_DB=master
export KINGBASE_USER="${KINGBASE_SQLSERVER_USER:-${KINGBASE_USER:?Set KINGBASE_SQLSERVER_USER or KINGBASE_USER in the local config}}"
export KINGBASE_PASSWORD="$KINGBASE_SQLSERVER_PASSWORD"
export KINGBASE_TEST_MODES=sqlserver

python_bin="${PYTHON_BIN:-$repo_root/.venv/bin/python}"
if [[ ! -x "$python_bin" && -z "${PYTHON_BIN:-}" ]]; then
    python_bin="$repo_root/../../peewee-4.0.5/.venv/bin/python"
fi
exec "$python_bin" -m tests.kingbase.run_new_versions_full
