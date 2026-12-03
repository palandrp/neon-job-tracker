#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export NEON_ROOT="$(pwd -P)" COMPOSE_PROJECT_NAME="neon-job-smoke-$$" NEON_PORT=18080
# Run in a separate source tree to avoid modifying private settings.
tmp=$(mktemp -d)
cleanup(){ cd "$tmp"; docker compose --profile publication down -v --remove-orphans >/dev/null 2>&1 || true; rm -rf "$tmp"; }
trap cleanup EXIT
cp -a product static scripts compose.yaml product.env .dockerignore "$tmp/"
# Use actual pinned Core sources, without Git metadata.
mkdir "$tmp/core"; cp -a core/deploy core/neon_core core/static core/scripts "$tmp/core/"
cd "$tmp"; export NEON_ROOT="$tmp"
bash scripts/bootstrap.sh
docker compose up -d --build --wait app
printf 'company,title,url\nExample,Engineer,https://example.invalid/role\n' | docker compose exec -T app python -m product.cli import - --apply | grep '"inserted": 1'
printf 'company,title,url\nExample,Engineer,https://example.invalid/role\n' | docker compose exec -T app python -m product.cli import - --apply | grep '"unchanged": 1'
docker compose restart app
docker compose up -d --wait app
docker compose exec -T app python -m neon_core.cli check
docker compose exec -T app python -m product.cli export | grep example.invalid/role
