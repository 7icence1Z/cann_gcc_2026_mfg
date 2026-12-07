# -*- coding: utf-8 -*-
"""闸门探针：给 RadiusTile4Scan 的每一道 `return false` 插计数，回答"为什么没进真臂"。

用法： python -X utf8 -B build\v2607_gateprobe.py [包名] [n] [k] [m] [sparse|dense] [bn]
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as rs          # noqa: E402
import ab2dt as ab              # noqa: E402

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
OUTD = os.path.join(HERE, 'v2607_qgate_out')
os.makedirs(OUTD, exist_ok=True)
rs.OUTD = OUTD
ab.CASE = os.path.join(OUTD, '_gp_%d.txt' % os.getpid())

GATES = [
    ('G1_nrange',   'if (n < 1024 || n > 65536) { return false; }'),
    ('G2_krange',   'if (kk < 8 || kk > 512 || ((kk & 7) != 0)) { return false; }'),
    ('G3_nq',       'if (nq < 1) { return false; }'),
    ('G4_segign',   'if (a.seg || a.ignSame) { return false; }'),
    ('G5_bxby',     'if (a.bx != 1 || a.by != 1) { return false; }'),
    ('G6_headn0',   'if (a.head != 0 || a.n0 != 0) { return false; }'),
    ('G7_radius',   'if (!(a.r > 0.0f) || !(a.r2 > 0.0f) || !(a.r2 <= 3.4e38f)) { return false; }'),
    ('G8_mrange',   'if (a.m <= 0 || a.m > 16777215) { return false; }'),
    ('G9_slotwin',  'if (!(a0 <= sbase && b0 >= sbase + nslot && a1 <= sbase && b1 >= sbase + nslot)) { return false; }'),
    ('G10_slotal',  'if (((sbase * 8) & 31) != 0 || ((nslot * 8) & 31) != 0) { return false; }'),
    ('G11_xal',     'if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0) { return false; }'),
    ('G12_yal',     'if ((reinterpret_cast<uint64_t>(a.y) & 31u) != 0) { return false; }'),
    ('G13_o0al',    'if ((reinterpret_cast<uint64_t>(a.o0) & 31u) != 0) { return false; }'),
    ('G14_o1al',    'if ((reinterpret_cast<uint64_t>(a.o1) & 31u) != 0) { return false; }'),
    ('G15_qchunk',  'if (qchunk < 4) { return false; }'),
    ('G16_k32',     'if (kk > 32) { return false; }'),
]

DECL = ''.join('static long long g_gp_%s = 0;\n' % t for t, _ in GATES)
DECL += 'static long long g_gp_in = 0;\n'
rs.DECL = rs.DECL + DECL
INJ = []
for tag, line in GATES:
    assert line.endswith('{ return false; }'), line
    new = line[:-len('{ return false; }')] + \
        '{ __atomic_fetch_add(&g_gp_%s, 1, __ATOMIC_RELAXED); return false; }' % tag
    INJ.append((line, new))
INJ.append(('    if constexpr (DD != 2) {\n        return false;   // D=3',
            '    __atomic_fetch_add(&g_gp_in, 1, __ATOMIC_RELAXED);\n'
            '    if constexpr (DD != 2) {\n        return false;   // D=3'))
'''drop non-unique anchors (run_suite asserts count==1)'''
_core = io.open(os.path.join(ROOT, 'ops', 'radius', 'v2607-c6qtile', 'op_kernel', 'radius.cpp'),
                encoding='utf-8', newline='').read()
INJ = [(o, n) for (o, n) in INJ if _core.count(o) == 1]
rs.INJ = rs.INJ + INJ
rs.DUMP = rs.DUMP + (
    '\nnamespace { struct VGpDump { ~VGpDump() {\n'
    '    fprintf(stderr, "Q7 in=%lld ' + ' '.join('%s=%%lld' % t for t, _ in GATES) + '\\n",\n'
    '        g_gp_in' + ''.join(', g_gp_%s' % t for t, _ in GATES) + ');\n'
    '} } g_gp_dump; }\n'
)


def main(argv):
    pkg = argv[1] if len(argv) > 1 else 'v2607-c6qtile'
    n = int(argv[2]) if len(argv) > 2 else 1960
    k = int(argv[3]) if len(argv) > 3 else 32
    m = int(argv[4]) if len(argv) > 4 else 4096
    dense = (len(argv) > 5 and argv[5] == 'dense')
    bn = int(argv[6]) if len(argv) > 6 else 40
    exe, _ = rs.build_exe(pkg)
    case = ab.case_of('gp', n, m, 2, k, 2.0 if dense else 0.1, dtype='f32',
                      seed=11, half=4 if dense else 400)[1]
    out = os.path.join(OUTD, 'gp_%s_%d_%d_%d.txt' % (pkg, n, k, m))
    raw, err = ab.run(exe, case, out, bn)
    ok, msg, det = rs.cmp_gold(raw, case)
    d = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('Q7 '):
            for it in ln[3:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        d[kv[0]] = int(kv[1])
                    except ValueError:
                        pass
    print('pkg=%s n=%d k=%d m=%d %s bn=%d -> %s' % (pkg, n, k, m,
          'dense' if dense else 'sparse', bn, 'PASS' if ok else 'FAIL ' + msg + ' ' + det))
    print('  Tile4 入口=%d   各闸门挡下次数：' % d.get('in', -1))
    for tag, _ in GATES:
        v = d.get(tag, 0)
        if v:
            print('    %-12s %d' % (tag, v))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
