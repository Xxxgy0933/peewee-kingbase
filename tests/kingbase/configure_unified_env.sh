#!/usr/bin/env bash
# Prompt locally so credentials never appear in shell history or argv.
set -euo pipefail
umask 077

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
config="${KINGBASE_TEST_ENV_FILE:-$repo_root/tests/kingbase/.env.unified.local}"
if [[ ! -f "$config" ]]; then
    echo "Missing local connection config: $config" >&2
    exit 2
fi

read -r -p 'Shared KingbaseES database username: ' db_user
read -r -s -p 'Shared KingbaseES database password: ' db_password
echo

if [[ ! "$db_user" =~ ^[A-Za-z_][A-Za-z0-9_]*$ || -z "$db_password" ]]; then
    echo 'Enter a nonempty password and an ASCII database username.' >&2
    exit 2
fi

temp="$(mktemp "${config}.XXXXXX")"
trap 'rm -f "$temp"' EXIT
while IFS= read -r line || [[ -n "$line" ]]; do
    case "$line" in
        export\ KINGBASE_USER=*) printf 'export KINGBASE_USER=%q\n' "$db_user" ;;
        export\ KINGBASE_PASSWORD=*) printf 'export KINGBASE_PASSWORD=%q\n' "$db_password" ;;
        *) printf '%s\n' "$line" ;;
    esac
done < "$config" > "$temp"
chmod 600 "$temp"
mv "$temp" "$config"
trap - EXIT
unset db_password
echo "Saved shared credentials to $config"
