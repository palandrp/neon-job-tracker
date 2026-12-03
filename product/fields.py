"""Job fields, CSV headers and source normalization."""
import csv, io, re, unicodedata
from datetime import datetime
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
MAX_CSV_BYTES = 8 * 1024 * 1024
MAX_CSV_ROWS = 10000

QUEUES = ['Targets','Practice','Check first','Closed / excluded']
STATUSES = ['Not applied','Applied','HR screen','Technical','Offer','Rejected','Paused','Accepted','Withdrawn']
DIRECTIONS = ['Kubernetes Administration / Engineering','Platform Engineering / SRE','Infrastructure / Cloud Engineering','AI Infrastructure / MLOps / LLMOps','Agentic AI Platform Engineering']
SOURCE = ['company','title','url','queue','rank_order','seniority','region','remote','technology','salary','difficulty','verification','deadline','assessment','direction','source','market_salary','extra_source','verification_url']
LOCAL = ['status','notes','follow_up','contact','pinned','applied_at']
FIELDS = SOURCE + LOCAL
NUM = {'rank_order','difficulty','pinned'}
DATES = {'deadline','follow_up','applied_at'}
ALIASES = {
'company':['\u041a\u043e\u043c\u043f\u0430\u043d\u0438\u044f', 'Company','employer','organization'], 'title':['\u0412\u0430\u043a\u0430\u043d\u0441\u0438\u044f', 'Job title','job','job_title','role','position'], 'url':['\u0412\u0430\u043a\u0430\u043d\u0441\u0438\u044f URL', 'Job URL','\u041f\u0440\u044f\u043c\u0430\u044f \u0441\u0441\u044b\u043b\u043a\u0430', 'Direct link','link','application_url','job_url','apply_url'], 'queue':['\u041e\u0447\u0435\u0440\u0435\u0434\u044c', 'Queue','category'], 'rank_order':['№ \u0432 \u043e\u0447\u0435\u0440\u0435\u0434\u0438', 'Queue position','№','priority','order'], 'seniority':['\u0420\u0430\u043d\u0433', 'Seniority','level'], 'region':['\u0420\u0435\u0433\u0438\u043e\u043d', 'Region','location','country'], 'remote':['Remote / relocation','\u0424\u043e\u0440\u043c\u0430\u0442/\u0433\u0435\u043e\u0433\u0440\u0430\u0444\u0438\u044f', 'Work mode/location','work_mode','format'], 'technology':['\u0417\u0430\u0434\u0430\u0447\u0438 / \u0442\u0435\u0445\u043d\u043e\u043b\u043e\u0433\u0438\u0438', 'Tasks / technologies','Kubernetes (\u043e\u043f\u0435\u0440\u0430\u0446\u0438\u043e\u043d\u043d\u0430\u044f \u0437\u0430\u0434\u0430\u0447\u0430)', 'Kubernetes (operational task)','stack','skills','description'], 'salary':['\u0412\u043e\u0437\u043d\u0430\u0433\u0440\u0430\u0436\u0434\u0435\u043d\u0438\u0435 \u0440\u0430\u0431\u043e\u0442\u043e\u0434\u0430\u0442\u0435\u043b\u044f', 'Employer compensation','\u0412\u043e\u0437\u043d\u0430\u0433\u0440\u0430\u0436\u0434\u0435\u043d\u0438\u0435', 'Compensation','compensation','rate'], 'difficulty':['\u0421\u043b\u043e\u0436\u043d\u043e\u0441\u0442\u044c 0–100', 'Difficulty 0–100','\u0421\u043b\u043e\u0436\u043d\u043e\u0441\u0442\u044c 0-100', 'Difficulty 0-100'], 'verification':['\u0421\u0442\u0430\u0442\u0443\u0441 \u043f\u0440\u043e\u0432\u0435\u0440\u043a\u0438', 'Verification status','\u0421\u0442\u0430\u0442\u0443\u0441 \u043d\u0430', 'Status as of','listing_status','verification_status'], 'deadline':['\u0414\u0435\u0434\u043b\u0430\u0439\u043d', 'Deadline','closing_date'], 'assessment':['\u041a\u043e\u043c\u043c\u0435\u043d\u0442\u0430\u0440\u0438\u0439 / \u043f\u0440\u043e\u0431\u0435\u043b', 'Assessment / gap','\u041f\u0440\u043e\u0431\u0435\u043b / \u043a\u043e\u043c\u043c\u0435\u043d\u0442\u0430\u0440\u0438\u0439', 'Gap / comment','gap','comment'], 'direction':['\u041d\u0430\u043f\u0440\u0430\u0432\u043b\u0435\u043d\u0438\u0435', 'Direction','specialization'], 'source':['\u0418\u0441\u0442\u043e\u0447\u043d\u0438\u043a \u043d\u0430\u0431\u043e\u0440\u0430', 'Source name','source_name'], 'market_salary':['\u0420\u044b\u043d\u043e\u0447\u043d\u044b\u0439 \u043e\u0440\u0438\u0435\u043d\u0442\u0438\u0440 (\u043d\u0435 \u043e\u0444\u0444\u0435\u0440)', 'Market benchmark (not an offer)'], 'extra_source':['\u0414\u043e\u043f. \u0438\u0441\u0442\u043e\u0447\u043d\u0438\u043a / \u0437\u0430\u0440\u043f\u043b\u0430\u0442\u0430', 'Additional source / salary'], 'verification_url':['\u0418\u0441\u0442\u043e\u0447\u043d\u0438\u043a \u043f\u0440\u043e\u0432\u0435\u0440\u043a\u0438', 'Verification source'], 'status':['\u0421\u0442\u0430\u0442\u0443\u0441 \u043e\u0442\u043a\u043b\u0438\u043a\u0430', 'Application status','application_status','stage'], 'notes':['\u041b\u0438\u0447\u043d\u044b\u0435 \u0437\u0430\u043c\u0435\u0442\u043a\u0438', 'Personal notes','personal_notes'], 'follow_up':['\u0421\u043b\u0435\u0434\u0443\u044e\u0449\u0438\u0439 \u043a\u043e\u043d\u0442\u0430\u043a\u0442', 'Next contact','followup','next_action_date'], 'contact':['\u041a\u043e\u043d\u0442\u0430\u043a\u0442', 'Contact','recruiter'], 'pinned':['\u0418\u0437\u0431\u0440\u0430\u043d\u043d\u043e\u0435', 'Pinned','starred'], 'applied_at':['\u0414\u0430\u0442\u0430 \u043e\u0442\u043a\u043b\u0438\u043a\u0430', 'Application date','applied_date'], 'job_id':['id','stable_id','external_id'], 'previous_url':['old_url','\u041f\u0440\u0435\u0434\u044b\u0434\u0443\u0449\u0430\u044f \u0441\u0441\u044b\u043b\u043a\u0430', 'Previous URL']}
STAGE_ALIASES = {'new':'Not applied','saved':'Not applied','not applied':'Not applied','not_applied':'Not applied','applied':'Applied','sent':'Applied','interview':'Technical','technical interview':'Technical','hr':'HR screen','rejected':'Rejected','paused':'Paused','accepted':'Accepted','withdrawn':'Withdrawn'}
LEGACY_STATUSES = {'\u041d\u0435 \u043e\u0442\u043f\u0440\u0430\u0432\u043b\u0435\u043d': 'Not applied', '\u041e\u0442\u043f\u0440\u0430\u0432\u043b\u0435\u043d': 'Applied', '\u041e\u0442\u043a\u0430\u0437': 'Rejected', '\u041f\u0430\u0443\u0437\u0430': 'Paused', '\u041f\u0440\u0438\u043d\u044f\u0442': 'Accepted', '\u041e\u0442\u043e\u0437\u0432\u0430\u043d': 'Withdrawn'}
STAGE_ALIASES.update({'\u043d\u0435 \u043e\u0442\u043f\u0440\u0430\u0432\u043b\u0435\u043d': 'Not applied', '\u043e\u0442\u043f\u0440\u0430\u0432\u043b\u0435\u043d': 'Applied', '\u043e\u0442\u043a\u0430\u0437': 'Rejected', '\u043f\u0430\u0443\u0437\u0430': 'Paused', '\u043f\u0440\u0438\u043d\u044f\u0442': 'Accepted', '\u043e\u0442\u043e\u0437\u0432\u0430\u043d': 'Withdrawn'})
QUEUE_ALIASES = {'target':'Targets','practice':'Practice','check first':'Check first','check':'Check first','closed':'Closed / excluded','archive':'Closed / excluded','excluded':'Closed / excluded','closed or excluded':'Closed / excluded','closed/excluded':'Closed / excluded'}

def norm(x): return re.sub(r'\s+', ' ', unicodedata.normalize('NFKC',str(x or '')).strip()).casefold()
def clean_url(v):
    if not v: return ''
    if '\\' in v or any(ord(ch)<32 or ord(ch)==127 or unicodedata.category(ch)=='Cf' for ch in v): raise ValueError('URL contains control characters or backslashes')
    try: p=urlsplit(v.strip()); host=p.hostname; port=p.port
    except ValueError: raise ValueError('Invalid URL')
    if p.scheme not in ('https','http') or not host or p.username or p.password or any(c.isspace() for c in v): raise ValueError('URL must use http:// or https:// without credentials')
    return v.strip()
def url_key(v):
    p=urlsplit(clean_url(v)); host=p.hostname.lower(); host=host.removeprefix('www.')
    port=p.port; net=host+(f':{port}' if port and (p.scheme,port) not in [('https',443),('http',80)] else '')
    qs=sorted((k,val) for k,val in parse_qsl(p.query,keep_blank_values=True) if not k.lower().startswith('utm_') and k.lower() not in ('gh_src','source','ref','referrer','trackingid','trk','fbclid','gclid'))
    return urlunsplit(('',net,p.path.rstrip('/') or '/',urlencode(qs),''))

def value(k,v):
    if isinstance(v, (dict, list)) or (isinstance(v, bool) and k != 'pinned'):
        raise ValueError(f'{k}: expected a scalar value')
    v='' if v is None else str(v).strip()
    if k=='job_id' and v and not re.fullmatch(r'[A-Za-z0-9_.:-]{1,200}',v): raise ValueError('job_id: use ASCII letters, digits, . _ : -')
    if k in NUM:
        if k=='pinned':
            if norm(v) in ('1','true','yes','\u0434\u0430'): return 1
            if not v: return None
            if norm(v) in ('0','false','no','\u043d\u0435\u0442'): return 0
            raise ValueError('pinned: expected true/false')
        if not v: return None
        try: f=float(v); n=int(f)
        except (ValueError,OverflowError): raise ValueError(f'{k}: expected an integer')
        if f!=n or n<0 or (k=='difficulty' and n>100) or n>1000000: raise ValueError(f'{k}: number out of range')
        return n
    if k in DATES and v:
        for fmt in ('%Y-%m-%d','%d.%m.%Y','%m/%d/%Y'):
            try: return datetime.strptime(v,fmt).date().isoformat()
            except ValueError: pass
        raise ValueError(f'{k}: expected YYYY-MM-DD (or DD.MM.YYYY)')
    if k in ('url','previous_url','verification_url') and v:
        if len(v)>8192: raise ValueError(f'{k}: URL too long')
        return clean_url(v)
    if k=='queue' and v:
        v=QUEUE_ALIASES.get(norm(v),next((q for q in QUEUES if norm(q)==norm(v)),v))
        if v not in QUEUES: raise ValueError(f'Unknown queue: {v}')
    if k=='status' and v:
        v=STAGE_ALIASES.get(norm(v),next((s for s in STATUSES if norm(s)==norm(v)),v))
        if v not in STATUSES: raise ValueError(f'Unknown application status: {v}')
    if len(v)>30000: raise ValueError(f'{k}: field too long')
    return v

def headers(row):
    out={}
    for i,h in enumerate(row):
        a=norm(h)
        for k,opts in ALIASES.items():
            if a in [norm(k),*[norm(o) for o in opts]] or (k in ('verification','verification_url') and any(a.startswith(norm(o)+' ') for o in opts if ' ' in o)):
                if k in out: raise ValueError(f'Duplicate header: {h}')
                out[k]=i; break
    return out

def parse_csv(raw):
    if len(raw if isinstance(raw,bytes) else raw.encode('utf-8'))>MAX_CSV_BYTES: raise ValueError('CSV exceeds 8 MiB')
    if isinstance(raw,bytes):
        try:
            if raw.startswith((b'\xff\xfe', b'\xfe\xff')): raw=raw.decode('utf-16')
            else: raw=raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            try: raw=raw.decode('cp1251')
            except UnicodeDecodeError as e: raise ValueError('Use UTF-8 CSV') from e
    if '\x00' in raw: raise ValueError('CSV contains NUL; save as UTF-8 CSV or UTF-16 with BOM')
    raw=raw.lstrip('\ufeff'); candidates=[]
    for delim in (',',';','\t'):
        try:
            rr=list(csv.reader(io.StringIO(raw),delimiter=delim,strict=True))
            for i,row in enumerate(rr[:30]):
                m=headers(row)
                if {'company','title','url'}<=set(m) or 'job_id' in m or 'url' in m or 'previous_url' in m:
                    candidates.append((len(m),i,rr,m,delim)); break
        except (csv.Error,ValueError): continue
    if not candidates: raise ValueError('Header not found: company/title/url, URL or job_id required')
    _,i,rr,m,delim=max(candidates,key=lambda x:x[0]); parsed=[]; errors=[]
    if len(rr)-i-1>MAX_CSV_ROWS: raise ValueError('CSV exceeds 10000 rows; split into batches')
    for n,row in enumerate(rr[i+1:],i+2):
        if not any(str(v).strip() for v in row): continue
        if len(row)>len(rr[i]) and any(row[len(rr[i]):]): errors.append({'row':n,'error':'Extra columns; check CSV quoting'}); continue
        try: d={k:value(k,row[idx]) for k,idx in m.items() if idx<len(row)}; parsed.append((n,d))
        except ValueError as e: errors.append({'row':n,'error':str(e)})
    if not parsed and not errors: raise ValueError('CSV contains no data rows')
    return parsed,errors

