#!/usr/bin/env bash
set -euo pipefail
export NEON_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[[ $# == 1 && -f "$1" ]] || { echo 'Usage: scripts/restore.sh /path/to/backup.sqlite3' >&2; exit 2; }
source_file=$(realpath "$1")
cd "$NEON_ROOT"
umask 077
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
NEON_PRODUCT=product.product PYTHONPATH="$NEON_ROOT/core:$NEON_ROOT" python3 -m product.runtime --prepare-restore "$source_file" "$tmp/backup.sqlite3"
bash core/scripts/restore.sh "$tmp/backup.sqlite3"
