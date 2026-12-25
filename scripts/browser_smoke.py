"""Chromium UI test using offline HTML and a fetch bridge to local FastAPI; service worker not exercised."""
import os, subprocess, sys, time, urllib.request, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]
url='http://127.0.0.1:8765'
env={**os.environ,'PYTHONPATH':str(ROOT/'backend'),'APP_MODE':'demo','CLASSIFIER':'fixture','GRAPH_ENGINE':'python','PROTOCOL_REPOSITORY':'json'}
with open(ROOT/'docs/browser-server.log','w') as log:
    proc=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8765','--no-access-log'],cwd=ROOT,env=env,stdout=log,stderr=log)
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen(url+'/api/health',timeout=1) as r:
                    if r.status==200: break
            except OSError: time.sleep(.15)
        else: raise RuntimeError('API not started')
        def bridge(path, method, body):
            import json
            req=urllib.request.Request(url+path,data=body.encode() if body else None,method=method,headers={'Content-Type':'application/json'})
            try:
                with urllib.request.urlopen(req,timeout=5) as r:
                    raw=r.read(); return {'status':r.status,'data':json.loads(raw) if raw else None}
            except urllib.error.HTTPError as e:
                return {'status':e.code,'data':None}
        with sync_playwright() as p:
            executable=shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome')
            browser=p.chromium.launch(executable_path=executable,headless=True,args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':390,'height':844},device_scale_factor=1,is_mobile=True,has_touch=True)
            errors=[];page.on('pageerror',lambda e:(errors.append(str(e)),print('PAGE ERROR:',e,flush=True)))
            page.set_content('<html lang="fr"><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body><div id="root"></div></body></html>'); page.add_style_tag(path=str(ROOT/'frontend/public/style.css')); page.expose_function('apiBridge',bridge); page.evaluate("() => { window.fetch = async (path, opts={}) => {const r=await window.apiBridge(path,opts.method||'GET',opts.body||null);return {ok:r.status>=200&&r.status<300,status:r.status,json:async()=>r.data};}; }"); [page.add_script_tag(path=str(ROOT/'frontend/public'/x)) for x in ['vendor/react.production.min.js','vendor/react-dom.production.min.js','app.js']]; expect(page.get_by_text('Simulation uniquement')).to_be_visible(); expect(page.get_by_label('Message')).to_be_enabled(); expect(page.get_by_text('141 · SAMU')).to_be_visible()
            page.screenshot(path=str(ROOT/'docs/ui-start.png'),full_page=True)
            page.get_by_label('Message').fill('Un adulte saigne abondamment du bras');page.get_by_role('button',name='Envoyer').click()
            expect(page.locator('.current').get_by_text('La scène est-elle sûre pour vous ?')).to_be_visible()
            page.get_by_label('Message').fill('oui');page.get_by_role('button',name='Envoyer').click();expect(page.get_by_text('Interprétation proposée :')).to_be_visible();page.get_by_role('button',name='Confirmer').click()
            for question in ['La personne est-elle adulte ?', 'La personne est-elle consciente et respire-t-elle normalement ?', 'Le saignement externe est-il important, visible et accessible ?', "Confirmez-vous qu'aucun objet n'est fiché dans la plaie ?"]:
                expect(page.locator('.current').get_by_text(question,exact=True)).to_be_visible();page.get_by_role('button',name='Oui',exact=True).click()
            expect(page.get_by_text('CONSIGNE DE SIMULATION')).to_be_visible();expect(page.get_by_text('pressure · 0.2-demo · brouillon')).to_be_visible()
            page.screenshot(path=str(ROOT/'docs/ui-guidance.png'),full_page=True)
            page.get_by_role('button',name='Simuler l’appel / suspendre').click();expect(page.get_by_text('Appel simulé : le guidage est suspendu. Priorité aux professionnels.')).to_be_visible();expect(page.get_by_text('CONSIGNE DE SIMULATION')).to_have_count(0)
            page.get_by_role('button',name='Reprendre sans guidage professionnel').click();expect(page.get_by_label('Message')).to_be_enabled()
            page.get_by_label('Message').fill('Il ne respire plus');page.get_by_role('button',name='Envoyer').click();expect(page.locator('.current').get_by_text('Contactez les secours et suivez leurs consignes. Aucun geste spécifique n’est proposé.')).to_be_visible()
            page.get_by_role('button',name='Nouvelle session').click();expect(page.get_by_label('Message')).to_be_enabled()
            # Simulate a delayed HTTP response that has already committed server-side.
            page.evaluate("""() => {const old=window.fetch;window.held=false;window.fetch=async(path,opts={})=>{const r=await old(path,opts);if(opts.body&&JSON.parse(opts.body).action==='message'){window.held=true;await new Promise(resolve=>window.releaseResponse=resolve);}return r;};}""")
            page.get_by_label('Message').fill('Un adulte saigne abondamment du bras');page.get_by_role('button',name='Envoyer').click()
            page.wait_for_function('window.held === true')
            page.get_by_role('button',name='Simuler l’appel / suspendre').click()
            expect(page.get_by_text('Appel simulé : le guidage est suspendu. Priorité aux professionnels.')).to_be_visible()
            page.evaluate('window.releaseResponse()');page.wait_for_timeout(150)
            expect(page.get_by_role('button',name='Reprendre sans guidage professionnel')).to_be_enabled()
            expect(page.locator('.instruction')).to_have_count(0)
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors, errors
            browser.close()
        print('PASS: Chromium mobile viewport; full path; confirmation; pause/resume; unsupported scenario; reset; late response ignored after pause; offline fetch bridge to real local API; no JS errors; no horizontal overflow.')
    finally:
        proc.terminate();proc.wait(timeout=10)
