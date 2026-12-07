# -*- coding: utf-8 -*-
"""c6own / v1030-rowvec 专项探针：把 A/B 两列的真实 out 字节打出来（不是 -v 里那个文本 dump）。
用法： python -B build\\c6own\\probe_out.py <包名> <用例名> [前多少个 int64]
只写 build/c6own/ 下，不碰冻结区。
"""
import importlib.util
import os
import struct
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1030-rowvec'
CASE = sys.argv[2] if len(sys.argv) > 2 else 'n1025-d2-k8'
NQ = int(sys.argv[3]) if len(sys.argv) > 3 else 24

sv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '_suite_vec.py')
spec = importlib.util.spec_from_file_location('sv', os.path.abspath(sv_path))
sv = importlib.util.module_from_spec(spec)
sys.argv = ['_suite_vec.py', PKG]          # 让模块级 PKG/KERNEL 指向本包
try:
    spec.loader.exec_module(sv)            # 该模块在模块级直接调 main() ⇒ 会 SystemExit
except SystemExit:
    pass

exA = sv.compose(False, 'A')
exB = sv.compose(True, 'B')
row = [c for c in sv.CASES if c[0] == CASE][0]
_n, n, m, d, k, r, dt, ign, same, half = row
seed = (zlib.crc32(CASE.encode('utf-8')) & 0xFFFF) + 7
_nm, c = sv.ab.case_of(CASE, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
rA, eA = sv.ab.run(exA, c, os.path.join(sv.OUTD, 'probe.A.txt'), 1)
rB, eB = sv.ab.run(exB, c, os.path.join(sv.OUTD, 'probe.B.txt'), 1)
print('case=%s n=%d m=%d d=%d k=%d | lenA=%s lenB=%s errA=%s errB=%s' %
      (CASE, n, m, d, k, len(rA) if rA else None, len(rB) if rB else None, eA, eB))
if not rA or not rB:
    sys.exit(2)
lim = min(len(rA), len(rB)) // 8
bad = 0
ta = rA.decode('utf-8', 'replace').split()
tb = rB.decode('utf-8', 'replace').split()
print('tokensA=%d tokensB=%d' % (len(ta), len(tb)))
for i in range(min(len(ta), len(tb))):
    if ta[i] != tb[i]:
        print('first token diff at %d: A=%s B=%s' % (i, ta[i], tb[i]))
        lo = max(0, i - 6)
        print('  A[%d:%d] = %s' % (lo, i + 8, ' '.join(ta[lo:i + 8])))
        print('  B[%d:%d] = %s' % (lo, i + 8, ' '.join(tb[lo:i + 8])))
        break
else:
    print('tokens identical up to min length')
print('headA=', ' '.join(ta[:30]))
print('headB=', ' '.join(tb[:30]))
