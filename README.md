# NEON // Job Tracker

Job application registry with priority queues, list/card/Kanban views, deadlines, follow-ups, application notes and CSV/XLSX exchange. Product of [NEON Core](https://github.com/palandrp/neon-core), API 1. Core supplies HTTP, authentication, RBAC, SQLite, audit, import previews, diagnostics and deployment. The product supplies the job schema, validation, import adapter, views and branding.

## Start

Requires Git, Python 3, Bash and Docker Compose v2. For a Git checkout, clone with `--recurse-submodules`. A source ZIP fetches the pinned Core commit on first start.

```sh
bash scripts/start.sh                 # empty workspace
bash scripts/start.sh ../jobs.csv     # start and import
# Set a local password interactively (14+ characters):
docker compose exec app python -m neon_core.cli user you@example.com admin --local
```

Open the exact `LOCAL_URL` in `private/settings.env` (default `http://localhost:8080`). To change the port before first start, set `NEON_PORT=8088`; after bootstrap edit `LOCAL_URL`. Local mode uses one container. Admin and editor can edit/import/export; viewer has read-only access to all job and tracking fields. Only admin can access audit and account administration.

## Submitted CV

Open a job, then attach the submitted PDF or DOCX (up to 5 MiB). Admins and editors can download, replace or remove the attachment; viewers cannot access it. One CV per job. SQLite backups include attachments; CSV exports and imports do not.

## CSV / XLSX

Use [the template](examples/import-template.csv) or a CSV export. Browser: Import / export → select file → Preview → Apply. XLSX requires a worksheet named `Jobs`. CLI accepts arbitrary CSV filenames/stdin:

```sh
docker compose exec -T app python -m product.cli import - < jobs.csv
docker compose exec -T app python -m product.cli import - --apply < jobs.csv
```

New jobs require `company,title,url`. Match by `job_id`, normalized URL or `previous_url`. Imports retain omitted records and preserve existing tracking fields; source fields update only when supplied and nonblank. Use `--match-title`, `--clear-empty` or `--include-local` on the CLI to opt into alternate matching, clearing optional fields or replacing tracking fields. Browser previews are signed by Core and bound to the current workspace revision. Limit: 8 MiB / 10,000 rows. XLSX dates should be stored as ISO text.

```sh
docker compose exec -T app python -m product.cli export > jobs.csv
bash scripts/backup.sh
bash scripts/restore.sh /path/to/core-backup.sqlite3
```

## Upgrade from Job Tracker v1.0.x

Stop the old container without deleting its volume; take a backup with the old release. Keep the original Compose project name (default `neon-job-tracker`). V2 uses the same `tracker_data` volume but a separate `/data/neon-job-tracker.sqlite3` database. Start v2 **without importing CSV first**, then migrate once (set `COMPOSE_PROJECT_NAME` to the original name if it differs):

```sh
bash scripts/start.sh
docker compose exec -T app python -m product.cli migrate /data/tracker.sqlite3
```

The legacy file is read-only. Migration preserves job IDs, revisions, application data, events and import history; the new registry must be empty. For a different original volume, stream a consistent v1 backup into the container with `docker compose exec -T app sh -c 'umask 077; cat > /data/legacy-v1.sqlite3' < backup.sqlite3`, then pass `/data/legacy-v1.sqlite3` to the migration command. Core accounts must be provisioned separately. Use `docker compose down` to stop; `down -v` removes the data volume.

## Development

```sh
bash scripts/ensure-core.sh
python3 -m unittest discover -s tests -v
(cd core && python3 -m unittest discover -s tests -v)
bash scripts/docker-smoke.sh
```

Git checkouts use a Core submodule gitlink; ZIP distributions use `core.lock`. A Git bundle is a complete product checkout, not an offline Core archive: clone it, then initialize the submodule. Update a Git checkout with `bash scripts/sync-core.sh <reviewed-tag-or-commit>`, then commit the tested gitlink. Core is not forked in this repository. Private configuration, CSVs, databases and backups are excluded from source and Docker build context.
