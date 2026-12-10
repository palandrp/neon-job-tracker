"""Browser smoke: Core login, product wordmark, CSV preview, tracking and views."""
import os, pathlib, sys, tempfile, threading
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'core'),str(ROOT)]
from playwright.sync_api import sync_playwright, expect
with tempfile.TemporaryDirectory() as folder:
    os.environ.update(NEON_PRODUCT='product.product',DATA_DIR=folder,LOCAL_URL='http://localhost:8080',PUBLIC_URL='',GOOGLE_CLIENT_ID='',GOOGLE_CLIENT_SECRET='',NEON_PRODUCT_STATIC=str(ROOT/'static'))
    from neon_core import db,web
    db.init()
    with db.transaction(True) as c:c.execute('INSERT INTO users(id,email,role,password) VALUES(?,?,?,?)',('admin','admin@example.test','admin',db.password_hash('synthetic-password-long')))
    server=web.Server(('127.0.0.1',0),web.Handler);web.HOST='localhost:'+str(server.server_address[1]);web.ORIGIN='http://'+web.HOST
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True);page=browser.new_page(viewport={'width':1440,'height':1000})
            page.goto(web.ORIGIN);expect(page.locator('[data-jt-brand] .jt-wordmark')).to_contain_text('NEON//')
            page.get_by_placeholder('Email').fill('admin@example.test');page.get_by_placeholder('Password').fill('synthetic-password-long');page.get_by_role('button',name='Sign in').click()
            expect(page.get_by_text('No jobs yet')).to_be_visible();page.get_by_role('button',name='Import CSV').click()
            page.locator('#jt-file').set_input_files({'name':'synthetic.csv','mimeType':'text/csv','buffer':b'company,title,url,queue\nExample,Engineer,https://example.invalid/1,Targets\n'})
            with page.expect_response(lambda r: r.url.endswith('/api/import/preview') and r.request.method=='POST') as preview:
                page.locator('[data-jt-preview]').click()
            assert preview.value.ok and preview.value.json()['inserted']==1
            expect(page.get_by_text('Preview — data unchanged.')).to_be_visible()
            with page.expect_response(lambda r: r.url.endswith('/api/import/apply') and r.request.method=='POST') as applied:
                page.locator('[data-jt-apply]').click()
            assert applied.value.ok and applied.value.json()['committed']
            expect(page.get_by_role('button',name='Details')).to_be_visible();page.get_by_role('button',name='Details').click();page.get_by_role('button',name='Track application').click();page.locator('#field-notes').fill('Synthetic note');page.locator('#field-status').select_option('Applied');page.get_by_role('button',name='Save',exact=True).click()
            expect(page.locator('#modal')).not_to_be_visible();page.get_by_role('button',name='Details').click();expect(page.get_by_text('Synthetic note',exact=True)).to_be_visible()
            cv=b'%PDF-1.7\nSynthetic CV\n%%EOF\n'
            page.locator('#jt-resume-file').set_input_files({'name':'synthetic-cv.pdf','mimeType':'application/pdf','buffer':cv})
            with page.expect_response(lambda r: r.url.endswith('/api/jobs/resume') and r.request.method=='POST') as attached:
                page.get_by_role('button',name='Attach',exact=True).click()
            assert attached.value.ok
            expect(page.get_by_role('link',name='synthetic-cv.pdf')).to_be_visible()
            with page.expect_download() as download:
                page.get_by_role('link',name='synthetic-cv.pdf').click()
            assert download.value.path().read_bytes()==cv
            page.get_by_role('button',name='Close',exact=True).click()
            expect(page.locator('.jt-cv-badge')).to_have_count(1)
            page.locator('[data-jt-view="cards"]').click();expect(page.locator('.job-card')).to_have_count(1);page.locator('[data-jt-view="board"]').click();expect(page.locator('.board')).to_be_visible();expect(page.locator('[data-jt-brand] .jt-mark')).to_be_visible()
            browser.close()
    finally:server.shutdown();server.server_close();thread.join()
