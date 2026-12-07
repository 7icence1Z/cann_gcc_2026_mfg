# -*- coding: utf-8 -*-
"""臂路由探针：给 v2607-c6qtile 的每个候选臂入口插计数，回答"这一格到底走了哪条臂"。

用法： python -X utf8 -B build\v2607_armprobe.py [包名] [n] [k] [m] [dense]
输出： Q7 t4=/ub=/ubseam=/grid=/csr= ... 一行
"""
import os
import sys
import zlib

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
ab.CASE = os.path.join(OUTD, '_arm_%d.txt' % os.getpid())

rs.DECL = rs.DECL + (
    'static long long g_ap_t4 = 0;\n'
    'static long long g_ap_ub = 0;\n'
    'static long long g_ap_ubseam = 0;\n'
    'static long long g_ap_grid = 0;\n'
    'static long long g_ap_uok = 0;\n'
    'static long long g_ap_t4ok = 0;\n'
)
rs.INJ = rs.INJ + [
    ('    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }',
     '    __atomic_fetch_add(&g_ap_ub, 1, __ATOMIC_RELAXED);\n'
     '    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }'),
    ('    if (a0 == 0 && b0 == 0) { return true; }',
     '    if (a0 == 0 && b0 == 0) { __atomic_fetch_add(&g_ap_ubseam, 1, __ATOMIC_RELAXED); return true; }'),
    ('    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);',
     '    __atomic_fetch_add(&g_ap_grid, 1, __ATOMIC_RELAXED);\n'
     '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);'),
    ('        int64_t qchunk = (int64_t)2048 / kk;',
     '    __atomic_fetch_add(&g_ap_t4, 1, __ATOMIC_RELAXED);\n'
     '        int64_t qchunk = (int64_t)2048 / kk;'),
]
rs.DUMP = rs.DUMP + (
    '\nnamespace { struct VApDump { ~VApDump() {\n'
    '    fprintf(stderr, "Q7 t4=%lld ub=%lld ubseam=%lld grid=%lld\\n",\n'
    '        g_ap_t4, g_ap_ub, g_ap_ubseam, g_ap_grid);\n'
    '} } g_ap_dump; }\n'
)


def main(argv):
    pkg = argv[1] if len(argv) > 1 else 'v2607-c6qtile'
    n = int(argv[2]) if len(argv) > 2 else 1960
    k = int(argv[3]) if len(argv) > 3 else 32
    m = int(argv[4]) if len(argv) > 4 else 4096
    dense = (len(argv) > 5 and argv[5] == 'dense')
    bn = int(argv[6]) if len(argv) > 6 else 40
    exe, _ = rs.build_exe(pkg)
    case = ab.case_of('arm', n, m, 2, k, 2.0 if dense else 0.1, dtype='f32',
                      seed=11, half=4 if dense else 400)[1]
    out = os.path.join(OUTD, 'arm_%s_%d_%d_%d_%s_b%d.txt' % (pkg, n, k, m, 'd' if dense else 's', bn))
    raw, err = ab.run(exe, case, out, bn)
    ok, msg, det = rs.cmp_gold(raw, case)
    q7 = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('Q7 '):
            for it in ln[3:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        q7[kv[0]] = int(kv[1])
                    except ValueError:
                        pass
    print('pkg=%s n=%d k=%d m=%d %s bn=%d  ->  %s  t4=%d ub=%d ubseam=%d grid=%d'
          % (pkg, n, k, m, 'dense' if dense else 'sparse', bn, 'PASS' if ok else ('FAIL ' + msg + ' ' + det),
             q7.get('t4', -1), q7.get('ub', -1), q7.get('ubseam', -1), q7.get('grid', -1)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
