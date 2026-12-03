"""Job CSV adapter for Core's signed previews and transactional imports."""
from pathlib import Path
from neon_core import db
from neon_core.etl import import_transaction
from .fields import parse_csv, url_key, norm, SOURCE, LOCAL, MAX_CSV_BYTES
from .domain import write_job

NAMES={'jobs':('Jobs','jobs')}

def find_file(folder):
    candidates=[p for p in Path(folder).iterdir() if p.is_file() and p.name in ('Jobs.csv','jobs.csv')]
    if len(candidates)!=1:raise ValueError('Provide one jobs.csv or an XLSX workbook with a Jobs sheet.')
    with candidates[0].open('rb') as f:return f.read(MAX_CSV_BYTES+1)


def match(c,d,match_title=False):
    ident=d.get('job_id');url=d.get('url');previous=d.get('previous_url');matches=[]
    if ident:
        r=db.get(c,'jobs',ident)
        if r:matches.append(r)
    for u in (url,previous):
        if u:
            r=c.execute('SELECT * FROM jobs WHERE url_key=?',(url_key(u),)).fetchone()
            if r:matches.append(dict(r))
    if len({r['id'] for r in matches})>1:raise ValueError('ID and URLs identify different jobs.')
    old=matches[0] if matches else None
    if previous and not old:raise ValueError('previous_url not found.')
    if not old and match_title and d.get('company') and d.get('title'):
        rows=[r for r in db.rows(c,'jobs') if norm(r['company'])==norm(d['company']) and norm(r['title'])==norm(d['title'])]
        if len(rows)>1:raise ValueError('Ambiguous company and title; use job_id.')
        old=rows[0] if rows else None
    if ident and old and ident!=old['id']:raise ValueError('job_id conflicts with the existing record.')
    if previous and old and url_key(previous)!=old['url_key'] and (not url or url_key(url)!=old['url_key']):raise ValueError('previous_url does not identify this job.')
    return old


def import_bytes(raw,actor='local-cli',apply=False,guard=None,expected_revision=None,backup=False,*,match_title=False,clear_empty=False,include_local=False):
    parsed,errors=parse_csv(raw)
    if errors:raise ValueError('; '.join(f"Row {e['row']}: {e['error']}" for e in errors[:10]))
    with import_transaction(actor,apply,guard,expected_revision,backup) as (c,revision,result):
        summary={'inserted':0,'updated':0,'unchanged':0,'rows':len(parsed),'committed':apply};seen=set()
        for n,d in parsed:
            try:
                old=match(c,d,match_title);ident=d.get('job_id')
                if old and old['id'] in seen:raise ValueError('Duplicate job in CSV.')
                fields=SOURCE+(LOCAL if include_local or old is None else [])
                data={k:d[k] for k in fields if k in d and (d[k] not in ('',None) or (old and clear_empty and k not in ('company','title','url','queue','status')))}
                row,changed=write_job(c,data,actor,old,ident,True)
                if row['id'] in seen:raise ValueError('Duplicate job in CSV.')
                seen.add(row['id']);summary['inserted' if old is None else 'updated' if changed else 'unchanged']+=1
            except ValueError as e:raise ValueError(f'Row {n}: {e}') from None
        result.update(summary)
    return {**result,'revision':revision}


def import_folder(folder,actor='local-cli',apply=False,guard=None,expected_revision=None,backup=False):
    return import_bytes(find_file(folder),actor,apply,guard,expected_revision,backup)
