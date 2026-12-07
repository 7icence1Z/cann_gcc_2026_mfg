# -*- coding: utf-8 -*-
"""us4_sum.py：扫 /workspace/us4/out/<tag>/OPPROF_*/**/OpBasicInfo_*.csv，打印每 tag 的
Task Duration(us) 逐发读数 + 中位数 + Block Dim。用法： python3 us4_sum.py [tag ...]"""
import csv
import glob
import os
import statistics
import sys

OUT = '/workspace/us4/out'
tags = sys.argv[1:]
if not tags:
    tags = sorted(d for d in os.listdir(OUT) if os.path.isdir(os.path.join(OUT, d)))

print('%-14s %-4s %s' % ('TAG', 'BD', 'DUR_US(each launch)  median'))
for tag in tags:
    files = sorted(glob.glob(os.path.join(OUT, tag, 'OPPROF_*', '*', '*', 'OpBasicInfo_*.csv')))
    durs = []
    bd = '?'
    for f in files:
        try:
            rows = list(csv.DictReader(open(f, encoding='utf-8', errors='replace')))
        except Exception:
            continue
        for r in rows:
            k = [x for x in r if x and x.startswith('Task Duration')]
            if not k:
                continue
            v = r[k[0]].strip()
            if v:
                durs.append(float(v))
            if 'Block Dim' in r and r['Block Dim']:
                bd = r['Block Dim'].strip()
    if not durs:
        print('%-14s %-4s NO_DATA files=%d' % (tag, bd, len(files)))
        continue
    print('%-14s %-4s %s  median=%.3f  n=%d'
          % (tag, bd, ' '.join('%.3f' % d for d in durs), statistics.median(durs), len(durs)))
