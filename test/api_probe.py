"""Probe: per-block requests (A) vs one batched request with a question per block (B).

Usage: python3 api_probe.py [multiplier]   (multiplier repeats the 12 sample blocks)
"""
import json, os, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

KEY = open(os.path.expanduser('~/GEMINI_API_KEY')).read().strip().split('=')[-1].strip('"')
URL = 'https://generativelanguage.googleapis.com/v1beta/decisions'
BLOCKS = [
    ('bad', "Oh great, another genius who thinks they invented recursion. Truly groundbreaking stuff."),
    ('bad', "Anyone who still uses this framework is a clown. Imagine being this dumb in 2026 lol."),
    ('good', "The key insight in the paper is that attention heads specialise: early layers track syntax, while later ones resolve coreference. The ablation in section 4 shows removing just three heads drops accuracy by 12 points."),
    ('bad', "lol. lmao even."),
    ('good', "I disagree with the conclusion. The sample was 40 undergraduates at one university, so the effect may not generalise; a preregistered replication with a broader population would settle it."),
    ('bad', "You WON'T BELIEVE what this celebrity did next! Doctors hate her! Click here for 10 shocking photos."),
    ('good', "Rust's borrow checker rejects this because the mutable reference outlives the immutable one. Splitting the struct into two fields that are borrowed separately fixes it without unsafe code."),
    ('bad', "This is the worst take I have ever read. Everything is ruined and people like you are the reason. Disgusting."),
    ('chrome', "Sign in · Subscribe · Privacy policy · Terms of service"),
    ('good', "Fermentation at 18°C instead of 24°C slows yeast metabolism, so fewer fusel alcohols form. That is why lagers taste cleaner than ales brewed from the same wort."),
    ('bad', "Sure, because THAT worked so well last time. Wonderful plan. Can't wait for it to blow up again."),
    ('good', "Sad news: the maintainer of the library passed away last week. Their work on the parser shaped how a generation of tools handle incremental parsing, and the design notes are still worth reading."),
]
Q_NEG = 'Is the tone of this text hostile, insulting, contemptuous, sarcastic, mocking, or outrage-bait?'
Q_SUB = 'Does this text offer real intellectual substance: an explanation, evidence, a reasoned argument, or a novel idea?'


def post(body):
    t = time.perf_counter()
    req = urllib.request.Request(URL, json.dumps(body).encode(), {'x-goog-api-key': KEY, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req) as r:
            status, j = r.status, json.load(r)
    except urllib.error.HTTPError as e:
        status, j = e.code, json.loads(e.read() or b'{}')
    return round((time.perf_counter() - t) * 1000), status, j


def run(mult=1):
    blocks = BLOCKS * mult
    t = time.perf_counter()
    with ThreadPoolExecutor(12) as ex:
        a = list(ex.map(lambda b: post({'model': 'gemini-decision-2', 'input': b[1], 'questions': {
            'neg': {'type': 'noul', 'instructions': Q_NEG}, 'sub': {'type': 'noul', 'instructions': Q_SUB}}}), blocks))
    ta = round((time.perf_counter() - t) * 1000)
    inp = '\n'.join(f'[[BLOCK {i}]]\n{b[1]}\n' for i, b in enumerate(blocks))
    qs = {}
    for i in range(len(blocks)):
        qs[f'neg_{i}'] = {'type': 'noul', 'instructions': f'Consider only the text under [[BLOCK {i}]]. ' + Q_NEG}
        qs[f'sub_{i}'] = {'type': 'noul', 'instructions': f'Consider only the text under [[BLOCK {i}]]. ' + Q_SUB}
    ms, status, b = post({'model': 'gemini-decision-2', 'input': inp, 'questions': qs})
    if status != 200:
        print('B error', json.dumps(b)[:500])
    statuses = sorted({s for _, s, _ in a})
    print(f"A: {len(blocks)} requests (12 parallel), wall {ta}ms, statuses {statuses}, tokens {sum(j.get('usage', {}).get('total_tokens', 0) for _, _, j in a)}")
    print(f"B: 1 request / {len(qs)} questions, {ms}ms, status {status}, tokens {b.get('usage', {}).get('total_tokens')}")
    if mult == 1:
        print('label   A.neg A.sub | B.neg B.sub | text')
        for i, (label, text) in enumerate(blocks):
            aa, ba = a[i][2].get('answers', {}), b.get('answers', {})
            g = lambda d, k: f"{d[k]['noul']:.2f}" if k in d else ' n/a'
            print(f"{label:7} {g(aa, 'neg')}  {g(aa, 'sub')} | {g(ba, f'neg_{i}')}  {g(ba, f'sub_{i}')} | {text[:50]}")
    else:
        dis = sum(1 for i in range(len(blocks)) for k in ('neg', 'sub')
                  if 'answers' in a[i][2] and 'answers' in b
                  and (a[i][2]['answers'][k]['noul'] > .5) != (b['answers'][f'{k}_{i}']['noul'] > .5))
        print(f'A/B disagreements at 0.5 threshold: {dis} of {len(blocks) * 2}')


if __name__ == '__main__':
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
