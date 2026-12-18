"""Two more headless checks: (1) the page as it looks at load, before verdicts arrive;
(2) the popup renders and reads its state."""
import hashlib, os, shutil, tempfile, threading, http.server
import run_browser_test as t

t.HOLD = 0.02
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), t.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_address[1]}/held'
ext = os.path.realpath(t.EXT)
ext_id = ''.join(chr(ord('a') + int(c, 16)) for c in hashlib.sha256(ext.encode()).hexdigest()[:32])
profile = tempfile.mkdtemp(prefix='calmweb-')
try:
    dom = t.chromium(profile, '--dump-dom', url).stdout
    p = t.Blocks(); p.feed(dom)
    counts = {}
    for s, _, _ in p.found: counts[s] = counts.get(s, 0) + 1
    print('states at load (before verdicts):', counts)
    t.chromium(profile, f'--screenshot={os.path.join(t.OUT, "at-load.png")}', url)
    r = t.chromium(profile, f'--screenshot={os.path.join(t.OUT, "popup.png")}', '--window-size=320,560', '--virtual-time-budget=4000',
                   f'chrome-extension://{ext_id}/popup.html')
    pd = t.chromium(profile, '--dump-dom', '--virtual-time-budget=4000', f'chrome-extension://{ext_id}/popup.html').stdout
    import re
    print('popup status:', re.search(r'id="status">(.*?)<', pd, re.S).group(1) if 'id="status"' in pd else pd[:300])
    print('popup keymsg:', re.search(r'id="keymsg"[^>]*>(.*?)<', pd, re.S).group(1) if 'keymsg' in pd else '')
    print('popup usage :', re.search(r'id="usage"[^>]*>(.*?)<', pd, re.S).group(1) if 'usage' in pd else '')
finally:
    shutil.rmtree(profile, ignore_errors=True); srv.shutdown()
