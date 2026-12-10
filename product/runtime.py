"""Upgrade the product schema before handing control to the pinned Core runtime."""
import argparse
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from neon_core import db
from .resume_schema import SCHEMA


def upgrade(path):
    """Apply the additive v1 -> v2 change atomically, only to the exact v1 schema."""
    path = Path(path)
    if not path.exists():
        return False
    with closing(sqlite3.connect(path, timeout=10)) as c:
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('BEGIN IMMEDIATE')
        version = c.execute('PRAGMA user_version').fetchone()[0]
        if version != 1:
            return False  # Core validates all other versions on startup.
        query = "SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"
        with closing(sqlite3.connect(':memory:')) as expected:
            expected.executescript(db.SCHEMA.replace(SCHEMA, '', 1))
            if list(c.execute(query)) != list(expected.execute(query)):
                raise ValueError('Existing Job Tracker v1 schema does not match the expected schema.')
        if c.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or c.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError('Existing database integrity check failed.')
        c.execute(SCHEMA)
        c.execute('PRAGMA user_version=2')
        db.check_snapshot(c)
        c.commit()
    return True


def prepare_restore(source, target):
    """Convert an offline copy of a pre-attachment backup, never the original."""
    source, target = Path(source).resolve(), Path(target).resolve()
    if not source.is_file() or target.exists() or source == target:
        raise ValueError('Provide an existing backup and an unused destination.')
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
    target.chmod(0o600)
    upgrade(target)
    with closing(sqlite3.connect(target)) as c:
        db.check_snapshot(c)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-restore', nargs=2, metavar=('SOURCE', 'TARGET'))
    args = parser.parse_args()
    if args.prepare_restore:
        prepare_restore(*args.prepare_restore)
        return
    upgrade(db.DB)
    from neon_core.web import main as serve
    serve()


if __name__ == '__main__':
    main()
