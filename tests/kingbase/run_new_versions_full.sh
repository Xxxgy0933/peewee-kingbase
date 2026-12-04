#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$repo_root"

config="${KINGBASE_TEST_ENV_FILE:-$repo_root/tests/kingbase/.env.v9r3c18-v9r2c16.local}"
if [[ ! -f "$config" ]]; then
    echo "Missing protected test config: $config" >&2
    exit 2
fi

set -a
source "$config"
set +a

python_bin="${PYTHON_BIN:-$repo_root/.venv/bin/python}"
if [[ ! -x "$python_bin" && -z "${PYTHON_BIN:-}" ]]; then
    python_bin="$repo_root/../../peewee-4.0.5/.venv/bin/python"
fi
exec "$python_bin" -m tests.kingbase.run_new_versions_full
