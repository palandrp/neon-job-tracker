#!/usr/bin/env bash
set -euo pipefail
export NEON_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[[ $# -le 1 ]] || { echo 'Usage: scripts/start.sh [jobs.csv]' >&2; exit 2; }
file=${1:-}
if [[ -n $file ]]; then [[ -f $file && -r $file ]] || { echo 'CSV is not readable.' >&2; exit 1; }; file=$(realpath "$file"); fi
cd "$NEON_ROOT"
for tool in git python3 docker; do
  command -v "$tool" >/dev/null || { echo "Required command not found: $tool" >&2; exit 1; }
done
docker compose version >/dev/null || { echo 'Docker Compose v2 is required.' >&2; exit 1; }
docker info >/dev/null || { echo 'Docker daemon is unavailable. Check your Docker context and permissions.' >&2; exit 1; }
bash scripts/ensure-core.sh
# Old service must be stopped explicitly to avoid port conflicts and concurrent migration.
if [[ -n $(docker ps --filter "label=com.docker.compose.project=${COMPOSE_PROJECT_NAME:-neon-job-tracker}" --filter label=com.docker.compose.service=tracker -q) ]]; then
  echo 'Stop the v1 tracker container before starting v2 (keep its volume).' >&2; exit 1
fi
bash core/scripts/start.sh
if [[ -n $file ]]; then docker compose exec -T app python -m product.cli import - --apply < "$file"; fi
