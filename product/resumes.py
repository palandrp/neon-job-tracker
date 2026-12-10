"""Private, per-job CV attachments. Only metadata enters state and audit."""
import base64
import binascii
import io
import unicodedata
import zipfile
from urllib.parse import parse_qs, quote, urlsplit

from neon_core import access, db
from neon_core.errors import Error

MAX_BYTES = 5 * 1024 * 1024
MAX_BODY = 4 * ((MAX_BYTES + 2) // 3) + 4096
META = 'job_id,attachment_id,filename,size,uploaded_at'


def allowed(role):
    return 'jobs' in access.WRITE[role]


def metadata(c, ident):
    row = c.execute(f'SELECT {META} FROM job_resumes WHERE job_id=?', (ident,)).fetchone()
    return dict(row) if row else None


def snapshot(c, role):
    if not allowed(role):
        return {}
    return {r['job_id']: dict(r) for r in c.execute(f'SELECT {META} FROM job_resumes')}


def decode(filename, encoded):
    if (not isinstance(filename, str) or not 1 <= len(filename) <= 200
            or len(filename.encode('utf-8', errors='replace')) > 600
            or filename != filename.strip() or filename in ('.', '..')
            or '/' in filename or '\\' in filename
            or any(unicodedata.category(ch).startswith('C') for ch in filename)):
        raise Error(400, 'Invalid CV filename.')
    if not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_BYTES + 2) // 3):
        raise Error(413, 'CV exceeds 5 MiB.')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise Error(400, 'Invalid CV encoding.') from None
    if not 0 < len(raw) <= MAX_BYTES:
        raise Error(400, 'CV must be nonempty and at most 5 MiB.')
    if filename.lower().endswith('.pdf') and raw.startswith(b'%PDF-'):
        return raw
    if filename.lower().endswith('.docx'):
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                entries = archive.infolist()
                names = {entry.filename for entry in entries}
                if (len(entries) <= 1000 and len(names) == len(entries)
                        and {'[Content_Types].xml', 'word/document.xml'} <= names
                        and not any(n.lower().endswith('vbaproject.bin') for n in names)
                        and sum(e.file_size for e in entries) <= 64 * 1024 * 1024
                        and not any(e.flag_bits & 1 for e in entries)):
                    return raw
        except (zipfile.BadZipFile, ValueError, NotImplementedError):
            pass
    raise Error(400, 'Choose a PDF or DOCX file.')


def change(c, actor, payload):
    if not isinstance(payload, dict):
        raise Error(400, 'Invalid CV request.')
    op = payload.get('operation')
    fields = {'job_id', 'operation', 'expected'}
    if op not in ('attach', 'remove') or set(payload) != (fields | {'filename', 'data'} if op == 'attach' else fields):
        raise Error(400, 'Invalid CV request.')
    ident, expected = payload['job_id'], payload['expected']
    if not isinstance(ident, str) or not ident or (expected is not None and not isinstance(expected, str)):
        raise Error(400, 'Invalid CV identifier.')
    if not db.get(c, 'jobs', ident):
        raise Error(404, 'Job not found.')
    old = metadata(c, ident)
    if expected != (old['attachment_id'] if old else None):
        raise Error(409, 'CV changed. Refresh and retry.')
    if op == 'remove':
        if not old:
            raise Error(404, 'No CV attached.')
        c.execute('DELETE FROM job_resumes WHERE job_id=?', (ident,))
        new = None
    else:
        raw = decode(payload['filename'], payload['data'])
        c.execute('INSERT INTO job_resumes VALUES(?,?,?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET '
                  'attachment_id=excluded.attachment_id,filename=excluded.filename,size=excluded.size,'
                  'uploaded_at=excluded.uploaded_at,content=excluded.content',
                  (ident, db.uid(), payload['filename'], len(raw), db.now(), raw))
        new = metadata(c, ident)
    db.audit(c, actor, 'jobs', ident, 'cv_' + ('remove' if op == 'remove' else 'replace' if old else 'attach'), old, new)
    return {'resume': new}


def handle(h, path, method):
    if path == '/api/jobs/resume' and method == 'POST':
        # Authenticate before reading a potentially large body; recheck inside the write transaction.
        with db.transaction() as c:
            if not allowed(h.require(c, True)['role']):
                raise Error(403, 'Insufficient permissions.')
        payload = h.payload(MAX_BODY)
        with db.transaction(True) as c:
            user = h.require(c, True)
            if not allowed(user['role']):
                raise Error(403, 'Insufficient permissions.')
            result = change(c, user['id'], payload)
        h.send(200, result)
        return True
    if path == '/api/jobs/resume/download' and method == 'GET':
        query = parse_qs(urlsplit(h.path).query)
        ident, token = query.get('id', [''])[0], query.get('attachment', [''])[0]
        with db.transaction() as c:
            if not allowed(h.require(c)['role']):
                raise Error(403, 'Insufficient permissions.')
            row = c.execute('SELECT filename,content FROM job_resumes WHERE job_id=? AND attachment_id=?', (ident, token)).fetchone()
            if not row:
                raise Error(404, 'CV not found. Refresh the job.')
        # Treat the upload as opaque bytes. Never render a CV inline on the application origin.
        name = row['filename']
        fallback = 'resume.pdf' if name.lower().endswith('.pdf') else 'resume.docx'
        disposition = f'attachment; filename="{fallback}"; filename*=UTF-8\'\'{quote(name, safe="")}'
        h.send(200, row['content'], 'application/octet-stream', headers=[('Content-Disposition', disposition)])
        return True
    return False
