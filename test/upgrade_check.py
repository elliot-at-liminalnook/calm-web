"""Run an old build, then swap in the current build at the same path and profile, and
screenshot the popup: the rules box should gain the newer default rules.
Usage: upgrade_check.py <old background.js> <old questions.json>"""
import hashlib, http.server, os, shutil, sys, tempfile, threading
import run_browser_test as t

old_bg, old_q = map(os.path.abspath, sys.argv[1:3])
cur = os.path.abspath(t.EXT)
tmp = os.path.realpath(tempfile.mkdtemp(prefix='calmweb-ext-'))
ext = os.path.join(tmp, 'extension'); shutil.copytree(cur, ext)
shutil.copy(old_bg, os.path.join(ext, 'background.js')); shutil.copy(old_q, os.path.join(ext, 'questions.json'))
# Chromium caches the worker script per version, so the old build needs an older version number.
import re
mf = os.path.join(ext, 'manifest.json'); m = open(mf).read()
open(mf, 'w').write(re.sub(r'"version": "[^"]+"', '"version": "0.0.1"', m))
t.EXT = ext; t.HOLD = 8
ext_id = ''.join(chr(ord('a') + int(c, 16)) for c in hashlib.sha256(ext.encode()).hexdigest()[:32])
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), t.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_address[1]}/held'
profile = tempfile.mkdtemp(prefix='calmweb-')

def popup(name):
    # tall rules box so every rule is visible in the screenshot
    p = os.path.join(ext, 'popup.html'); s = open(p).read(); open(p, 'w').write(s.replace('rows="4"', 'rows="26"'))
    t.chromium(profile, f'--screenshot={os.path.join(t.OUT, name)}', '--window-size=340,1150', '--virtual-time-budget=4000', f'chrome-extension://{ext_id}/popup.html')

def load(label):
    p = t.Blocks(); p.feed(t.chromium(profile, '--dump-dom', url).stdout)
    print(label, 'hidden:', sum(s == 'hidden' for s, _, _ in p.found))
try:
    load('old build'); popup('popup-old.png')
    for f in ('background.js', 'questions.json', 'manifest.json'): shutil.copy(os.path.join(cur, f), ext)
    # Swapping files on disk leaves Chromium's cached worker in place; the Reload button does not.
    # Drop the cached script and registration to mimic Reload. chrome.storage is kept.
    for d in ('Service Worker',): shutil.rmtree(os.path.join(profile, 'Default', d), ignore_errors=True)
    import json
    for pf in ('Preferences', 'Secure Preferences'):
        f = os.path.join(profile, 'Default', pf)
        if os.path.exists(f):
            j = json.load(open(f)); e = j.get('extensions', {}).get('settings', {}).get(ext_id, {})
            e.pop('service_worker_registration_info', None); e.pop('serviceworkerevents', None); json.dump(j, open(f, 'w'))
    load('new build'); popup('popup-new.png')
finally:
    shutil.rmtree(profile, ignore_errors=True); shutil.rmtree(tmp, ignore_errors=True); srv.shutdown()
