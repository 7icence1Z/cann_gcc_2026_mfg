# -*- coding: utf-8 -*-
"""gate_probe.py —— RadiusUbDirect 的 12 道形状门逐条计数（决定 n=754 为什么退回 GridScan）。

只跑两条形状，只为定位"哪一道门把 n=754 挡住、为什么 n=1024 进得去"：
  n=754,k=17   （真 c6 档：kW 门放行、alN=1024）
  n=1024,k=17  （对照组：同一 alN，判决不同）
"""
import os
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

OUTD = os.path.join(HERE, 'out')
os.makedirs(OUTD, exist_ok=True)
RS.OUTD = OUTD

GATES = [
    ('g01_xal',   '    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }'),
    ('g02_o0al',  '    if (((reinterpret_cast<uint64_t>(a.o0) & 63u) != 0u) ||'),
    ('g03_seg',   '    if (a.seg || a.bx != 1 || a.by != 1) { return false; }'),
    ('g04_ign',   '    if (a.ignSame) { return false; }'),
    ('g05_r',     '    if (!(a.r > 0.0f) || !(a.r2 < 1.0e29f)) { return false; }'),
    ('g06_nrng',  '    if (n < 512 || n > 8192) { return false; }'),
    ('g07_krng',  '    if (kk <= 0 || kk > 32) { return false; }'),
    ('g08_mpos',  '    if (mm <= 0) { return false; }'),
    ('g09_seam',  '    if (a0 == 0 && b0 == 0) { return true; }'),
    ('g10_kw',    '    if ((kk & 7) == 0) { return false; }'),
    ('g11_bn',    '    if (bn_u <= 0 || bid_u < 0 || bid_u >= bn_u) { return false; }'),
    ('g12_mk',    '    if ((mm / bn_u) * (int64_t)kk <= 7) { return false; }'),
    ('g13_q0',    '    if (q1 <= q0) { return true; }'),
    ('g14_aln',   '    if (alN < 512u) { return false; }'),
    ('g15_loop',  '    for (int64_t gb = 0; gb < nq; gb += GRP) {'),
]
DECL = 'static long long c_o0mod = 0, c_o1mod = 0, c_xmod = 0, c_else = 0;\n' + 'static long long ' + ', '.join('c_%s = 0' % k for k, _ in GATES) + ';\n'
INJ = [(a, '    __atomic_fetch_add(&c_%s, 1, __ATOMIC_RELAXED);\n' % k + a) for k, a in GATES]
INJ[1] = (GATES[1][1],
          '    c_o0mod |= (long long)(reinterpret_cast<uint64_t>(a.o0) & 63u);'
          ' c_o1mod |= (long long)(reinterpret_cast<uint64_t>(a.o1) & 63u);'
          ' c_xmod |= (long long)(reinterpret_cast<uint64_t>(a.x) & 63u);\n'
          '    __atomic_fetch_add(&c_%s, 1, __ATOMIC_RELAXED);\n' % GATES[1][0] + GATES[1][1])
A_UB = '    if constexpr (DD != 2 || FP16) { return false; } else {'
INJ.append((A_UB, A_UB + '\n    __atomic_fetch_add(&c_else, 1, __ATOMIC_RELAXED);'))
DUMP = ('    fprintf(stderr, "STAT ' +
        ' '.join('%s=%%lld' % k for k, _ in GATES) + ' o0mod=%lld o1mod=%lld xmod=%lld else=%lld\\n",\n        ' +
        ', '.join('c_%s' % k for k, _ in GATES) + ', c_o0mod, c_o1mod, c_xmod, c_else);\n')

CASES = [
    ('p-n754-k17',   754, 15232, 17, 6.0, 40),
    ('p-n1024-k17', 1024, 15232, 17, 6.0, 40),
]


def main(argv):
    pkg = (argv[1] if len(argv) > 1 else 'v2566-c6lane')
    body = open(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'),
                encoding='utf-8').read()
    for anchor, ins in INJ:
        c = body.count(anchor)
        if c != 1:
            print('[gate] 锚点计数 %d != 1：%r' % (c, anchor[:70]))
            return 2
    RS.DECL = RS.DECL + DECL
    RS.INJ = list(RS.INJ) + INJ
    i = RS.DUMP.rindex('} } g_v2202_dump; }')
    RS.DUMP = RS.DUMP[:i] + DUMP + RS.DUMP[i:]
    exe, sec = RS.build_exe(pkg, '_g')
    print('[gate] 编译 %.2f s' % sec)
    for name, n, m, k, r, bn in CASES:
        case = RS.ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                             seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                             nohit=False, same=False, bx=1, by=1, half=400)
        raw, err = RS.ab.run(exe, case[1], os.path.join(OUTD, '%s_g_%s.txt' % (pkg, name)), bn)
        ok, msg, _ = (None, None, None)
        if raw is None:
            print('%-12s CRASH %s' % (name, (err or '')[-120:]))
            continue
        ok, msg, _ = RS.cmp_gold(raw, case[1])
        st = RS.parse_all(err)
        print('%-12s %s  ' % (name, 'PASS' if ok else 'FAIL') +
              ' '.join('%s=%s' % (k, st.get(k, '0')) for k, _ in GATES) +
              ' || o0mod=%s o1mod=%s xmod=%s else=%s' % (st.get('o0mod', '?'), st.get('o1mod', '?'),
                                                 st.get('xmod', '?'), st.get('else', '?')))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
