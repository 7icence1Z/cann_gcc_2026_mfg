# -*- coding: utf-8 -*-
# [v1830-c6bin2] 单例调试：把新臂与父包在同一小用例上的逐查询结果摊开
import importlib.util
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass

_sp = importlib.util.spec_from_file_location('ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ABM = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(ABM)

_sp2 = importlib.util.spec_from_file_location('v1830_ab', os.path.join(HERE, 'v1830_ab.py'))
ab = importlib.util.module_from_spec(_sp2)
_sp2.loader.exec_module(ab)

bn = 1
ab.make_drv2()
exe_on = ab.compose('on', ab.PKG, False, True)
exe_off = ab.compose('off', ab.PKG, True, True)

NAME, N, M, K, R, HALF = 'dbg', 300, 40, 4, 2.0, 8
_nm, case = ABM.case_of(NAME, N, M, 2, K, R, ign=False, seed=7, half=HALF)
ro, eo = ABM.run(exe_on, case, os.path.join(ab.OUTD, '_dbg_on.txt'), bn=bn)
rf, ef = ABM.run(exe_off, case, os.path.join(ab.OUTD, '_dbg_off.txt'), bn=bn)
print('cmp:', ABM.cmp_bytes(ro, rf))
A = ro.decode().split()
B = rf.decode().split()
E = int(A[0])
M2 = E // (2 * K)
print('E = %d  ⇒ 查询数 = %d / %d' % (E, M2, M))
ia, ida = A[1:1 + E], A[1 + E:1 + 2 * E]
ib, idb = B[1:1 + E], B[1 + E:1 + 2 * E]
bad = 0
for q in range(M2):
    a1 = ia[q * K:(q + 1) * K]
    b1 = ib[q * K:(q + 1) * K]
    a2 = ida[q * K:(q + 1) * K]
    b2 = idb[q * K:(q + 1) * K]
    if a1 != b1 or a2 != b2:
        bad += 1
        if bad <= 6:
            print('q=%-3d arm idx=%-22s id=%-22s' % (q, ' '.join(a1), ' '.join(a2)))
            print('      off idx=%-22s id=%-22s' % (' '.join(b1), ' '.join(b2)))
print('差异查询数 = %d / %d' % (bad, M2))
