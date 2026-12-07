# -*- coding: utf-8 -*-
"""一次性探针：查 `RadiusSmallDirect<DD,FP16>` 为什么对 fp16 返回 false。"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.abspath('build')
src = io.open(os.path.join(HERE, '_suite_vec.py'), encoding='utf-8').read().replace('sys.exit(main())', 'pass')
ns = {'__name__': '_c', '__file__': os.path.join(HERE, '_suite_vec.py')}
exec(compile(src, 'x', 'exec'), ns)
ab = ns['ab']
OUT = os.path.join(HERE, 'v2158_verify')
SHIMTXT = io.open(os.path.join(HERE, 'v2154_shim.h'), encoding='utf-8').read()
DRVTXT = '\n'.join(l for l in io.open(ab.DRV, encoding='utf-8').read().split('\n') if 'shim_fp16.h' not in l)
CALL = '        RadiusRunRange<DD, FP16>(a);'
SMALL = ('        if (!RadiusSmallDirect<DD, FP16>(a, a.q0, a.q1, 0, E, 0, E, true)) {\n'
         '            fprintf(stderr,"REJECT D%d F%d\\n",(int)DD,(int)FP16);\n'
         '            RadiusRunRange<DD, FP16>(a);\n'
         '        } else { fprintf(stderr,"TAKE D%d F%d\\n",(int)DD,(int)FP16); }')

core = ab.SIM.extract_core(os.path.join('ops', 'radius', 'v2158-us4-deep', 'op_kernel', 'radius.cpp'))
PATCH = [
    ('    const int64_t nq = qs1 - qs0;\n    // ===== [v2136 \u00b7',
     '    const int64_t nq = qs1 - qs0;\n    fprintf(stderr,"IN D%d F%d nq=%lld n=%lld k=%lld\\n",(int)DD,(int)FP16,(long long)nq,(long long)n,(long long)kk);\n    // ===== [v2136 \u00b7'),
    ('        return false;\n    }\n    const int64_t sLo = qs0 * kk;',
     '        fprintf(stderr,"G1 seg=%d bx=%lld r=%g r2=%g m=%lld eF=%d n=%lld k=%lld nq=%lld\\n",(int)a.seg,(long long)a.bx,(double)a.r,(double)a.r2,(long long)a.m,(int)entryFull,(long long)n,(long long)kk,(long long)nq);\n        return false;\n    }\n    fprintf(stderr,"G1-PASS\\n");\n    const int64_t sLo = qs0 * kk;'),
    ('        if (nq > 16) { return false; }', '        if (nq > 16) { fprintf(stderr,"G2\\n"); return false; }'),
    ('        if (tot8 > 1024) { return false; }', '        if (tot8 > 1024) { fprintf(stderr,"G3\\n"); return false; }'),
    ('    if (((kk & 7) == 0) && !fastW) {\n        return false;\n    }',
     '    if (((kk & 7) == 0) && !fastW) {\n        fprintf(stderr,"G4 fastW=%d sLo=%lld sHi=%lld a0=%lld b0=%lld\\n",(int)fastW,(long long)sLo,(long long)sHi,(long long)a0,(long long)b0);\n        return false;\n    }'),
    ('    if (fastW && ((((uint64_t)(uintptr_t)p0) & 31u) != 0u ||',
     '    fprintf(stderr,"G5 fastW=%d p0m=%llu p1m=%llu\\n",(int)fastW,(unsigned long long)(((uint64_t)(uintptr_t)p0)&31u),(unsigned long long)(((uint64_t)(uintptr_t)p1)&31u));\n    if (fastW && ((((uint64_t)(uintptr_t)p0) & 31u) != 0u ||'),
    ('    if ((kk8 != kk) &&\n', '    fprintf(stderr,"G6 kk8=%lld kk=%lld\\n",(long long)kk8,(long long)kk);\n    if ((kk8 != kk) &&\n'),
]
for old, new in PATCH:
    print('anchor', core.count(old), repr(old[:40]))
    assert core.count(old) == 1, old[:60]
    core = core.replace(old, new)

parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, SHIMTXT, 'using namespace AscendC;',
         '#define RADIUS_HAVE_VEC 1', 'static long long gA = 0;', core, DRVTXT.replace(CALL, SMALL)]
tu = os.path.join(OUT, '_tu_dbg2.cpp')
io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
exe = os.path.join(OUT, '_dbg2.exe')
p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print('rc', p.returncode)
if p.returncode != 0:
    print((p.stdout or '') + (p.stderr or '')[:4000])
    raise SystemExit(1)
ab.CASE = os.path.join(OUT, '_case_dbg2.txt')
for nm, kw in [('c7-sp-k32-nig-bx1by1', dict(n=1024, m=75, d=3, k=32, bx=1, by=1, ign=False, dtype='f16', seed=5, r=6.0, half=400)),
               ('c1-sp-k32-nig-bx1by1', dict(n=1024, m=75, d=3, k=32, bx=1, by=1, ign=False, dtype='f32', seed=5, r=6.0, half=400))]:
    _n, c = ab.case_of(nm, **kw)
    raw, err = ab.run(exe, c, os.path.join(OUT, 'dbg.txt'), 20)
    print('==', nm)
    print('\n'.join((err or '').split('\n')[:8]))
