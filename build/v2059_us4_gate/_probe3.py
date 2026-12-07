# -*- coding: utf-8 -*-
"""一次性诊断 2：逐道退出闸计数 + 打印 p0 的对齐余数（用完即弃）。"""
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
COUNTERS = ['in', 'g1', 'g2', 'g3', 'g4', 'body', 'p0r', 'seg']
INJ = [
    ('const int64_t nq = qs1 - qs0;',
     'const int64_t nq = qs1 - qs0; ++g_p_in; g_p_seg = (long long)(a.seg ? 1 : 0);'),
    ('        return false;\n    }\n    const int64_t sLo = qs0 * kk;',
     '        ++g_p_g1; return false;\n    }\n    const int64_t sLo = qs0 * kk;'),
    ('    if (((kk & 7) == 0) && !fastW) {\n        return false;',
     '    if (((kk & 7) == 0) && !fastW) {\n        ++g_p_g2; return false;'),
    ('    __gm__ int64_t *p1 = &a.o1[sLo];',
     '    __gm__ int64_t *p1 = &a.o1[sLo];\n'
     '    g_p_p0r = (long long)(((uint64_t)(uintptr_t)p0) & 63ull);\n'
     '    g_p_seg += 10 * (long long)(((uint64_t)(uintptr_t)p0) & 31ull);'),
    ('(((uint64_t)(uintptr_t)p1) & 31u) != 0u))) {\n        return false;',
     '(((uint64_t)(uintptr_t)p1) & 31u) != 0u))) {\n        ++g_p_g3; return false;'),
    ('         ((((uint64_t)(uintptr_t)p1) & 63u) != 0u))) {\n        return false;',
     '         ((((uint64_t)(uintptr_t)p1) & 63u) != 0u))) {\n        ++g_p_g4; return false;'),
    ('+ 16384u;               // [v1998] 16 KB (4096 float)\n    constexpr uint32_t oIX   = oTT',
     '+ 16384u;               // [v1998] 16 KB (4096 float)\n    ++g_p_body;\n    constexpr uint32_t oIX   = oTT'),
]
for o, nw in INJ:
    cnt = core.count(o)
    print('inj %-34r count=%d' % (o[:34], cnt))
    if cnt >= 1:
        core = core.replace(o, nw, 1)
drv = io.open(ab.DRV, encoding='utf-8').read()
drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
OLD = '        RadiusRunRange<DD, FP16>(a);'
NEW = '        RadiusSmallDirect<DD, FP16>(a, a.q0, a.q1, 0, c.M * c.K, 0, c.M * c.K, true);'
DECL_OLD = '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);'
DECL_NEW = ('    alignas(64) static int64_t g_bigbuf[131072];\n'
            '    int64_t *bigp = g_bigbuf;\n'
            '    for (size_t i = 0; i < (size_t)(2 * E + 2 * PAD); ++i) { bigp[i] = 424242; }\n'
            '    std::vector<int64_t> big(1, 0); (void)big;')
print('drv count', drv.count(OLD), 'decl count', drv.count(DECL_OLD))
drv = drv.replace(OLD, NEW).replace(DECL_OLD, DECL_NEW)
drv = drv.replace('big.data() + PAD', 'bigp + PAD')
drv = drv.replace('big[(size_t)t]', 'bigp[(size_t)t]')
drv = drv.replace('big[(size_t)(2 * E + PAD + t)]', 'bigp[(size_t)(2 * E + PAD + t)]')
drv = drv.replace('big[(size_t)(PAD + t)]', 'bigp[(size_t)(PAD + t)]')
HEAD = '\nstatic long long ' + ','.join('g_p_' + c + '=0' for c in COUNTERS) + ';\n'
FMT = ' '.join(c + '=%lld' for c in COUNTERS)
ARGS = ','.join('g_p_' + c for c in COUNTERS)
TAIL = ('\n#include <cstdio>\nnamespace { struct P { ~P() {\n'
        '  std::fprintf(stderr, "PPROBE ' + FMT + '");\n'
        '  std::fputc(10, stderr); } } gp; }\n')
TAIL = TAIL.replace('PPROBE ' + FMT, 'PPROBE ' + FMT).replace('");', '", ' + ARGS + ');')
parts = ['// probe', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, G['SORT_SHIM'], HEAD,
         'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv, TAIL]
tu = os.path.join(HERE, '_out_stress', '_tu_probe3.cpp')
with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(parts))
exe = os.path.join(HERE, '_out_stress', '_probe3.exe')
p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
if p.returncode != 0:
    sys.stderr.write(((p.stdout or '') + (p.stderr or ''))[-4000:])
    sys.exit(1)
for name, c, bn in [
    ('m1-single', G['mkcase'](448, 1, 2, 17, 100.0, 'f32', False, 4, [0, 448], [0, 1], 'instr-m1'), 1),
    ('c1prof-m75', G['mkcase'](448, 75, 3, 17, 100.0, 'f32', False, 4, [0, 448], [0, 38, 75],
                               'us4-c1prof-f32-d3-n448-m75-k17'), 20),
]:
    raw, err = ab.run(exe, c, os.path.join(HERE, '_out_stress', 'p3.txt'), bn=bn)
    print('%-12s bn=%-3d run=%s' % (name, bn, raw is not None))
    for ln in err.split('\n'):
        if ln.startswith(('PPROBE', 'ST2', 'ST3')):
            print('   ' + ln)
