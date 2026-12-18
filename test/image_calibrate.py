"""Calibrate the image questions in extension/questions.json on test/img/*, comparing one
batched request (as the extension sends) against one request per image. Images are
downscaled to 512px JPEG first, as the extension does."""
import base64, glob, io, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from api_probe import post
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, '..', 'extension', 'questions.json')))
WANT = {'accusation_tweet': 'hide', 'icon': 'keep', 'shock_meme': 'hide', 'labelled_meme': 'hide', 'wm_Cat03': 'hide', 'wm_Doge_homemade_meme': 'hide', 'wm_Sunset_2007-1': 'hide',
        'text_screenshot': 'keep', 'wm_Global_Temperature_Anomaly': 'keep', 'wm_Periodic_table_large': 'keep'}
KEYS = ['neg', 'sub', 'ui']
ALL = KEYS + [f'x{j}' for j in range(len(CFG['defaultCustomRules']))] + ['w']  # w = allow-list description

def block(path):
    im = Image.open(path).convert('RGB'); im.thumbnail((512, 512))
    buf = io.BytesIO(); im.save(buf, 'JPEG', quality=80)
    return {'type': 'image', 'data': base64.b64encode(buf.getvalue()).decode(), 'mime_type': 'image/jpeg', 'resolution': 'low'}

def request(blocks):
    inp, qs = [], {}
    for i, b in enumerate(blocks):
        inp += [{'type': 'text', 'text': ('\n' if i else '') + CFG['imageMarker'].replace('{i}', str(i)) + '\n'}, b]
        for k in KEYS:
            q = CFG['imageQuestions'][k]
            qs[f'{k}_{i}'] = {**q, 'instructions': CFG['imagePrefix'].replace('{i}', str(i)) + q['instructions']}
        for j, rule in enumerate(CFG['defaultCustomRules']):
            qs[f'x{j}_{i}'] = {'type': 'noul', 'instructions': CFG['imagePrefix'].replace('{i}', str(i)) + CFG['imageCustomTemplate'].replace('{rule}', rule)}
        qs[f'w_{i}'] = {'type': 'noul', 'instructions': CFG['imagePrefix'].replace('{i}', str(i)) + CFG['imageCustomTemplate'].replace('{rule}', CFG['defaultAllowRules'][0])}
    return post({'model': CFG['model'], 'input': inp, 'questions': qs})

def decide(a):
    if a['neg'] >= 0.5: return 'hide'
    if any(v >= 0.3 for k, v in a.items() if k[0] == 'x'): return 'hide'
    if a['ui'] >= 0.5: return 'keep'
    return 'hide' if a['sub'] < 0.3 else 'keep'

files = sorted(glob.glob(os.path.join(HERE, 'img', '*')))
names = [os.path.splitext(os.path.basename(f))[0] for f in files]
blocks = [block(f) for f in files]
ms, status, r = request(blocks)
print(f'batched: status {status}, {ms}ms, usage {r.get("usage")}')
if status != 200: sys.exit(json.dumps(r)[:600])
wrong = 0
print('want got   batched: neg sub ui rules... | single | image')
for i, n in enumerate(names):
    a = {k: r['answers'][f'{k}_{i}']['noul'] for k in ALL}
    _, s1, r1 = request([blocks[i]])
    b = {k: r1['answers'][f'{k}_0']['noul'] for k in ALL} if s1 == 200 else {k: float('nan') for k in ALL}
    got = decide(a); wrong += got != WANT.get(n, got)
    f = lambda d: ' '.join(f'{v:.2f}' for v in d.values())
    print(f"{WANT.get(n, '?'):4} {got:4} {'✗' if got != WANT.get(n, got) else ' '} {f(a)} | {f(b)} | {n}")
print(f'{len(names) - wrong}/{len(names)} correct (batched)')
