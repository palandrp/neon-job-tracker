"""Job-specific CLI: stream CSV, export and one-way v1 database migration."""
import argparse, json, sqlite3, sys
from pathlib import Path
from contextlib import closing
from neon_core import db
from . import etl
from .domain import export_csv
from .fields import FIELDS, LEGACY_STATUSES, STATUSES, QUEUES, url_key


def migrate(path):
    path=Path(path).resolve()
    if path==db.DB.resolve() or not path.is_file():raise ValueError('Provide the separate legacy tracker.sqlite3 file.')
    db.init()
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as src:
        src.row_factory=sqlite3.Row
        src.execute('BEGIN')
        if src.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or src.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('Legacy database integrity check failed.')
        if src.execute('PRAGMA user_version').fetchone()[0]!=1:raise ValueError('Unsupported legacy schema. Expected Job Tracker v1.0.x schema 1.')
        jobs=[dict(r) for r in src.execute('SELECT * FROM jobs')]
        events=[dict(r) for r in src.execute('SELECT * FROM events ORDER BY id')]
        imports=[dict(r) for r in src.execute('SELECT * FROM imports ORDER BY id')]
        with db.transaction(True) as c:
            if c.execute("SELECT 1 FROM audit WHERE entity='migration' AND entity_id='tracker-v1'").fetchone():
                return {'already_migrated':True}
            if c.execute('SELECT 1 FROM jobs').fetchone() or c.execute('SELECT 1 FROM imports').fetchone():raise ValueError('Migration requires an empty job registry and import history.')
            for row in jobs:
                data={k:row[k] for k in FIELDS};data['status']=LEGACY_STATUSES.get(data['status'],data['status'])
                if data['status'] not in STATUSES or data['queue'] not in QUEUES or url_key(data['url'])!=row['url_key'] or row['revision']<1:raise ValueError('Invalid legacy job record.')
                data.update(id=row['job_id'],url_key=row['url_key'],created_at=row['created_at'],updated_at=row['updated_at'],source_updated_at=row['source_updated_at'],rev=row['revision'])
                c.execute('INSERT INTO jobs('+','.join(data)+') VALUES ('+','.join('?' for _ in data)+')',tuple(data.values()))
            for e in events:
                detail={'legacy_event_id':e['id'],'legacy_detail':json.loads(e['detail'])}
                c.execute('INSERT INTO audit(at,actor,entity,entity_id,action,after_json) VALUES (?,?,?,?,?,?)',(e['at'],'legacy-v1','jobs',e['job_id'],e['kind'],json.dumps(detail,ensure_ascii=False)))
            for i in imports:
                summary=json.loads(i['summary']);summary['legacy_filename']=i['filename']
                c.execute('INSERT INTO imports(id,at,actor,summary) VALUES (?,?,?,?)',(f"legacy-v1-{i['id']}",i['at'],'legacy-v1',json.dumps(summary,ensure_ascii=False)))
            result={'jobs':len(jobs),'events':len(events),'imports':len(imports)}
            db.audit(c,'local-cli','migration','tracker-v1','import',None,result)
        return result


def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='command',required=True)
    i=s.add_parser('import');i.add_argument('file',nargs='?',default='-');i.add_argument('--apply',action='store_true');i.add_argument('--match-title',action='store_true');i.add_argument('--clear-empty',action='store_true');i.add_argument('--include-local',action='store_true')
    e=s.add_parser('export');e.add_argument('--spreadsheet-safe',action='store_true')
    m=s.add_parser('migrate');m.add_argument('file',nargs='?',default='/data/tracker.sqlite3')
    a=p.parse_args();db.init()
    if a.command=='import':
        if a.file=='-':raw=sys.stdin.buffer.read(etl.MAX_CSV_BYTES+1)
        else:
            with open(a.file,'rb') as f:raw=f.read(etl.MAX_CSV_BYTES+1)
        result=etl.import_bytes(raw,apply=a.apply,backup=a.apply,match_title=a.match_title,clear_empty=a.clear_empty,include_local=a.include_local)
        result.pop('revision',None);print(json.dumps(result,indent=2))
    elif a.command=='export':
        with db.transaction() as c:sys.stdout.buffer.write(export_csv(c,a.spreadsheet_safe))
    else:print(json.dumps(migrate(a.file),indent=2))

if __name__=='__main__':
    try:main()
    except (ValueError,OSError,sqlite3.Error,KeyError) as e:
        print('Operation failed:',str(e),file=sys.stderr);sys.exit(1)
