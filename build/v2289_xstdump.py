# -*- coding: utf-8 -*-
"""临时诊断：把 v2289 探针的逐桶 @@XST 原始行打出来，核对 cand/span 与 n 的关系。
用法：python -B build\v2289_xstdump.py [r]
"""
import collections
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'

spec = importlib.util.spec_from_file_location('ap', os.path.join(ROOT, 'build', 'v2289_armprobe.py'))
ap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ap)
ab, rs = ap.ab, ap.rs

R = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
exe = ap.build_exe(ap.PKG)
run = []
for n in (8192, 4096, 1024):
    case = ab.case_of('dbg', n, 4096, 2, 64, R, ign=False, dtype='f32', seed=1234,
                      nohit=False, same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(rs.OUTD, 'dbg_%d.txt' % n)
    raw, err = ab.run(exe, case, out, 40)
    lines = [l for l in (err or '').split('\n') if '@@XST' in l]
    print('=== n=%d 行数=%d ===' % (n, len(lines)))
    for l in lines[:6]:
        print('   ', l.strip())
    cands = [l.split('cand=')[1].split()[0] for l in lines]
    spans = [int(l.split('span=')[1].split()[0]) for l in lines]
    print('    cand 直方图', dict(collections.Counter(cands)))
    print('    span 均值 %.1f / n=%d ⇒ 占 %.3f' % (sum(spans) / max(1, len(spans)), n,
                                                   sum(spans) / max(1, len(spans) * n)))
    print('    span 直方图(前6)', collections.Counter(spans).most_common(6))
