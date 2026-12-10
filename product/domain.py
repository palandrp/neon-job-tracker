"""Job policy and product-only routes. Core owns transactions, authorization and audit."""
import csv, io, json, sys
from urllib.parse import urlsplit, parse_qs
from neon_core import db, records, access
from neon_core.errors import Error
from . import resumes
from .fields import FIELDS, SOURCE, LOCAL, QUEUES, STATUSES, DIRECTIONS, value, url_key


def snapshot(c, role):
    return {'jobs': db.rows(c,'jobs'), 'queues': QUEUES, 'statuses': STATUSES,
            'directions': DIRECTIONS, 'today': db.today(), 'resumes': resumes.snapshot(c, role)}


def check_request(table, ident, request_id, values):
    if table != 'jobs' or (not ident and not request_id):
        raise Error(400,'Job creation requires a request ID.')


def check_delete(table):
    raise Error(400,'Move jobs to Archive instead of deleting them.')


def validate_job(c, values, old=None, *, imported=False):
    if set(values)-set(FIELDS):
        raise ValueError('Unknown job field.')
    clean = {k:value(k,v) for k,v in values.items()}
    if clean.get('pinned',0) is None: clean.pop('pinned',None)
    if old is None:
        d={k:None if k in ('rank_order','difficulty') else 0 if k=='pinned' else '' for k in FIELDS}
        d.update(queue='Check first', status='Not applied');d.update(clean)
        d['queue']=d['queue'] or 'Check first';d['status']=d['status'] or 'Not applied'
    else:
        d={k:old[k] for k in FIELDS};d.update(clean)
    for k in ('company','title','url','queue','status'):
        if not d[k]:raise ValueError(k+' is required.')
    if not imported and d['status'] in ('Applied','HR screen','Technical','Offer','Accepted') and not d['applied_at']:
        d['applied_at']=db.today()
    d['url_key']=url_key(d['url'])
    duplicate=c.execute('SELECT id FROM jobs WHERE url_key=?',(d['url_key'],)).fetchone()
    if duplicate and (not old or duplicate['id']!=old['id']):raise ValueError('URL already belongs to another job.')
    stamp=db.now()
    d['created_at']=old['created_at'] if old else stamp
    source_changed=old is None or any(d[k]!=old[k] for k in SOURCE)
    changed=source_changed or any(d[k]!=old[k] for k in LOCAL)
    d['updated_at']=stamp if changed else old['updated_at']
    d['source_updated_at']=stamp if source_changed else old['source_updated_at']
    return d


def validate(c,table,values,old):
    if table!='jobs':raise Error(400,'Invalid table.')
    try:return validate_job(c,values,old)
    except ValueError as e:raise Error(400,str(e)) from None


def after_write(c,table):
    pass


def write_job(c, values, actor, old=None, ident=None, imported=False):
    d=validate_job(c,values,old,imported=imported)
    if old:d['id']=old['id']
    elif ident:d['id']=ident
    return db.save(c,'jobs',d,actor,old['rev'] if old else None)


def bulk(c,actor,items,values):
    if not isinstance(items,list) or not 1<=len(items)<=1000 or not isinstance(values,dict) or not values or set(values)-{'queue','status','pinned'}:
        raise Error(400,'Invalid bulk update.')
    seen=set();count=0
    for item in items:
        if not isinstance(item,dict) or set(item)!={'id','rev'} or not isinstance(item['id'],str) or type(item['rev']) is not int or item['id'] in seen:
            raise Error(400,'Invalid or duplicate job identifier.')
        seen.add(item['id']);old=db.get(c,'jobs',item['id'])
        if not old or old['rev']!=item['rev']:raise Error(409,'A selected job changed. Refresh and retry.')
        try:_,changed=write_job(c,values,actor,old)
        except ValueError as e:raise Error(400,str(e)) from None
        count+=changed
    return {'updated':count}


def export_csv(c, safe=False):
    f=io.StringIO();w=csv.DictWriter(f,fieldnames=['job_id']+FIELDS,extrasaction='ignore');w.writeheader()
    for row in c.execute('SELECT * FROM jobs ORDER BY queue,rank_order,company'):
        d=dict(row);d['job_id']=d['id']
        if safe:d={k:("'"+v if isinstance(v,str) and (v.lstrip().startswith(('=','+','-','@')) or v.startswith(('\t','\r','\n'))) else v) for k,v in d.items()}
        w.writerow(d)
    return ('\ufeff'+f.getvalue()).encode('utf-8')


def handle(h,path,method):
    if resumes.handle(h,path,method):return True
    if path=='/api/record' and method=='POST':return records.handle(h,sys.modules[__name__])
    if path=='/api/jobs/bulk' and method=='POST':
        payload=h.payload()
        with db.transaction(True) as c:
            u=h.require(c,True)
            if 'jobs' not in access.WRITE[u['role']]:raise Error(403,'Insufficient permissions.')
            if set(payload)!={'items','values'}:raise Error(400,'Invalid bulk update.')
            result=bulk(c,u['id'],payload['items'],payload['values'])
        h.send(200,result);return True
    if path=='/api/jobs/export' and method=='GET':
        with db.transaction() as c:
            u=h.require(c)
            if 'jobs' not in access.WRITE[u['role']]:raise Error(403,'Insufficient permissions.')
            raw=export_csv(c,parse_qs(urlsplit(h.path).query).get('safe')==['1'])
        h.send(200,raw,'text/csv; charset=utf-8',headers=[('Content-Disposition','attachment; filename="jobs.csv"')]);return True
    if path=='/api/jobs/history' and method=='GET':
        ident=parse_qs(urlsplit(h.path).query).get('id',[''])[0]
        with db.transaction() as c:
            u=h.require(c)
            if not access.can_read(u['role'],'module_audit'):raise Error(403,'Insufficient permissions.')
            result=[dict(r) for r in c.execute("SELECT at,actor,action,before_json,after_json FROM audit WHERE entity='jobs' AND entity_id=? ORDER BY id DESC LIMIT 100",(ident,))]
        h.send(200,result);return True
    return False
