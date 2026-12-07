# -*- coding: utf-8 -*-
"""调试用：落一个用例文件并直接跑某一列，把 stderr/返回码原样打出来。"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

which = sys.argv[1] if len(sys.argv) > 1 else 'B'
name, n, m, d, k, r, dt, half = 'c4-d2-f32-k64-sparse', 32768, 8192, 2, 64, 6.0, 'f32', 400
CASE = os.path.join(HERE, '_v2155', '_case_dbg.txt')
ab.CASE = CASE
_nm, c = ab.case_of(name, n, m, d, k, r, half=half, dtype=dt, seed=11)
ab.REF.dump_case(c, CASE)
exe = os.path.join(HERE, '_v2155', '_v2155-csr-fold-vec_%s.exe' % which)
out = os.path.join(HERE, '_v2155', '_dbg_%s.txt' % which)
p = subprocess.run([exe, CASE, out, '1', '40'], capture_output=True,
                   text=True, encoding='utf-8', errors='replace')
print('returncode =', p.returncode)
print('--- stdout ---')
print((p.stdout or '')[:2000])
print('--- stderr ---')
print((p.stderr or '')[:4000])
