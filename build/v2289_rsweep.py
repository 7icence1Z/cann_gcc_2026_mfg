# -*- coding: utf-8 -*-
"""v2289 密度扫描：n=8192 下逐个 r 量「窗占比 / 回退桶 / 预测 cycle·µs」。
用法：python -B build\v2289_rsweep.py
模型（T93 台账）：每（2048-lane 块）≈ 34·ops + 0.0477·lanes cycle；启动+prep = 14 µs；
c6 每核 nq = 102.4，时钟按判题机 1.8 GHz 折算。
"""
import importlib.util
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
spec = importlib.util.spec_from_file_location('ap', os.path.join(ROOT, 'build', 'v2289_armprobe.py'))
ap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ap)
ab, rs = ap.ab, ap.rs

N = 8192
NQ = 102.4
GHZ = 1.8
OPS = 8
OW = 0.0477
OPS_FIX = 34.0
exe = ap.build_exe(ap.PKG)
print('%-7s %-8s %-8s %-8s %-9s %-9s %-9s' %
      ('r', '命中率', '窗占比', '回退桶', 'chunks/查询', '查询cycle', '预测µs'))
for r in (0.03, 0.06, 0.126, 0.2, 0.35, 0.5, 1.0, 2.0):
    case = ab.case_of('sw', N, 4096, 2, 64, r, ign=False, dtype='f32', seed=1234,
                      nohit=False, same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(rs.OUTD, 'sw_%s.txt' % str(r).replace('.', 'p'))
    raw, err = ab.run(exe, case, out, 40)
    lines = [l for l in (err or '').split('\n') if '@@XST' in l]
    spans = [int(l.split('span=')[1].split()[0]) for l in lines]
    cands = [int(l.split('cand=')[1].split()[0]) for l in lines]
    frac = sum(spans) / max(1, len(spans) * N)
    fb = sum(1 for c in cands if c == 0)
    # 命中率：gold 里 (id != -1) 的行数 / (m*k)
    hit = 0
    tot = 0
    try:
        txt = (raw or b'').decode('utf-8', 'replace')
        vals = [int(t) for t in txt.split() if t.lstrip('-').isdigit()]
        hit = sum(1 for i in range(0, len(vals) - 1, 2) if vals[i] >= 0)
        tot = len(vals) // 2
    except Exception:
        pass
    hr = (hit / tot) if tot else 0.0
    chunk = 1 if frac * N <= 2048 else 2
    cyc = chunk * OPS * OPS_FIX + OPS * frac * N * OW
    us = 14.0 + 9.0 + NQ * cyc / (GHZ * 1000.0)   # 9 µs ≈ 建窗（按 11 桶 × 4 块 × 5 op 估）
    print('%-7.3f %-8.3f %-8.3f %-8d %-9d %-9.0f %-9.1f' % (r, hr, frac, fb, chunk, cyc, us))
