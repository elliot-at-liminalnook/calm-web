"""Reload the extension under an open page. The stale script must not throw, and once new text
arrives that it cannot check, the page must show the 'click to reload' notice."""
import http.server, os, re, shutil, subprocess, tempfile, threading
import run_browser_test as t
t.HOLD = 14
PAGE = '''<!doctype html><title>reload</title><body><div id="a"><p>Fermentation at 18 degrees instead of 24 slows yeast metabolism, so fewer fusel alcohols form.</p></div>
<script>
const a = document.getElementById('a');
setTimeout(() => a.insertAdjacentHTML('afterend', '<div>' + a.innerHTML + '</div>'), 8000);   // text already judged: only the badge update runs
setTimeout(() => document.body.insertAdjacentHTML('beforeend', '<div>A new paragraph that the stale script has never seen and cannot check any more.</div>'), 10000);
</script></body>'''
name = 'out/reload_page.html'; os.makedirs(t.OUT, exist_ok=True); open(os.path.join(t.HERE, name), 'w').write(PAGE)
os.environ['PAGE'] = name
tmp = tempfile.mkdtemp(prefix='calmweb-ext-'); ext = os.path.join(tmp, 'extension'); shutil.copytree(t.EXT, ext)
with open(os.path.join(ext, 'background.js'), 'a') as f:
    f.write("\nchrome.storage.local.get('once').then(({ once }) => { if (!once) setTimeout(async () => { await chrome.storage.local.set({ once: 1 }); chrome.runtime.reload(); }, 5000); });\n")
t.EXT = ext
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), t.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
profile = tempfile.mkdtemp(prefix='calmweb-')
try: r = t.chromium(profile, '--enable-logging=stderr', '--v=0', '--dump-dom', f'http://127.0.0.1:{srv.server_address[1]}/held')
finally: shutil.rmtree(profile, ignore_errors=True); shutil.rmtree(tmp, ignore_errors=True); srv.shutdown()
errors = [l for l in r.stderr.splitlines() if re.search(r'CONSOLE.*(Uncaught|invalidated)', l)]
notice = 'calm-web-notice' in r.stdout
for e in errors: print('error:', e[-220:])
print('notice shown:', notice, '| leftover greyed-out text:', 'data-calm="pending"' in r.stdout)
print('PASS' if notice and not errors and 'data-calm="pending"' not in r.stdout else 'FAIL')
