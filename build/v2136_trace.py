# -*- coding: utf-8 -*-
"""带 kernel 内 stderr 追踪的单用例诊断（**不**改包，只在内存里插一行打印）。
用法: python -X utf8 -B build/v2136_trace.py <seg-case-name> [bn]
"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
spec2 = importlib.util.spec_from_file_location('v2136_verify', os.path.join(HERE, 'v2136_verify.py'))
V = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(V)
ab.CASE = os.path.join(V.OUTD, '_trace_case.txt')

SEG = {c[0]: c for c in V.SEG}
NAME = sys.argv[1]
BN = int(sys.argv[2]) if len(sys.argv) > 2 else 1
row = SEG[NAME]
name, n, m, k, r, half, px, py, ign, same = row
c = V.mk_case(name, n, m, 2, k, r, ign, same, half, px, py)
exe = V.compose('T', V.KERNEL_B, True, True, False, trace=True)
print('compile:', 'OK' if exe else 'FAIL')
if not exe:
    sys.exit(1)
out = os.path.join(V.OUTD, '%s.trace.txt' % NAME)
r, err = ab.run(exe, c, out, BN, 0, 1, 0)
n = 0
for ln in err.split('\n'):
    if ln.startswith(('SEGA ', 'ENTRY ', 'BLK0 ', 'ALIGN ')):
        n += 1
        if n <= 40:
            print(ln)
print('trace 行数 =', n)
print('---- 输出 ----')
print(r.decode('utf-8', 'replace') if isinstance(r, bytes) else r)
