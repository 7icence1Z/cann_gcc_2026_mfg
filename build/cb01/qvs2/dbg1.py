# -*- coding: utf-8 -*-
"""看单次运行的完整 stderr（shim 的 ST2/ST3/GATE 行），并对照父包。"""
import importlib.util, io, os, subprocess, sys, zlib
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
OUTD = os.path.join(ROOT, 'build', 'research', '2dtile', '_suite')
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

def compose(pkg, tag):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    drv = '\n'.join(l for l in io.open(ab.DRV, encoding='utf-8').read().split('\n') if 'shim_fp16.h' not in l)
    parts = ['// pc40dbg %s %s' % (pkg, tag), ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             shim, 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
             ab.SIM.extract_core(kernel), drv]
    tu = os.path.join(OUTD, '_dbg_%s_%s.cpp' % (pkg, tag))
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_dbg_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write(p.stdout or ''); sys.stderr.write(p.stderr or '')
        raise SystemExit('compile fail')
    return exe

n, m, d, k, r = 448, 75, 3, 32, 6.0
seed = 12345
_nm, c = ab.case_of('c1like', n, m, d, k, r, ign=False, dtype='f32', seed=seed, same=False, half=400)
for pkg in ('v940-c2vec', 'v1601-qvbat'):
    exe = compose(pkg, 'X')
    for bn in (1, 20):
        rb, e = ab.run(exe, c, os.path.join(OUTD, '_dbg.%s.bn%d.txt' % (pkg, bn)), bn)
        print('### %s bn=%d bytes=%s' % (pkg, bn, len(rb) if rb else 'FAIL'))
        out = [l for l in (e or '').split('\n') if l.strip()]
        for l in out[-14:]:
            print('    ' + l[:150])
