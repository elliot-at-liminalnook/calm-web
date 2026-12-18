"""A paused top page ('localhost') embeds the demo from another host (127.0.0.1).
Nothing in the frame may be filtered. Uses a temp copy of the extension whose default
pause list includes localhost, since settings can't be set from outside the browser."""
import http.server, os, shutil, tempfile, threading
import run_browser_test as t

tmp = tempfile.mkdtemp(prefix='calmweb-ext-')
ext = os.path.join(tmp, 'extension'); shutil.copytree(t.EXT, ext)
p = os.path.join(ext, 'content.js'); s = open(p).read()
assert "pausedSites: ['mail.google.com'" in s
open(p, 'w').write(s.replace("pausedSites: ['mail.google.com'", "pausedSites: ['localhost', 'mail.google.com'"))
t.EXT = ext; t.HOLD = 8
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), t.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
profile = tempfile.mkdtemp(prefix='calmweb-')
shot = os.path.join(t.OUT, 'framed-paused.png')
try:
    r = t.chromium(profile, f'--screenshot={shot}', '--window-size=760,1000', f'http://localhost:{srv.server_address[1]}/framed')
    print('screenshot', shot, os.path.exists(shot)); print(r.stderr[-400:] if not os.path.exists(shot) else '')
finally:
    shutil.rmtree(profile, ignore_errors=True); shutil.rmtree(tmp, ignore_errors=True); srv.shutdown()
