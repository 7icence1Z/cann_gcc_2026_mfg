# -*- coding: utf-8 -*-
"""v2028 · 用 ASan 重编 B 列，单用例定位越界/崩溃点（诊断脚本，不是门禁）。

用法: python -B build/v2028_csr_plana/_dbg.py c4like-sparse-d2
"""
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v2028-csr-plana'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_dbg')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

# 复用 test_csr40.py 里的 DRV / compose 逻辑
spec2 = importlib.util.spec_from_file_location('t40', os.path.join(HERE, 'test_csr40.py'))
t40 = importlib.util.module_from_spec(spec2)
sys.argv = ['x', '--no-main']
spec2.loader.exec_module(t40)

shim = io.open(ab.SHIM, encoding='utf-8').read()
for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
    shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
core = ab.SIM.extract_core(KERNEL)
parts = [
    '// ASan 诊断编译',
    ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
    shim,
    'using namespace AscendC;',
    '#define RADIUS_HAVE_VEC 1',
    core, t40.DRV,
]
tu = os.path.join(OUTD, '_tu_dbg.cpp')
io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
exe = os.path.join(OUTD, '_dbg.exe')
cmd = [ab.GXX, '-O1', '-g', '-std=c++17', '-w', '-pthread',
       '-fsanitize=address', '-fno-omit-frame-pointer', '-o', exe, tu]
p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write((p.stdout or '') + (p.stderr or ''))
    raise SystemExit('编译失败')
print('编译 OK:', exe)

name = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] != '--no-main' else 'c4like-sparse-d2'
case = None
for c in t40.CASES:
    if c[0] == name:
        case = c
if case is None:
    raise SystemExit('no case %s' % name)
_, n, m, d, k, r, f16, ign, same, hot, hit = case
args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
        '%d' % f16, '%d' % ign, '%d' % same, '0', '%d' % hot]
out = os.path.join(OUTD, '_%s_B.bin' % name)
env = dict(os.environ)
env['ASAN_OPTIONS'] = 'detect_leaks=0:abort_on_error=0:halt_on_error=0'
print('run:', name, args)
p = subprocess.run([exe, out] + args, capture_output=True, text=True,
                   encoding='utf-8', errors='replace', timeout=900, env=env)
print('exit=%d' % p.returncode)
print('--- stdout ---')
print(p.stdout)
print('--- stderr (head 80) ---')
print('\n'.join((p.stderr or '').splitlines()[:80]))
