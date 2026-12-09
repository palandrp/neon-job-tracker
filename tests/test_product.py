"""Product integration against the pinned NEON Core implementation."""
import base64, csv, io, json, os, pathlib, sqlite3, sys, tempfile, unittest, uuid
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'core'))
sys.path.insert(0,str(ROOT))
os.environ['NEON_PRODUCT']='product.product'
from neon_core import db, import_ui
from neon_core.errors import Error
from product import domain, etl, cli
from product.fields import FIELDS, NUM

CSV=b'company,title,url,queue,status,notes\nExample,Engineer,https://example.invalid/1,Targets,Applied,Initial\n'

class ProductTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.old_data,self.old_db=db.DATA,db.DB
        db.DATA=pathlib.Path(self.temp.name);db.DB=db.DATA/'neon-job-tracker.sqlite3';db.init()
        self.addCleanup(self.reset_db)
    def reset_db(self):db.DATA,db.DB=self.old_data,self.old_db
    def jobs(self):
        with db.transaction() as c:return db.rows(c,'jobs')
    def test_schema_and_backup(self):
        with db.transaction() as c:db.check_snapshot(c)
        p=db.backup()
        with sqlite3.connect(p) as c:db.check_snapshot(c)
    def test_preview_and_repeat(self):
        p=etl.import_bytes(CSV);self.assertEqual(p['inserted'],1);self.assertFalse(self.jobs())
        self.assertEqual(etl.import_bytes(CSV,apply=True,expected_revision=p['revision'],backup=True)['inserted'],1)
        self.assertEqual(etl.import_bytes(CSV,apply=True)['unchanged'],1)
        self.assertEqual(len(self.jobs()),1)
    def test_local_fields_preserved_and_partial_update(self):
        etl.import_bytes(CSV,apply=True);j=self.jobs()[0]
        with db.transaction(True) as c:domain.write_job(c,{'notes':'Private note','pinned':1},'editor',j)
        p=etl.import_bytes(b'url,verification,notes,pinned\nhttps://example.invalid/1,Active,External,0\n',apply=True)
        self.assertEqual(p['updated'],1);j=self.jobs()[0];self.assertEqual((j['notes'],j['pinned'],j['verification']),('Private note',1,'Active'))
    def test_import_rollback_and_stale_preview(self):
        p=etl.import_bytes(CSV)
        with self.assertRaises(ValueError):etl.import_bytes(CSV+b'Example,Another,not-a-url,Targets,Applied,\n',apply=True)
        self.assertFalse(self.jobs());etl.import_bytes(CSV,apply=True)
        with self.assertRaises(ValueError):etl.import_bytes(CSV,apply=True,expected_revision=p['revision'])
    def test_browser_token_and_user_binding(self):
        f=[{'name':'jobs.csv','data':base64.b64encode(CSV).decode()}];p=import_ui.run(f,'a',lambda c:None)
        with self.assertRaises(ValueError):import_ui.run(f,'b',lambda c:None,p['preview_token'])
        self.assertEqual(import_ui.run(f,'a',lambda c:None,p['preview_token'])['inserted'],1)
        with self.assertRaises(ValueError):import_ui.run(f,'a',lambda c:None,p['preview_token'])
    def test_browser_import_bom_batch_with_blank_tracking_fields(self):
        etl.import_bytes(CSV,apply=True)
        job=self.jobs()[0]
        with db.transaction(True) as c:domain.write_job(c,{'notes':'Keep note','pinned':1},'editor',job)
        raw=('\ufeffcompany,title,url,queue,technology,status,notes,pinned\n'
             'Example,Engineer,https://example.invalid/1,Targets,"Linux, Docker",,,\n'
             'Another,Operator,https://example.invalid/2,Targets,Ansible,,,\n').encode('utf-8')
        files=[{'name':'jobs.csv','data':base64.b64encode(raw).decode()}]
        preview=import_ui.run(files,'a',lambda c:None)
        self.assertEqual((preview['inserted'],preview['updated'],preview['committed']),(1,1,False))
        self.assertEqual(len(self.jobs()),1)
        result=import_ui.run(files,'a',lambda c:None,preview['preview_token'])
        self.assertEqual((result['inserted'],result['updated'],result['committed']),(1,1,True))
        old=next(j for j in self.jobs() if j['id']==job['id'])
        self.assertEqual((old['notes'],old['pinned'],old['status'],old['technology']),('Keep note',1,'Applied','Linux, Docker'))
        preview=import_ui.run(files,'a',lambda c:None)
        self.assertEqual(preview['unchanged'],2)
        self.assertEqual(import_ui.run(files,'a',lambda c:None,preview['preview_token'])['unchanged'],2)
        self.assertEqual(len(self.jobs()),2)
    def test_bulk_rollback(self):
        etl.import_bytes(CSV,apply=True);j=self.jobs()[0]
        with self.assertRaises(Error):
            with db.transaction(True) as c:domain.bulk(c,'editor',[{'id':j['id'],'rev':j['rev']},{'id':'missing','rev':1}],{'status':'Offer'})
        self.assertEqual(self.jobs()[0]['status'],'Applied')
    def test_id_conflict(self):
        etl.import_bytes(CSV,apply=True)
        with self.assertRaises(ValueError):etl.import_bytes(b'job_id,url,company,title\nother,https://example.invalid/1,Example,Engineer\n',apply=True)
    def test_export_roundtrip(self):
        etl.import_bytes(CSV,apply=True)
        with db.transaction() as c:raw=domain.export_csv(c)
        self.assertEqual(etl.import_bytes(raw,apply=True)['unchanged'],1)
    def test_legacy_migration(self):
        p=db.DATA/'tracker.sqlite3';cols=','.join(f'{k} INTEGER' if k in NUM else f"{k} TEXT NOT NULL DEFAULT ''" for k in FIELDS)
        with sqlite3.connect(p) as c:
            c.executescript(f"CREATE TABLE jobs(job_id TEXT PRIMARY KEY,url_key TEXT UNIQUE,{cols},created_at TEXT,updated_at TEXT,source_updated_at TEXT,revision INTEGER);CREATE TABLE events(id INTEGER PRIMARY KEY,job_id TEXT,at TEXT,kind TEXT,detail TEXT);CREATE TABLE imports(id INTEGER PRIMARY KEY,at TEXT,filename TEXT,summary TEXT);PRAGMA user_version=1;")
            c.execute("INSERT INTO jobs(job_id,url_key,company,title,url,queue,status,notes,pinned,created_at,updated_at,source_updated_at,revision) VALUES('old','//example.invalid/1','Example','Engineer','https://example.invalid/1','Targets','Applied','Legacy note',1,'2026-01-01','2026-01-01','2026-01-01',7)")
            c.execute("INSERT INTO events VALUES(1,'old','2026-01-01','created','{}')");c.execute("INSERT INTO imports VALUES(1,'2026-01-01','jobs.csv','{}')")
        before=p.read_bytes();self.assertEqual(cli.migrate(p),{'jobs':1,'events':1,'imports':1});self.assertEqual(cli.migrate(p),{'already_migrated':True});self.assertEqual(p.read_bytes(),before)
        j=self.jobs()[0];self.assertEqual((j['id'],j['rev'],j['notes']),('old',7,'Legacy note'))
        with db.transaction() as c:db.check_snapshot(c);self.assertEqual(c.execute("SELECT count(*) FROM audit WHERE entity='jobs'").fetchone()[0],1)
    def test_records_rbac_and_revision(self):
        with db.transaction(True) as c:
            for role in ('editor','viewer'):c.execute('INSERT INTO users(id,email,role) VALUES(?,?,?)',(role,role+'@example.test',role))
        class Handler:
            def __init__(self,role,payload):self.role=role;self.data=payload;self.result=None
            def payload(self):return self.data
            def require(self,c,csrf=False):return {'id':self.role,'role':self.role}
            def send(self,status,result):self.result=result
        payload={'table':'jobs','request_id':str(uuid.uuid4()),'values':{'company':'Example','title':'Engineer','url':'https://example.invalid/1'}}
        with self.assertRaises(Error) as e:domain.handle(Handler('viewer',payload),'/api/record','POST')
        self.assertEqual(e.exception.status,403)
        h=Handler('editor',payload);domain.handle(h,'/api/record','POST');j=h.result
        replay=Handler('editor',payload);domain.handle(replay,'/api/record','POST');self.assertEqual(j,replay.result)
        edit={'table':'jobs','id':j['id'],'rev':j['rev'],'values':{'status':'Applied'}}
        domain.handle(Handler('editor',edit),'/api/record','POST')
        with self.assertRaises(Error) as e:domain.handle(Handler('editor',edit),'/api/record','POST')
        self.assertEqual(e.exception.status,409)
        self.assertTrue(self.jobs()[0]['applied_at'])
