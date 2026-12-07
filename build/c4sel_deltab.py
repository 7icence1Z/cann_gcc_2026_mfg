# -*- coding: utf-8 -*-
"""c4sel_deltab：把 c4sel_count.py 的逐包输出汇成一张 c4 对照表（基线 vs 5 个删除包）。

只读 build/c4sel_out_*.txt，不改任何东西。
用法：python -X utf8 -B build/c4sel_deltab.py
"""
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKGS = ['v2335-us4-fma', 'v2390-delA', 'v2391-delB', 'v2392-delC', 'v2393-delD', 'v2394-delE']
CASE = sys.argv[1] if len(sys.argv) > 1 else 'c4-n24025'


def parse(pkg):
    p = os.path.join(ROOT, 'build', 'c4sel_out_%s.txt' % pkg)
    raw = open(p, 'rb').read()
    enc = 'utf-16' if raw[:2] == b'\xff\xfe' else 'utf-8'
    txt = raw.decode(enc, 'replace')
    blocks = txt.split('=' * 100)
    for b in blocks:
        if CASE in b:
            d = {}
            for ln in b.split('\n'):
                m = re.match(r'\s+(\S+)\s+(\d+)\s+/核\s+([\d.]+)', ln)
                if m:
                    d[m.group(1)] = int(m.group(2))
                m = re.match(r'\s+(\S+)\s+(PASS|FAIL)\s+lane=', ln)
                if m:
                    d['_verdict'] = m.group(2)
                m = re.match(r'\s+\[LOCAL\] (.*)$', ln)
                if m:
                    for it in m.group(1).split():
                        kv = it.split('=', 1)
                        if len(kv) == 2 and kv[1].lstrip('-').isdigit():
                            d['loc_' + kv[0]] = int(kv[1])
            return d
    return {}


rows = [(p, parse(p)) for p in PKGS]
base = rows[0][1]
keys = [k for k in base if not k.startswith('_') and not k.startswith('loc_')]
print('%-14s %-6s %6s %6s %6s  %s' % ('pkg', 'case', 'poolg', 'spok', 'gmsk', 'per-family call count (c4)'))
head = '%-14s %-6s %6s %6s %6s  ' % ('', '', '', '', '')
print(head + ' '.join('%12s' % k for k in keys))
for pkg, d in rows:
    if not d:
        print('%-14s  (no row)' % pkg)
        continue
    print('%-14s %-6s %6d %6d %6d  ' % (pkg, d.get('_verdict', '?'),
                                        d.get('loc_poolg', -1), d.get('loc_spok', -1),
                                        d.get('loc_gmsk', -1))
          + ' '.join('%12s' % ('%d' % d.get(k, 0) if pkg == PKGS[0]
                               else '%+d' % (d.get(k, 0) - base.get(k, 0))) for k in keys))
