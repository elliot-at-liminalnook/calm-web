"""End-to-end check: load test/demo.html in headless Chromium with the extension, then
dump the DOM and a screenshot once verdicts have had time to land.

The page is held open by an image that the local server answers slowly, so Chromium's
--dump-dom / --screenshot (which fire at load) see the settled page."""
import http.server, os, re, shutil, subprocess, sys, tempfile, threading, time
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
EXT = os.path.join(HERE, '..', 'extension')
OUT = os.path.join(HERE, 'out')
HOLD = float(os.environ.get('HOLD', '5'))

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k): super().__init__(*a, directory=HERE, **k)
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path.startswith('/slow'):
            time.sleep(HOLD)
            self.send_response(204); self.end_headers(); return
        if self.path.startswith('/framed'):  # top page on 'localhost' embedding the demo from 127.0.0.1
            port = self.server.server_address[1]
            data = f'<!doctype html><title>framed</title><p>Top page paragraph that is long enough to be judged by the extension.</p><iframe src="http://127.0.0.1:{port}/held" width="700" height="900"></iframe>'.encode()
            self.send_response(200); self.send_header('Content-Type', 'text/html'); self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data); return
        if self.path.startswith('/held'):
            body = open(os.path.join(HERE, os.environ.get('PAGE', 'demo.html')), encoding='utf-8').read().replace('</body>', '<img src="/slow" width="0" height="0" alt=""></body>')
            data = body.encode()
            self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data); return
        super().do_GET()

class Blocks(HTMLParser):
    """Collects (state, label, text) for every element carrying data-calm."""
    def __init__(self): super().__init__(); self.stack = []; self.found = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'img':
            if a.get('data-calm'): self.found.append((a['data-calm'], a.get('data-calm-label') or '', 'IMG ' + (a.get('src') or '')))
            return
        if 'data-calm-post' in a: self.found.append(('POST:' + a['data-calm-post'], '', tag))
        self.stack.append([tag, a.get('data-calm'), a.get('data-calm-label'), ''])
    def handle_data(self, data):
        if self.stack: self.stack[-1][3] += data
    def handle_endtag(self, tag):
        while self.stack:
            t, state, label, text = self.stack.pop()
            if state: self.found.append((state, label or '', ' '.join(text.split())))
            if t == tag: break

if os.environ.get('MODE') == 'allow':  # same extension, with allow-list mode as the default
    _src = EXT
    EXT = os.path.join(tempfile.mkdtemp(prefix='calmweb-allow-'), 'extension')
    shutil.copytree(_src, EXT)
    import atexit; atexit.register(shutil.rmtree, os.path.dirname(EXT), True)
    _p = os.path.join(EXT, 'content.js'); _s = open(_p, encoding='utf-8').read()
    assert "filterMode: 'block'," in _s
    open(_p, 'w', encoding='utf-8').write(_s.replace("filterMode: 'block',", "filterMode: 'allow',", 1))

def chromium(profile, *args):
    cmd = ['chromium', '--headless=new', '--no-first-run', '--disable-gpu', '--hide-scrollbars',
           f'--user-data-dir={profile}', f'--load-extension={os.path.abspath(EXT)}',
           '--disable-features=DisableLoadExtensionCommandLineSwitch',
           '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost, EXCLUDE generativelanguage.googleapis.com', '--window-size=760,3000', *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=90)

def main():
    os.makedirs(OUT, exist_ok=True)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{srv.server_address[1]}/held'
    profile = tempfile.mkdtemp(prefix='calmweb-')
    try:
        dom = chromium(profile, '--dump-dom', url).stdout
        shot = os.path.join(OUT, 'demo.png')
        chromium(profile, f'--screenshot={shot}', url)
    finally:
        shutil.rmtree(profile, ignore_errors=True)
        srv.shutdown()
    open(os.path.join(OUT, 'demo.dom.html'), 'w', encoding='utf-8').write(dom)
    p = Blocks(); p.feed(dom)
    if not p.found:
        sys.exit('No data-calm attributes in the DOM: the extension did not run.\n' + dom[:400])
    for state, label, text in p.found:
        print(f'{state:8} | {label[:34]:34} | {text[:78]}')
    counts = {}
    for s, _, _ in p.found: counts[s] = counts.get(s, 0) + 1
    print(counts, '| screenshot:', shot if os.path.exists(shot) else 'MISSING')

if __name__ == '__main__':
    main()
