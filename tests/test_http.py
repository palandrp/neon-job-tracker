"""End-to-end HTTP contract test against the complete pinned Core checkout."""
import base64, http.client, json, os, pathlib, subprocess, sys, tempfile, unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
PROBE=r'''
import base64,http.client,json,threading,uuid
from neon_core import db,web
from neon_core.config import PRODUCT
db.init()
with db.transaction(True) as c:
    for role in ('admin','editor','viewer'):
        c.execute('INSERT INTO users(id,email,role,password) VALUES(?,?,?,?)',(role,role+'@example.test',role,db.password_hash('synthetic-password-long')))
s=web.Server(('127.0.0.1',0),web.Handler);web.HOST='localhost:'+str(s.server_address[1]);web.ORIGIN='http://'+web.HOST
thread=threading.Thread(target=s.serve_forever,daemon=True);thread.start()
def call(path,body=None,cookie='',csrf=''):
    h={'Host':web.HOST,'Cookie':cookie}
    if body is not None:h.update({'Origin':web.ORIGIN,'Content-Type':'application/json','X-CSRF-Token':csrf})
    conn=http.client.HTTPConnection('127.0.0.1',s.server_address[1],timeout=10)
    try:
        conn.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),h)
        r=conn.getresponse();raw=r.read();headers=dict(r.getheaders());return r.status,json.loads(raw) if headers.get('Content-Type','').startswith('application/json') else raw,headers
    finally:conn.close()
def login(role):
    status,_,headers=call('/api/login',{'email':role+'@example.test','password':'synthetic-password-long'});assert status==200
    cookie=headers['Set-Cookie'].split(';')[0];status,d,_=call('/api/session',cookie=cookie);assert status==200;return cookie,d['user']['csrf']
try:
    assert PRODUCT.SLUG=='neon-job-tracker'
    assert call('/api/state')[0]==401
    assert call('/api/jobs/export')[0]==401
    assert b'/core.js' in call('/')[1] and b'/tracker.css' in call('/')[1]
    assert call('/tracker-icon.svg')[0]==200
    a,ac=login('admin');e,ec=login('editor');v,vc=login('viewer')
    assert call('/api/state',cookie=v)[1]['write']==[]
    d={'table':'jobs','request_id':str(uuid.uuid4()),'values':{'company':'Example','title':'Engineer','url':'https://example.invalid/1'}}
    assert call('/api/record',d,v,vc)[0]==403
    assert call('/api/record',d,e,'bad')[0]==403
    status,j,_=call('/api/record',d,e,ec);assert status==200
    assert call('/api/record',d,e,ec)[1]==j
    upd={'table':'jobs','id':j['id'],'rev':j['rev'],'values':{'status':'Applied','notes':'Synthetic note'}}
    assert call('/api/record',upd,e,ec)[0]==200 and call('/api/record',upd,e,ec)[0]==409
    assert call('/api/jobs/history?id='+j['id'],cookie=e)[0]==403
    assert len(call('/api/jobs/history?id='+j['id'],cookie=a)[1])==2
    assert call('/api/jobs/export',cookie=v)[0]==403
    assert b'example.invalid/1' in call('/api/jobs/export',cookie=e)[1]
    files=[{'name':'jobs.csv','data':base64.b64encode(b'url,verification,notes\nhttps://example.invalid/1,Active,Overwrite\n').decode()}]
    assert call('/api/import/preview',{'files':files},v,vc)[0]==403
    code,p,_=call('/api/import/preview',{'files':files},e,ec);assert code==200 and p['updated']==1
    code,r,_=call('/api/import/apply',{'files':files,'preview_token':p['preview_token']},e,ec);assert code==200 and r['committed']
    j=call('/api/state',cookie=v)[1]['jobs'][0];assert j['notes']=='Synthetic note' and j['verification']=='Active'
    assert call('/api/jobs/bulk',{'items':[{'id':j['id'],'rev':j['rev']}],'values':{'status':'Offer'}},e,ec)[0]==200
    assert call('/api/jobs/bulk',{'items':[{'id':j['id'],'rev':j['rev']}],'values':{'status':'Offer'}},e,ec)[0]==409
    raw=b'%PDF-1.7\nSynthetic CV\n%%EOF\n'
    attach={'job_id':j['id'],'operation':'attach','expected':None,'filename':'Synthetic CV.pdf','data':base64.b64encode(raw).decode()}
    assert call('/api/jobs/resume',attach,v,vc)[0]==403
    assert call('/api/jobs/resume',attach,e,'bad')[0]==403
    code,result,_=call('/api/jobs/resume',attach,e,ec);assert code==200
    cv=result['resume'];assert cv['size']==len(raw)
    assert call('/api/jobs/resume',attach,e,ec)[0]==409
    download='/api/jobs/resume/download?id='+j['id']+'&attachment='+cv['attachment_id']
    assert call(download)[0]==401 and call(download,cookie=v)[0]==403
    code,content,headers=call(download,cookie=e);assert code==200 and content==raw and headers['Content-Disposition'].startswith('attachment;')
    assert call('/api/state',cookie=v)[1]['resumes']=={}
    assert call('/api/state',cookie=e)[1]['resumes'][j['id']]==cv
    remove={'job_id':j['id'],'operation':'remove','expected':cv['attachment_id']}
    assert call('/api/jobs/resume',remove,e,ec)[0]==200
    assert call(download,cookie=e)[0]==404
    with db.transaction() as c:db.check_snapshot(c)
finally:
    s.shutdown();s.server_close();thread.join()
'''
class HTTPTests(unittest.TestCase):
    def test_core_http(self):
        with tempfile.TemporaryDirectory() as d:
            env={**os.environ,'NEON_PRODUCT':'product.product','DATA_DIR':d,'LOCAL_URL':'http://localhost:8080','PUBLIC_URL':'','GOOGLE_CLIENT_ID':'','GOOGLE_CLIENT_SECRET':'','NEON_PRODUCT_STATIC':str(ROOT/'static'),'PYTHONPATH':str(ROOT/'core')+os.pathsep+str(ROOT)}
            result=subprocess.run([sys.executable,'-c',PROBE],cwd=ROOT,env=env,capture_output=True,text=True,timeout=40)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
