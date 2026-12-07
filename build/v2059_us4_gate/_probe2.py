# -*- coding: utf-8 -*-
"""一次性诊断：SmallDirect 在 entryFull=true 调用下到底在哪一道闸退出（用完即弃）。"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.abspath('build/v2059_us4_gate')
ROOT = os.path.abspath('.')
GATE = os.path.join(HERE, 'gate_v2059.py')
src = io.open(GATE, encoding='utf-8').read().replace('sys.exit(main())', 'GATE_LOADED=True')
G = {'__name__': 'g', '__file__': GATE}
exec(compile(src, GATE, 'exec'), G)
ab = G['ab']
PKG = 'v2059-us4-directcs'
core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
INJ = [
    ('const int64_t n  = a.n;\n    const int64_t kk = a.k;\n    const int64_t nq = qs1 - qs0;',
     'const int64_t n  = a.n;\n    const int64_t kk = a.k;\n    const int64_t nq = qs1 - qs0;\n'
     '    ++g_p_in; if (nq <= 0) { ++g_p_nq; }'),
    ('if (tot8 > 1024) { return false; }', 'if (tot8 > 1024) { ++g_p_tot; return false; }'),
    ('if (nq > 16) { return false; }', 'if (nq > 16) { ++g_p_s16; return false; }'),
    ('+ 16384u;               // [v1998] 16 KB (4096 float)\n    constexpr uint32_t oIX   = oTT',
     '+ 16384u;               // [v1998] 16 KB (4096 float)\n    ++g_p_body;\n    constexpr uint32_t oIX   = oTT'),
]
for o, nw in INJ:
    cnt = core.count(o)
    print('inj %-30r count=%d' % (o[:30], cnt))
    if cnt >= 1:
        core = core.replace(o, nw, 1)
drv = io.open(ab.DRV, encoding='utf-8').read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
OLD = '        RadiusRunRange<DD, FP16>(a);'
NEW = '        RadiusSmallDirect<DD, FP16>(a, a.q0, a.q1, 0, c.M * c.K, 0, c.M * c.K, true);'
print('drv count', drv.count(OLD))
drv = drv.replace(OLD, NEW)
HEAD = '\nstatic long long g_p_in=0,g_p_nq=0,g_p_tot=0,g_p_s16=0,g_p_body=0;\n'
TAIL = ('\n#include <cstdio>\nnamespace { struct P { ~P() {\n'
        '  std::fprintf(stderr, "PPROBE in=%lld nq=%lld tot=%lld s16=%lld body=%lld",\n'
        '               g_p_in, g_p_nq, g_p_tot, g_p_s16, g_p_body);\n'
        '  std::fputc(10, stderr); } } gp; }\n')
parts = ['// probe', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, G['SORT_SHIM'], HEAD,
         'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv, TAIL]
tu = os.path.join(HERE, '_out_stress', '_tu_probe2.cpp')
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))
exe = os.path.join(HERE, '_out_stress', '_probe2.exe')
p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write(((p.stdout or '') + (p.stderr or ''))[-3000:])
    sys.exit(1)
for name, c, bn in [
    ('m1-single', G['mkcase'](448, 1, 2, 17, 100.0, 'f32', False, 4, [0, 448], [0, 1], 'instr-m1'), 1),
    ('c1prof-m75', G['mkcase'](448, 75, 3, 17, 100.0, 'f32', False, 4, [0, 448], [0, 38, 75],
                               'us4-c1prof-f32-d3-n448-m75-k17'), 20),
]:
    raw, err = ab.run(exe, c, os.path.join(HERE, '_out_stress', 'p2.txt'), bn=bn)
    print('%-12s bn=%-3d run=%s' % (name, bn, raw is not None))
    for ln in err.split('\n'):
        if ln.startswith(('PPROBE', 'ST2', 'ST3')):
            print('   ' + ln)
