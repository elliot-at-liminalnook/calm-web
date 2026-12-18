"""Summarise a saved page: extension markers present, and the structure around posts."""
import re, sys, collections
html = open(sys.argv[1], encoding='utf-8', errors='replace').read()
print('bytes', len(html))
print('html tag:', re.search(r'<html[^>]*>', html).group(0)[:300])
print('data-calm states:', collections.Counter(re.findall(r'data-calm="([^"]*)"', html)).most_common())
print('data-calm-post:', len(re.findall(r'data-calm-post', html)), ' data-calm-title:', len(re.findall(r'data-calm-title', html)))
print('labels:', collections.Counter(l.split(' · click')[0] for l in re.findall(r'data-calm-label="([^"]*)"', html)).most_common(12))
tags = collections.Counter(re.findall(r'<([a-z]+-[a-z0-9-]+)', html))
print('custom elements:', tags.most_common(25))
print('slots:', collections.Counter(re.findall(r'\sslot="([^"]*)"', html)).most_common(25))
m = re.search(r'<shreddit-post\b', html)
if m:
    seg = html[m.start():m.start() + 200000]
    end = seg.find('</shreddit-post>')
    seg = seg[:end if end > 0 else 6000]
    seg = re.sub(r'(src|srcset|href|d|style|class)="[^"]{60,}"', r'\1="…"', seg)
    seg = re.sub(r'<svg.*?</svg>', '<svg/>', seg, flags=re.S)
    print('\n--- first shreddit-post (trimmed) ---\n', seg[:int(sys.argv[2]) if len(sys.argv) > 2 else 5000])
