"""Like upgrade_check.py, but prints stored rules and which worker build is running."""
import re, sys, runpy, os
import run_browser_test as t
src = open(os.path.join(t.HERE, 'upgrade_check.py')).read()
a = src.index("def popup(name):"); b = src.index("def load(label):")
src = src[:a] + '''
def popup(name):
    pj = os.path.join(ext, 'popup.js')
    shutil.copy(os.path.join(cur, 'popup.js'), pj)
    open(pj, 'a').write("""
;(async () => { const s = await chrome.storage.local.get(['settings','seededRules','cacheMeta','usage']);
const d = document.createElement('div'); d.id = 'probe';
d.textContent = JSON.stringify({version: chrome.runtime.getManifest().version, seeded: s.seededRules, rules: (s.settings?.customRules || []).map((r) => r.slice(0, 14)), ver: s.cacheMeta?.ver, usage: s.usage});
document.body.appendChild(d); })();""")
    out = t.chromium(profile, '--dump-dom', '--virtual-time-budget=4000', f'chrome-extension://{ext_id}/popup.html').stdout
    m = re.search(r'id="probe">(.*?)</div>', out, re.S); print(name, m.group(1) if m else 'no probe: ' + out[-200:])

''' + src[b:]
exec(compile(src, 'upgrade_check.py', 'exec'))
