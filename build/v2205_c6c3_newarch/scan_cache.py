# -*- coding: utf-8 -*-
"""Read-only summary of build/shots_cache.json for the pure-UB c6/c3 variant audit."""
import json
import sys

CACHE = r"D:\cann_gcc_2026_mfg\build\shots_cache.json"

NAMES = ['v1782', 'v1783', 'v1932', 'v1997', 'v2001', 'v2002', 'v2005', 'v2036',
         'v2061', 'v2066', 'v2133', 'v2147', 'v2151', 'v2153', 'v2156', 'v2159',
         'v2172', 'v2173', 'v2175', 'v2195', 'v2203']


def main():
    d = json.load(open(CACHE, encoding='utf-8'))
    hits = 0
    for sid, v in d.items():
        var = v.get('variant', '') or ''
        if not any(n in var for n in NAMES):
            continue
        hits += 1
        cs = v.get('cases', [])
        t = [(c.get('time_us'), c.get('status')) for c in cs]
        print(f"{sid}  {var:40s} status={v.get('status')} fetched={v.get('fetched')}")
        print('    ' + ' | '.join('%s:%s' % (x[0], x[1]) for x in t))
    print('hits =', hits, 'of', len(d))


if __name__ == '__main__':
    main()
