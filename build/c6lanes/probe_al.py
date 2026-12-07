# -*- coding: utf-8 -*-
"""probe_al.py —— measure c6's **real** CSR shape parameters with counters:
  * cores entering `RadiusGlobalCSR`, and per-core query count nq = Q1i-Q0i (sum must == m)
  * per-cell pool length `al64` buckets, `real` (3x3 pool point count) min/sum
  * how many cells actually take the `spOK` (whole-pool sort + bulk compaction) path
  * how many per-query `GatherMask`/scalar-insertion iterations happen (nh = hit count)
All counters are `__atomic_fetch_add` (40 threads).  Reads ops/ only; writes build/c6lanes/.
"""
import os
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
RS.OUTD = os.path.join(HERE, '_out')
os.makedirs(RS.OUTD, exist_ok=True)

DECL = (
    'static long long g_al_core = 0, g_al_cells = 0, g_al_sum = 0, g_al_max = 0;\n'
    'static long long g_al_b64 = 0, g_al_b128 = 0, g_al_b256 = 0, g_al_bbig = 0;\n'
    'static long long g_al_real_min = 0, g_al_real_sum = 0;\n'
    'static long long g_al_nq = 0, g_al_spok = 0, g_al_qs = 0, g_al_gm = 0, g_al_nh = 0;\n'
    'static long long g_al_qcore = 0;\n'
)

A_AL = 'const int32_t al64 = (used + 63) & ~63;'
B_AL = (A_AL + '\n'
        '        __atomic_fetch_add(&g_al_cells, 1, __ATOMIC_RELAXED);\n'
        '        __atomic_fetch_add(&g_al_sum, (long long)al64, __ATOMIC_RELAXED);\n'
        '        __atomic_fetch_add(&g_al_real_sum, (long long)real, __ATOMIC_RELAXED);\n'
        '        __atomic_fetch_add(&g_al_b64, (long long)(al64 <= 64), __ATOMIC_RELAXED);\n'
        '        __atomic_fetch_add(&g_al_b128, (long long)(al64 > 64 && al64 <= 128), __ATOMIC_RELAXED);\n'
        '        __atomic_fetch_add(&g_al_b256, (long long)(al64 > 128 && al64 <= 256), __ATOMIC_RELAXED);\n'
        '        __atomic_fetch_add(&g_al_bbig, (long long)(al64 > 256), __ATOMIC_RELAXED);\n'
        '        { long long curv = __atomic_load_n(&g_al_max, __ATOMIC_RELAXED);\n'
        '          while ((long long)al64 > curv && !__atomic_compare_exchange_n(&g_al_max, &curv, (long long)al64, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {} }\n'
        '        if (real < (int32_t)0x7FFFFFFF) { long long crv = __atomic_load_n(&g_al_real_min, __ATOMIC_RELAXED);\n'
        '          while (((crv == 0) || ((long long)real < crv)) && !__atomic_compare_exchange_n(&g_al_real_min, &crv, (long long)real, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {} }')

A_QN = 'const int32_t qn  = qHi - qLo;'
B_QN = (A_QN + '\n'
        '        __atomic_fetch_add(&g_al_nq, (long long)qn, __ATOMIC_RELAXED);')

A_PART = 'const int32_t Q1i = (int32_t)((int64_t)m * (int64_t)(a.bid + 1) / (int64_t)a.bn);'
B_PART = (A_PART + '\n'
          '    __atomic_fetch_add(&g_al_qcore, (long long)(Q1i - Q0i), __ATOMIC_RELAXED);\n'
          '    __atomic_fetch_add(&g_al_core, 1, __ATOMIC_RELAXED);')

A_SPOK = 'spOK = spCal && (al64 <= spNmax);'
B_SPOK = (A_SPOK + '\n'
          '            __atomic_fetch_add(&g_al_spok, (long long)(spOK ? 1 : 0), __ATOMIC_RELAXED);\n'
          '            __atomic_fetch_add(&g_al_qs, (long long)(qsWant ? 1 : 0), __ATOMIC_RELAXED);')

A_NH = 'const int32_t nhx = (int32_t)nh;'
B_NH = ('__atomic_fetch_add(&g_al_gm, 1, __ATOMIC_RELAXED);\n'
        '                    ' + A_NH + '\n'
        '                    __atomic_fetch_add(&g_al_nh, (long long)nhx, __ATOMIC_RELAXED);')

DUMP = (
    '    fprintf(stderr, "ALM core=%lld qcore=%lld nqx=%lld cells=%lld alsum=%lld almax=%lld '
    'b64=%lld b128=%lld b256=%lld bbig=%lld realmin=%lld realsum=%lld spok=%lld qs=%lld '
    'gm=%lld nh=%lld\\n",\n'
    '        g_al_core, g_al_qcore, g_al_nq, g_al_cells, g_al_sum, g_al_max,\n'
    '        g_al_b64, g_al_b128, g_al_b256, g_al_bbig, g_al_real_min, g_al_real_sum,\n'
    '        g_al_spok, g_al_qs, g_al_gm, g_al_nh);\n'
)

CASES = [
    ('n4096-k17-r6', 4096, 15232, 2, 17, 6.0),
    ('n4096-k32-r6', 4096, 15232, 2, 32, 6.0),
    ('n5184-k17-r6', 5184, 15232, 2, 17, 6.0),
    ('n5184-k32-r6', 5184, 15232, 2, 32, 6.0),
    ('n6000-k30-r6', 6000, 15232, 2, 30, 6.0),
    ('n4096-k32-r1', 4096, 15232, 2, 32, 1.0),
    ('n5184-k32-r1', 5184, 15232, 2, 32, 1.0),
    ('n1960-k32-r6', 1960, 15232, 2, 32, 6.0),
]


def patch_driver():
    old = 'const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});'
    new = ('const bool csrKey = (av[(size_t)bid].n >= 4096);\n'
           '                    bool r;\n'
           '                    if (csrKey) {\n'
           '                        r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});\n'
           '                    } else {\n'
           '                        RadiusRunRange<DD, FP16, false, false>(av[(size_t)bid], '
           'av[(size_t)bid].q0, av[(size_t)bid].q1, 0, 0x7FFFFFFFFFFFFFFFLL, 0, '
           '0x7FFFFFFFFFFFFFFFLL);\n'
           '                        r = true;\n'
           '                    }')
    out, hit = [], 0
    for anchor, repl in RS.DRVFIX:
        if old in repl:
            out.append((anchor, repl.replace(old, new)))
            hit += 1
        else:
            out.append((anchor, repl))
    assert hit == 1, hit
    RS.DRVFIX = out


def patch(pkg):
    src = open(os.path.join(RS.ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'),
               encoding='utf-8').read()
    inj = []
    for a, b in ((A_AL, B_AL), (A_QN, B_QN), (A_PART, B_PART), (A_SPOK, B_SPOK), (A_NH, B_NH)):
        assert src.count(a) == 1, (a, src.count(a))
        inj.append((a, b))
    RS.DECL = RS.DECL + DECL
    RS.INJ = list(RS.INJ) + inj
    i = RS.DUMP.rindex('} } g_v2202_dump; }')
    RS.DUMP = RS.DUMP[:i] + DUMP + RS.DUMP[i:]


def main(argv):
    pkg = argv[1] if len(argv) > 1 else 'v2571-yub'
    patch_driver()
    patch(pkg)
    exe, sec = RS.build_exe(pkg, '_c6al')
    print('[c6al] %s 编译 %.2f s' % (pkg, sec))
    for name, n, m, d, k, r in CASES:
        case = ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)
        c = case[1]
        out = os.path.join(RS.OUTD, '%s_%s_b40_c6al.txt' % (pkg, name))
        raw, err = ab.run(exe, c, out, 40)
        if raw is None:
            print('%-12s CRASH %s' % (name, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = RS.parse_all(err)

        def iv(key):
            try:
                return int(st.get(key, 0) or 0)
            except (TypeError, ValueError):
                return 0

        qc = iv('qcore'); cor = iv('core'); ce = iv('cells')
        avg_q = qc / max(1, cor); avg_al = iv('alsum') / max(1, ce)
        avg_real = iv('realsum') / max(1, ce)
        gm = iv('gm'); avg_nh = iv('nh') / max(1, gm)
        print('%-14s %s core=%d qcore=%d(%.1f/core) nqx=%d(==m? %s) cells=%d al_avg=%.1f almax=%d '
              'real_avg=%.1f realmin=%d spok=%d qs=%d gm=%d nh/gm=%.2f'
              % (name, 'PASS' if ok else 'FAIL', cor, qc, avg_q, iv('nqx'),
                 'YES' if iv('nqx') == m else 'NO', ce, avg_al, iv('almax'),
                 avg_real, iv('realmin'), iv('spok'), iv('qs'), gm, avg_nh))
        print('               b64=%d b128=%d b256=%d bbig=%d'
              % (iv('b64'), iv('b128'), iv('b256'), iv('bbig')))
        for ln in (err or '').split('\n'):
            if ln.startswith(('STAT ', 'SORT ')):
                print('               ' + ln)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
