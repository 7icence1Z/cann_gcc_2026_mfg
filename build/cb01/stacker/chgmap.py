# -*- coding: utf-8 -*-
"""From a unified diff: per hunk report insertion anchor (old line after which text is inserted)
and exact deleted old-line ranges."""
import io, re, sys, os

def parse(f):
    lines = io.open(f, encoding='utf-8', newline='').read().split('\n')
    hunks, cur = [], None
    for l in lines:
        m = re.match(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', l)
        if m:
            cur = {'old0': int(m.group(1)), 'lead': 0, 'ins': [], 'del': [], 'oc': 0, 'inc': False}
            hunks.append(cur)
            continue
        if cur is None:
            continue
        if l.startswith('---') or l.startswith('+++') or l.startswith('diff ') or l.startswith('index '):
            continue
        if l.startswith('+'):
            if not cur['inc']:
                cur['ins'].append(cur['oc'])       # inserted after old line old0+oc-1
                cur['inc'] = True
        else:
            cur['inc'] = False
            if l.startswith('-'):
                cur['del'].append(cur['oc'])
            cur['oc'] += 1
            if not cur['del'] and not cur['ins']:
                cur['lead'] += 1
    return hunks

def runs(a):
    out = []
    for n in a:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return out

for f in sys.argv[1:]:
    print('=' * 92)
    print('##', os.path.basename(f))
    for i, h in enumerate(parse(f)):
        ins = ', '.join('after %d' % (h['old0'] + p - 1) for p in h['ins']) or '-'
        dele = ', '.join('%d-%d' % (h['old0'] + a, h['old0'] + b) if a != b else '%d' % (h['old0'] + a)
                         for a, b in runs(h['del'])) or '-'
        print('  h%-2d anchorLines(old)=%-4d  INSERT %-24s  DELETE %s' % (i, h['old0'], ins, dele))
