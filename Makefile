.PHONY: up down logs test preview import export backup
FILE ?= jobs.csv
up:
	bash scripts/start.sh
down:
	docker compose down
logs:
	docker compose logs -f app
test:
	bash scripts/ensure-core.sh
	python3 -m unittest discover -s tests -v
	cd core && python3 -m unittest discover -s tests -v
preview:
	docker compose exec -T app python -m product.cli import - < "$(FILE)"
import:
	docker compose exec -T app python -m product.cli import - --apply < "$(FILE)"
export:
	@set -eu; umask 077; tmp=$$(mktemp "$(FILE).XXXXXX"); trap 'rm -f "$$tmp"' EXIT; docker compose exec -T app python -m product.cli export > "$$tmp"; mv -f "$$tmp" "$(FILE)"
backup:
	bash scripts/backup.sh
