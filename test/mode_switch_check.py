"""Switch to allow-list mode while a page is open (as the popup does) and check the page is re-judged.
Also screenshots the popup in allow-list mode to out/popup_allow.png."""
import hashlib, http.server, os, shutil, tempfile, threading
import run_browser_test as t
t.HOLD = 14
tmp = tempfile.mkdtemp(prefix='calmweb-ext-'); ext = os.path.join(tmp, 'extension'); shutil.copytree(t.EXT, ext)
with open(os.path.join(ext, 'background.js'), 'a') as f:
    f.write("\nsetTimeout(async () => { const { settings = {} } = await chrome.storage.local.get('settings'); await chrome.storage.local.set({ settings: { ...settings, filterMode: 'allow' } }); }, 6000);\n")
t.EXT = ext
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), t.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
profile = tempfile.mkdtemp(prefix='calmweb-')
try:
    dom = t.chromium(profile, '--dump-dom', f'http://127.0.0.1:{srv.server_address[1]}/held').stdout
    eid = ''.join(chr(97 + int(c, 16)) for c in hashlib.sha256(os.path.abspath(ext).encode()).hexdigest()[:32])
    t.chromium(profile, f'--screenshot={os.path.join(t.OUT, "popup_allow.png")}', '--window-size=340,1150', f'chrome-extension://{eid}/popup.html')
finally:
    shutil.rmtree(profile, ignore_errors=True); shutil.rmtree(tmp, ignore_errors=True); srv.shutdown()
p = t.Blocks(); p.feed(dom)
bar = [x for s, l, x in p.found if 'not insightful enough' in l]
pending = [x for s, _, x in p.found if s == 'pending']
print('hidden below the bar after the switch:', bar)
print('PASS' if bar and not pending else f'FAIL (pending: {pending})')
