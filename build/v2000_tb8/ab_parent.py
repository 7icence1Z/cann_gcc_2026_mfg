# -*- coding: utf-8 -*-
# =====================================================================
# [v2000 私有 A/B]  三方逐字节对照：父包 `v1999-us4-bd20-batch`（`Tb = 4`）
#                   vs 本包 `v2000-c6-tb8`（`Tb = 8`）vs golden。
#   同一个 64 B 对齐驱动（build/v1994_tb4/drv_tb4.cpp）、同一批输入、`bn = 40`。
#   ⇒ 结论只能是两种：① 三方逐字节相同（批宽翻倍是纯等价改造）；② 任一处不同（立刻定位）。
#   与 tb8_probe.py 的区别：那个证明"机制真跑"（插桩计数），这个证明"结果不变"（无一字节差异）。
# =====================================================================
import importlib.util, io, os, subprocess, sys, zlib
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUTD = os.path.dirname(os.path.abspath(__file__))
DRV_DIR = os.path.join(ROOT, 'build', 'v1978_all8')
DRV = os.path.join(ROOT, 'build', 'v1994_tb4', 'drv_tb4.cpp')
GXX = r'C:\mingw64\bin\g++.exe'
PKGS = ['v1999-us4-bd20-batch', 'v2000-c6-tb8']

spec = importlib.util.spec_from_file_location('ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

CASES = [
    ('tb8-n512-k10',   512,  2048, 2, 10, 0.90, 'f32', False, False, 10, 0, 'A', 0),
    ('tb8-n8192-k20de', 8192, 600, 2, 20, 2.50, 'f32', False, False, 10, 0, 'A', 0),
    ('tb8-n8192-k20sp', 8192, 600, 2, 20, 0.35, 'f32', False, False, 10, 0, 'A', 0),
    ('tb8-n1024-k15B', 1024, 1000, 2, 15, 0.60, 'f32', False, False, 10, 0, 'B', 0),
    ('tb8-n4097-k7',   4097,  672, 2,  7, 0.55, 'f32', False, False, 10, 0, 'A', 0),
]

with io.open(os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h'), encoding='utf-8') as f:
    shim = f.read()

exe = {}
for pkg in PKGS:
    with io.open(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'),
                 encoding='utf-8', newline='') as f:
        ksrc = f.read().replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')
    kpath = os.path.join(OUTD, '_k_%s_ab.cpp' % pkg)
    with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
        f.write(ksrc)
    tu = os.path.join(OUTD, '_tu_%s_ab.cpp' % pkg)
    parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
             shim, 'using namespace AscendC;\n', '#define RADIUS_HAVE_VEC 1\n',
             f'#include "{kpath.replace(chr(92), "/")}"\n',
             f'#include "{DRV.replace(chr(92), "/")}"\n']
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe[pkg] = os.path.join(OUTD, '_ab_%s.exe' % pkg)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe[pkg], tu,
                        '-I', os.path.join(DRV_DIR, 'inc'),
                        '-I', os.path.join(ROOT, 'tools'),
                        '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
                        '-I', os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel')],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print('[%s] COMPILE FAIL' % pkg, p.stdout, p.stderr)
        sys.exit(1)
print('COMPILE OK x%d' % len(PKGS))

bad = 0
for (name, n, m, d, k, r, dt, ign, same, half, small, mode, off8) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 17
    _, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
    cpath = os.path.join(OUTD, '_c_%s.txt' % name)
    REF.dump_case(c, cpath)
    exp = REF.golden(c, {'excl': 'attr'})
    raw, dg, dm = {}, {}, {}
    for pkg in PKGS:
        opath = os.path.join(OUTD, '_o_%s__%s.txt' % (name, pkg))
        p = subprocess.run([exe[pkg], cpath, opath, '40', str(small), mode, str(off8)],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        raw[pkg] = open(opath, 'rb').read() if p.returncode == 0 else b''
        got = REF.load_out(opath) if p.returncode == 0 else None
        dg[pkg] = int((got != exp).sum()) if got is not None else -1
        dm[pkg] = int((got == -123456789).sum()) if got is not None else -1
    same_bytes = raw[PKGS[0]] == raw[PKGS[1]] and len(raw[PKGS[1]]) > 0
    ok = same_bytes and dg[PKGS[1]] == 0 and dm[PKGS[1]] == 0 and dg[PKGS[0]] == 0
    if not ok:
        bad += 1
    print('  %-18s bytes=%s(%d)  diff[父/v2000]=%d/%d  miss=%d/%d  %s'
          % (name, 'SAME' if same_bytes else 'DIFF', len(raw[PKGS[1]]),
             dg[PKGS[0]], dg[PKGS[1]], dm[PKGS[0]], dm[PKGS[1]], 'PASS' if ok else 'FAIL'))
print('RESULT(ab-parent): %s (%d failed / %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
sys.exit(0 if bad == 0 else 1)
