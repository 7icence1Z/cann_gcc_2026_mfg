# -*- coding: utf-8 -*-
import importlib.util, io, os, subprocess, sys, zlib
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUTD = os.path.dirname(os.path.abspath(__file__))
DRV_DIR = os.path.join(ROOT, 'build', 'v1978_all8')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1983-c6-1pass'
GXX = r'C:\mingw64\bin\g++.exe'

spec = importlib.util.spec_from_file_location('ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
CASES = [
    ('c6-k10-sparse-hit', 6000, 12288, 2, 10, 0.25, 'f32', False, False, 10, 0, 'A', 0),
    ('c6-k10-dense-cap',  6000, 4096,  2, 10, 1.20, 'f32', False, False, 10, 0, 'A', 0),
    ('c6-k7-m333-hit',    4097, 333,   2, 7,  0.50, 'f32', False, False, 10, 0, 'B', 0),
    ('c6-k15-m500-hit',   5000, 500,   2, 15, 0.45, 'f32', False, False, 10, 0, 'A', 0),
    ('c6-k20-n8192-hit',  8192, 600,   2, 20, 0.40, 'f32', False, False, 10, 0, 'A', 0),
    ('c4-ign-k32-hit',    4096, 4096,  2, 32, 0.40, 'f32', True,  True,  10, 0, 'A', 0),
]

with io.open(os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h'), encoding='utf-8') as f:
    shim = f.read()
with io.open(KERNEL, encoding='utf-8', newline='') as f:
    ksrc = f.read().replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')
kpath = os.path.join(OUTD, f'_k_{PKG}.cpp')
with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
    f.write(ksrc)
drv = os.path.join(DRV_DIR, 'drv1978.cpp')
tu = os.path.join(OUTD, f'_tu_{PKG}.cpp')
parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
         '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
         shim, 'using namespace AscendC;\n', '#define RADIUS_HAVE_VEC 1\n',
         f'#include "{kpath.replace(chr(92), "/")}"\n',
         f'#include "{drv.replace(chr(92), "/")}"\n']
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))
exe = os.path.join(OUTD, f'_test_{PKG}.exe')
p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu,
                    '-I', os.path.join(DRV_DIR, 'inc'),
                    '-I', os.path.join(ROOT, 'tools'),
                    '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
                    '-I', os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel')],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    print(p.stdout, p.stderr)
    sys.exit(1)

bad = 0
for (name, n, m, d, k, r, dt, ign, same, half, small, mode, off8) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 17
    _, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
    cpath = os.path.join(OUTD, f'_c_{name}.txt')
    opath = os.path.join(OUTD, f'_o_{name}.txt')
    REF.dump_case(c, cpath)
    p = subprocess.run([exe, cpath, opath, '40', str(small), mode, str(off8)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print(f'  {name:20s} RC={p.returncode} {p.stderr[:120]}')
        bad += 1
        continue
    got = REF.load_out(opath)
    exp = REF.golden(c, {'excl': 'attr'})
    hits = int((exp[0] >= 0).sum())
    diff = int((got != exp).sum())
    nz = int((got == -123456789).sum())
    ok = (diff == 0 and nz == 0 and hits > 0)
    if not ok:
        bad += 1
    print(f'  {name:20s} hits={hits:<7d} diff={diff:<5d} miss={nz:<4d} {"PASS" if ok else "FAIL"}')
print(f'RESULT({PKG}): {"PASS" if bad == 0 else "FAIL"} ({bad}/{len(CASES)} failed)')
sys.exit(0 if bad == 0 else 1)
