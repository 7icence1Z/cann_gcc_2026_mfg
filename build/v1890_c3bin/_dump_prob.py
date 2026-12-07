# -*- coding: utf-8 -*-
"""Dump the Radius problem statement JSON (shapes / ranges / generation)."""
import io, json, os, glob

root = 'D:/cann_gcc_2026_mfg'
for p in glob.glob(os.path.join(root, 'data', 'prob_*.json')):
    t = io.open(p, encoding='utf-8').read()
    if 'adius' in t or '半径' in t:
        print('=====', os.path.basename(p), len(t))
        d = json.loads(t)
        def walk(o, pre=''):
            if isinstance(o, dict):
                for k, v in o.items():
                    walk(v, pre + '.' + str(k))
            elif isinstance(o, list):
                for i, v in enumerate(o):
                    walk(v, pre + '[%d]' % i)
            else:
                s = str(o)
                if len(s) > 400:
                    s = s[:400] + ' ...'
                print(pre, '=', s)
        walk(d)
