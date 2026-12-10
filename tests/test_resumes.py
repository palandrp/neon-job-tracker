"""Attachment persistence, access control, ETL and schema upgrade."""
import base64
import io
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from contextlib import closing
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'core'), str(ROOT)]
os.environ['NEON_PRODUCT'] = 'product.product'
from neon_core import db
from neon_core.errors import Error
from product import domain, etl, resumes, runtime
from product.resume_schema import SCHEMA

PDF = b'%PDF-1.7\nSynthetic CV\n%%EOF\n'
CSV = b'company,title,url,queue,status,notes\nExample,Engineer,https://example.invalid/1,Targets,Applied,Synthetic note\n'


class ResumeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.old_data, self.old_db = db.DATA, db.DB
        db.DATA = Path(temp.name)
        db.DB = db.DATA / 'neon-job-tracker.sqlite3'
        self.addCleanup(self.reset_db)
        db.init()
        etl.import_bytes(CSV, apply=True)
        with db.transaction() as c:
            self.job = db.rows(c, 'jobs')[0]

    def reset_db(self):
        db.DATA, db.DB = self.old_data, self.old_db

    def payload(self, expected=None, name='Synthetic CV.pdf', raw=PDF):
        return dict(job_id=self.job['id'], operation='attach', expected=expected, filename=name,
                    data=base64.b64encode(raw).decode())

    def attach(self, **kwargs):
        with db.transaction(True) as c:
            return resumes.change(c, 'editor', self.payload(**kwargs))['resume']

    def assert_error(self, status, callback):
        with self.assertRaises(Error) as exc:
            callback()
        self.assertEqual(exc.exception.status, status)

    def test_attach_etl_and_backup(self):
        cv = self.attach()
        with db.transaction() as c:
            self.assertEqual(domain.snapshot(c, 'admin')['resumes'][self.job['id']], cv)
            self.assertEqual(domain.snapshot(c, 'viewer')['resumes'], {})
            self.assertNotIn('content', cv)
            self.assertEqual(db.get(c, 'jobs', self.job['id']), self.job)
            self.assertNotIn(b'Synthetic CV.pdf', domain.export_csv(c))
            events = [r[0] for r in c.execute('SELECT after_json FROM audit WHERE action=\'cv_attach\'')]
            self.assertEqual(len(events), 1)
            self.assertNotIn(base64.b64encode(PDF).decode(), events[0])
        result = etl.import_bytes(b'url,verification,queue\nhttps://example.invalid/1,Expired,Closed / excluded\n', apply=True)
        self.assertEqual(result['updated'], 1)
        backup = db.backup()
        with closing(sqlite3.connect(backup)) as c:
            db.check_snapshot(c)
            self.assertEqual(c.execute('SELECT content FROM job_resumes').fetchone()[0], PDF)
            self.assertEqual(c.execute('SELECT verification,notes FROM jobs').fetchone(), ('Expired', 'Synthetic note'))
        db.init()
        with db.transaction() as c:
            self.assertEqual(resumes.metadata(c, self.job['id']), cv)

    def test_replace_remove_and_stale_token(self):
        cv = self.attach()
        self.assert_error(409, self.attach)
        self.assert_error(400, lambda: self.attach(expected=cv['attachment_id'], raw=b'invalid'))
        with db.transaction() as c:
            self.assertEqual(resumes.metadata(c, self.job['id']), cv)
        other = self.attach(expected=cv['attachment_id'], raw=PDF+b'new')
        self.assertNotEqual(other['attachment_id'], cv['attachment_id'])
        with db.transaction(True) as c:
            payload = dict(job_id=self.job['id'], operation='remove', expected=cv['attachment_id'])
            self.assert_error(409, lambda: resumes.change(c, 'editor', payload))
            payload['expected'] = other['attachment_id']
            self.assertIsNone(resumes.change(c, 'editor', payload)['resume'])
        with db.transaction() as c:
            self.assertIsNone(resumes.metadata(c, self.job['id']))

    def test_file_validation(self):
        for name, data in [('bad.html', PDF), ('../bad.pdf', PDF), ('bad\r\n.pdf', PDF), ('bad.pdf', b''), ('bad.pdf', b'not a pdf'), ('bad.docx', b'PK fake')]:
            with self.subTest(name=name, data=data[:10]):
                self.assert_error(400, lambda: self.attach(name=name, raw=data))
        self.assert_error(413, lambda: self.attach(raw=PDF+b'x'*resumes.MAX_BYTES))
        f = io.BytesIO()
        with zipfile.ZipFile(f, 'w') as z:
            z.writestr('[Content_Types].xml', '<Types/>')
            z.writestr('word/document.xml', '<document/>')
        cv = self.attach(name='Synthetic.docx', raw=f.getvalue())
        self.assertEqual(cv['size'], len(f.getvalue()))

    def test_handler_roles_and_download(self):
        class Handler:
            def __init__(self, role, path='', payload=None):
                self.role, self.path, self.data = role, path, payload
                self.result = None
                self.payload_read = False
            def require(self, c, csrf=False):
                if not self.role:
                    raise Error(401, 'Sign in.')
                return {'role': self.role, 'id': self.role}
            def payload(self, limit):
                self.payload_read = True
                return self.data
            def send(self, *args, **kwargs):
                self.result = args, kwargs
        path = '/api/jobs/resume'
        h = Handler('viewer', payload=self.payload())
        self.assert_error(403, lambda: domain.handle(h, path, 'POST'))
        self.assertFalse(h.payload_read)
        h = Handler('editor', payload=self.payload(name='CV résumé.pdf'))
        self.assertTrue(domain.handle(h, path, 'POST'))
        cv = h.result[0][1]['resume']
        path += '/download'
        url = path+'?'+urlencode({'id': self.job['id'], 'attachment': cv['attachment_id']})
        for role, status in [(None, 401), ('viewer', 403)]:
            self.assert_error(status, lambda: domain.handle(Handler(role, url), path, 'GET'))
        h = Handler('admin', url)
        self.assertTrue(domain.handle(h, path, 'GET'))
        self.assertEqual(h.result[0], (200, PDF, 'application/octet-stream'))
        self.assertIn('filename*=UTF-8', h.result[1]['headers'][0][1])
        other = self.attach(expected=cv['attachment_id'])
        self.assertNotEqual(other['attachment_id'], cv['attachment_id'])
        self.assert_error(404, lambda: domain.handle(Handler('editor', url), path, 'GET'))

    def test_schema_upgrade_and_old_backup_copy(self):
        old = db.DATA / 'legacy.sqlite3'
        with closing(sqlite3.connect(old)) as c:
            c.executescript(db.SCHEMA.replace(SCHEMA, '', 1))
            c.execute('PRAGMA user_version=1')
            c.execute('INSERT INTO jobs('+','.join(self.job)+') VALUES('+','.join('?' for _ in self.job)+')', tuple(self.job.values()))
            c.execute("INSERT INTO users(id,email,role) VALUES('old-admin','old@example.invalid','admin')")
            c.execute("INSERT INTO audit(at,actor,entity,entity_id,action) VALUES('2026-01-01','old-admin','jobs','old','create')")
            c.commit()
        raw = old.read_bytes()
        target = db.DATA / 'converted.sqlite3'
        runtime.prepare_restore(old, target)
        self.assertEqual(old.read_bytes(), raw)
        self.assertTrue(runtime.upgrade(old))
        self.assertFalse(runtime.upgrade(old))
        for path in (old, target):
            with closing(sqlite3.connect(path)) as c:
                c.row_factory = sqlite3.Row
                db.check_snapshot(c)
                self.assertEqual(dict(c.execute('SELECT * FROM jobs').fetchone()), self.job)
                self.assertEqual(c.execute('SELECT id FROM users').fetchone()[0], 'old-admin')
                self.assertEqual(c.execute('SELECT count(*) FROM audit').fetchone()[0], 1)
                self.assertEqual(c.execute('SELECT count(*) FROM job_resumes').fetchone()[0], 0)

    def test_unknown_schema_rejected_without_change(self):
        old = db.DATA / 'unexpected.sqlite3'
        with closing(sqlite3.connect(old)) as c:
            c.executescript('CREATE TABLE unexpected (x TEXT); PRAGMA user_version=1;')
        before = old.read_bytes()
        with self.assertRaises(ValueError):
            runtime.upgrade(old)
        self.assertEqual(old.read_bytes(), before)
