"""Load the demo page three times in one browser profile (restarting Chromium each time),
then read the popup's usage line. Loads 2 and 3 should be served from the on-disk cache."""
import hashlib, http.server, os, re, shutil, tempfile, threading
import run_browser_test as t

srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), t.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_address[1]}/held'
ext_id = ''.join(chr(ord('a') + int(c, 16)) for c in hashlib.sha256(os.path.realpath(t.EXT).encode()).hexdigest()[:32])
profile = tempfile.mkdtemp(prefix='calmweb-')
try:
    for i in range(3):
        p = t.Blocks(); p.feed(t.chromium(profile, '--dump-dom', url).stdout)
        counts = {}
        for s, _, _ in p.found: counts[s] = counts.get(s, 0) + 1
        print(f'load {i + 1}:', counts)
    shot = os.path.join(t.OUT, 'popup.png')
    t.chromium(profile, f'--screenshot={shot}', '--window-size=320,600', '--virtual-time-budget=4000', f'chrome-extension://{ext_id}/popup.html')
    print('popup screenshot:', shot)
finally:
    shutil.rmtree(profile, ignore_errors=True); srv.shutdown()
