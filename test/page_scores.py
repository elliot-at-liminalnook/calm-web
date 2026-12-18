"""Run the extension on a saved page and print every judged block with its scores.
Usage: page_scores.py <page under test/> [seconds]"""
import http.server, os, re, shutil, sys, tempfile, threading, html
os.environ['PAGE'] = sys.argv[1]
import run_browser_test as t
t.HOLD = float(sys.argv[2]) if len(sys.argv) > 2 else 14
tmp = tempfile.mkdtemp(prefix='calmweb-ext-'); ext = os.path.join(tmp, 'extension'); shutil.copytree(t.EXT, ext)
p = os.path.join(ext, 'content.js'); s = open(p).read()
hook = "    let label = decide(v, st.img);"
assert hook in s
open(p, 'w').write(s.replace(hook, "    el.setAttribute('data-scores', (v.error || v.map((x) => x.toFixed(2)).join(' ')) + ' ## ' + (st.img ? 'IMG' : ownText(el).slice(0, 110)));\n" + hook, 1))
t.EXT = ext
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), t.Handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
profile = tempfile.mkdtemp(prefix='calmweb-')
try: dom = t.chromium(profile, '--dump-dom', f'http://127.0.0.1:{srv.server_address[1]}/held').stdout
finally: shutil.rmtree(profile, ignore_errors=True); shutil.rmtree(tmp, ignore_errors=True); srv.shutdown()
print('neg sub ui con loaded | rules...')
for tag in re.findall(r'<[a-zA-Z][^>]*data-scores="[^"]*"[^>]*>', dom):
    st = re.search(r'data-calm="([^"]*)"', tag); sc = html.unescape(re.search(r'data-scores="([^"]*)"', tag).group(1))
    print(f"{st.group(1) if st else '?':11} {sc}")
