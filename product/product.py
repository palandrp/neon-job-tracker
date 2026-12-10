"""Job Tracker manifest for NEON Core API 1."""
from .fields import FIELDS, NUM
from .resume_schema import SCHEMA as RESUME_SCHEMA
SLUG = 'neon-job-tracker'
TITLE = 'NEON // Job Tracker'
VERSION = '2.0.7'
COOKIE_PREFIX = 'neon_job_tracker'
DB_FILENAME = 'neon-job-tracker.sqlite3'
TIMEZONE = 'UTC'
SCHEMA_VERSION = 2
LEGACY_VERSIONS = ()
REQUIRES_CORE_API = 1
ROLES = ('admin', 'editor', 'viewer')
TABLES = ('jobs',)
WRITE = {'admin': frozenset(TABLES), 'editor': frozenset(TABLES), 'viewer': frozenset()}
READ = {'module_audit': frozenset({'admin'}), 'imports': frozenset({'admin','editor'})}
PERMISSIONS = [('View jobs and tracking fields', frozenset(ROLES)), ('Edit jobs and tracking fields', frozenset({'admin','editor'})), ('Export job CSV', frozenset({'admin','editor'})), ('Attach and download submitted CVs', frozenset({'admin','editor'}))]
_columns = ','.join(f'{k} INTEGER' + (' NOT NULL DEFAULT 0 CHECK(pinned IN (0,1))' if k=='pinned' else '') if k in NUM else f"{k} TEXT NOT NULL DEFAULT ''" for k in FIELDS)
DOMAIN_SCHEMA = f"""CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,url_key TEXT UNIQUE NOT NULL,{_columns},created_at TEXT NOT NULL,updated_at TEXT NOT NULL,source_updated_at TEXT NOT NULL,rev INTEGER NOT NULL DEFAULT 1);
CREATE INDEX IF NOT EXISTS idx_jobs_queue ON jobs(queue,rank_order);""" + RESUME_SCHEMA
ADAPTER = 'product.domain'
ETL = 'product.etl'
STATIC_ASSETS = {'/ui-config.js':'ui-config.js','/tracker.css':'tracker.css','/tracker-icon.svg':'tracker-icon.svg','/app.js':'app.js'}
DIAGNOSTIC_ROUTES = ('/api/record','/api/jobs/bulk','/api/jobs/export','/api/jobs/history')
