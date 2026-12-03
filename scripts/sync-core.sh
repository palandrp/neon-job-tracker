#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
bash core/scripts/sync-core.sh "$@"
git -C core rev-parse HEAD > core.lock
git add core.lock
