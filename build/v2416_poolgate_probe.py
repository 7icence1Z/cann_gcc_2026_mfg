# -*- coding: utf-8 -*-
"""v2416_poolgate_probe —— 只读插桩：c4 / c6 判题形状下「压实臂 vs 标量臂」的成本结构。

回答 lead 第 0 步的三件事：
 1. 进入 spOK==true 的批次的 `real` 分布（min/p25/p50/p75/max）与 `al64` 分布（精确直方图）；
 2. `RadiusSortCalib` 的 `spNmax` 实际返回值 + `spCal` 为真的占比；
 3. 标量臂每个查询要排多少元素（= nhx）、每个 real 对应多少 nhx（命中率）、
    以及插入排序的三种路径各执行多少次（拒绝 / 移位 / 插入）。

只读：只加计数、不改任何冻结文件、不改既有包。
`--flip1` 只在**内存 TU** 上把 `(real >= 64)` 放宽成 `(real >= 1)`（等价于 v2414 的 `real > 0`），
用来观测「v2414 条件下压实臂会看到什么」，不建包、不落盘到 ops/。

用法：python -X utf8 -B build/v2416_poolgate_probe.py <包名> [--flip1]
"""
import io
import os
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2335-us4-fma'
BN = 40

DECL = (
    '// DRVFIX 的 40 线程臂引用这两个（只承接驱动的 CSR 计数，本探针不解读）\n'
    'static long long g_v2202_csr_ok = 0;\n'
    'static long long g_v2202_csr_no = 0;\n'
    'static long long g_pg_realA[4097] = {0};   // spOK==true 批次的 real 精确直方图\n'
    'static long long g_pg_alA[4097] = {0};     // spOK==true 批次的 al64 精确直方图\n'
    'static long long g_pg_realB[4097] = {0};   // spOK==false 批次的 real 精确直方图\n'
    'static long long g_pg_spok = 0, g_pg_nspok = 0;\n'
    'static long long g_pg_srealA = 0, g_pg_srealB = 0;\n'
    'static long long g_pg_snm_nmax = 0, g_pg_snm_lt512 = 0, g_pg_snm_le0 = 0;\n'
    'static long long g_pg_spcal_false = 0;\n'
    'static long long g_pg_qA = 0, g_pg_nhA = 0;   // 压实臂：查询数 / Σnhx\n'
    'static long long g_pg_qB = 0, g_pg_nhB = 0;   // 标量臂：查询数 / Σnhx\n'
    'static long long g_pg_hnA[160] = {0}, g_pg_hnB[160] = {0};  // nhx 直方图\n'
    'static long long g_pg_qnA[256] = {0};   // spOK 批次的 qn 直方图（每格查询数）\n'
    '// AGENTS 9-20：每核分桶（ok / 格数 / 查询数）\n'
    'static long long g_pg_corecell[64] = {0};\n'
    'static long long g_pg_corespok[64] = {0};\n'
    'static long long g_pg_coreq[64] = {0};\n'
    'static long long g_pg_rej = 0;     // cnt>=kk 且 jj>=rw[kk-1] ⇒ 早期拒绝（2 次标量读）\n'
    'static long long g_pg_shift = 0;   // 移位循环体执行次数（每次 1 读 + 1 写）\n'
    'static long long g_pg_insF = 0;    // cnt>=kk 路径的最终插入\n'
    'static long long g_pg_insP = 0;    // cnt<kk  路径的最终插入\n'
    'static long long g_pg_calib = 0;   // RadiusSortCalib 调用次数（= laneprobe 的 calib）\n'
)

DUMP = (
    '\nnamespace { struct PGDump { ~PGDump() {\n'
    '    fprintf(stderr, "PG1 spok=%lld nspok=%lld srealA=%lld srealB=%lld '
    'snm_nmax=%lld snm_lt512=%lld snm_le0=%lld spcal_false=%lld calib=%lld\\n",\n'
    '        g_pg_spok, g_pg_nspok, g_pg_srealA, g_pg_srealB, g_pg_snm_nmax,\n'
    '        g_pg_snm_lt512, g_pg_snm_le0, g_pg_spcal_false, g_pg_calib);\n'
    '    fprintf(stderr, "PG2 qA=%lld nhA=%lld qB=%lld nhB=%lld rej=%lld shift=%lld '
    'insF=%lld insP=%lld\\n",\n'
    '        g_pg_qA, g_pg_nhA, g_pg_qB, g_pg_nhB, g_pg_rej, g_pg_shift,\n'
    '        g_pg_insF, g_pg_insP);\n'
    '    fprintf(stderr, "PGHA");\n'
    '    for (int i = 0; i < 160; ++i) { fprintf(stderr, " %lld", g_pg_hnA[i]); }\n'
    '    fprintf(stderr, "\\nPGHB");\n'
    '    for (int i = 0; i < 160; ++i) { fprintf(stderr, " %lld", g_pg_hnB[i]); }\n'
    '    fprintf(stderr, "\\nA> ");\n'
    '    int lo = 0; bool any = false;\n'
    '    for (int i = 0; i < 4097; ++i) { if (g_pg_realA[i]) { lo = i; any = true; break; } }\n'
    '    for (int i = 0; i < 4097; ++i) { if (g_pg_realA[i]) { fprintf(stderr, "%d:%lld ", i, g_pg_realA[i]); } }\n'
    '    fprintf(stderr, "\\nB> ");\n'
    '    for (int i = 0; i < 4097; ++i) { if (g_pg_realB[i]) { fprintf(stderr, "%d:%lld ", i, g_pg_realB[i]); } }\n'
    '    fprintf(stderr, "\\nC> ");\n'
    '    for (int i = 0; i < 4097; ++i) { if (g_pg_alA[i]) { fprintf(stderr, "%d:%lld ", i, g_pg_alA[i]); } }\n'
    '    fprintf(stderr, "\\nQ> ");\n'
    '    for (int i = 0; i < 256; ++i) { if (g_pg_qnA[i]) { fprintf(stderr, "%d:%lld ", i, g_pg_qnA[i]); } }\n'
    '    fprintf(stderr, "\\nCSR ok=%lld no=%lld\\n", g_v2202_csr_ok, g_v2202_csr_no);\n'
    '    fprintf(stderr, "COREc");\n'
    '    for (int i = 0; i < 64; ++i) { fprintf(stderr, " %lld", g_pg_corecell[i]); }\n'
    '    fprintf(stderr, "\\nCOREs");\n'
    '    for (int i = 0; i < 64; ++i) { fprintf(stderr, " %lld", g_pg_corespok[i]); }\n'
    '    fprintf(stderr, "\\nCOREq");\n'
    '    for (int i = 0; i < 64; ++i) { fprintf(stderr, " %lld", g_pg_coreq[i]); }\n'
    '    fprintf(stderr, "\\n");\n'
    '} } g_pg_dump; }\n'
)

P = '__atomic_fetch_add'

# (1) 臂归属 + real/al64 直方图 + spNmax 实际值（此时 spOK 已定格）
A_ARM = '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);'
N_ARM = (
    '            if (spOK && (!useHalo)) {\n'
    '                %(P)s(&g_pg_corecell[a.bid & 63], 1, __ATOMIC_RELAXED);\n'
    '                %(P)s(&g_pg_corespok[a.bid & 63], 1, __ATOMIC_RELAXED);\n'
    '                %(P)s(&g_pg_spok, 1, __ATOMIC_RELAXED);\n'
    '                %(P)s(&g_pg_srealA, (long long)real, __ATOMIC_RELAXED);\n'
    '                if (real >= 0 && real <= 4096) { %(P)s(&g_pg_realA[real], 1, __ATOMIC_RELAXED); }\n'
    '                if (al64 >= 0 && al64 <= 4096) { %(P)s(&g_pg_alA[al64], 1, __ATOMIC_RELAXED); }\n'
    '                if (qn >= 0 && qn < 256) { %(P)s(&g_pg_qnA[qn], 1, __ATOMIC_RELAXED); }\n'
    '                if (spNmax == (int32_t)RadiusCsrUB<DD>::nmax) { %(P)s(&g_pg_snm_nmax, 1, __ATOMIC_RELAXED); }\n'
    '                if (spNmax <= 0) { %(P)s(&g_pg_snm_le0, 1, __ATOMIC_RELAXED); }\n'
    '                else if (spNmax < 512) { %(P)s(&g_pg_snm_lt512, 1, __ATOMIC_RELAXED); }\n'
    '                if (!spCal) { %(P)s(&g_pg_spcal_false, 1, __ATOMIC_RELAXED); }\n'
    '            } else if (!useHalo) {\n'
    '                %(P)s(&g_pg_corecell[a.bid & 63], 1, __ATOMIC_RELAXED);\n'
    '                %(P)s(&g_pg_nspok, 1, __ATOMIC_RELAXED);\n'
    '                %(P)s(&g_pg_srealB, (long long)real, __ATOMIC_RELAXED);\n'
    '                if (real >= 0 && real <= 4096) { %(P)s(&g_pg_realB[real], 1, __ATOMIC_RELAXED); }\n'
    '            }\n'
    '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);'
) % {'P': P}

# (2) 压实臂：每查询的 nhx
A_NA = '                            const int32_t nhx = (int32_t)nhv[tq];'
N_NA = ('                            const int32_t nhx = (int32_t)nhv[tq];\n'
        '                            %(P)s(&g_pg_coreq[a.bid & 63], 1, __ATOMIC_RELAXED);\n'
        '                            %(P)s(&g_pg_qA, 1, __ATOMIC_RELAXED);\n'
        '                            %(P)s(&g_pg_nhA, (long long)nhx, __ATOMIC_RELAXED);\n'
        '                            if (nhx >= 0 && nhx < 160) { %(P)s(&g_pg_hnA[nhx], 1, __ATOMIC_RELAXED); }'
        ) % {'P': P}

# (3) 标量臂：每查询的 nhx
A_NB = '                    const int32_t nhx = (int32_t)nh;'
N_NB = ('                    const int32_t nhx = (int32_t)nh;\n'
        '                    %(P)s(&g_pg_coreq[a.bid & 63], 1, __ATOMIC_RELAXED);\n'
        '                    %(P)s(&g_pg_qB, 1, __ATOMIC_RELAXED);\n'
        '                    %(P)s(&g_pg_nhB, (long long)nhx, __ATOMIC_RELAXED);\n'
        '                    if (nhx >= 0 && nhx < 160) { %(P)s(&g_pg_hnB[nhx], 1, __ATOMIC_RELAXED); }'
        ) % {'P': P}

# (4) 早期拒绝
A_REJ = '                            if (jj >= rw.GetValue((uint32_t)((int32_t)kk - 1))) { continue; }'
N_REJ = ('                            %(P)s(&g_pg_rej, 1, __ATOMIC_RELAXED);\n'
         '                            if (jj >= rw.GetValue((uint32_t)((int32_t)kk - 1))) { continue; }'
         ) % {'P': P}

# (5) 移位循环体（出现 2 次）
A_SHF = 'rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));'
N_SHF = ('%(P)s(&g_pg_shift, 1, __ATOMIC_RELAXED); '
         'rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));') % {'P': P}

# (6) 两条最终插入（cnt>=kk 与 cnt<kk）
A_IF = ('                                --p;\n'
        '                            }\n'
        '                            rw.SetValue((uint32_t)p, jj);\n'
        '                        } else {')
N_IF = ('                                --p;\n'
        '                            }\n'
        '                            %(P)s(&g_pg_insF, 1, __ATOMIC_RELAXED);\n'
        '                            rw.SetValue((uint32_t)p, jj);\n'
        '                        } else {') % {'P': P}
A_IP = ('                                --p;\n'
        '                            }\n'
        '                            rw.SetValue((uint32_t)p, jj);\n'
        '                            ++cnt;')
N_IP = ('                                --p;\n'
        '                            }\n'
        '                            %(P)s(&g_pg_insP, 1, __ATOMIC_RELAXED);\n'
        '                            rw.SetValue((uint32_t)p, jj);\n'
        '                            ++cnt;') % {'P': P}

A_CAL = 'spNmax = RadiusSortCalib<DD>(u, spPbase, u.sramp, u.off8, spLeg96);'
N_CAL = ('%(P)s(&g_pg_calib, 1, __ATOMIC_RELAXED);\n'
         '                spNmax = RadiusSortCalib<DD>(u, spPbase, u.sramp, u.off8, spLeg96);') % {'P': P}

INJ = [(A_ARM, N_ARM), (A_NA, N_NA), (A_NB, N_NB), (A_REJ, N_REJ),
       (A_IF, N_IF), (A_IP, N_IP), (A_CAL, N_CAL)]

A_GATE = ('bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && '
          '(al64 <= (int32_t)RadiusCsrUB<DD>::nmax));')


def flip_gate(core, lo):
    assert core.count(A_GATE) == 1, 'spOK 门锚点命中 %d' % core.count(A_GATE)
    print('[flip] L4980 门: (real >= 64) -> (real >= %d)  [= v2414 的 real>0 口径]' % lo)
    return core.replace(A_GATE, A_GATE.replace('(real >= 64)', '(real >= %d)' % lo))


CASES = [
    ('c4-n24025-m7585-k64',  24025, 7585, 2, 64, 6.0, 'f32', 0, False),
    ('c6-n5184-m15232-k17',   5184, 15232, 2, 17, 6.0, 'f32', 0, False),
]


def build_exe(pkg, flip=None):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    if flip is not None:
        core = flip_gate(core, flip)
    for old, new in INJ:
        n = core.count(old)
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:80])
        core = core.replace(old, new)
    n = core.count(A_SHF)
    assert n == 2, '移位锚点命中 %d 次（应为 2）' % n
    core = core.replace(A_SHF, N_SHF)
    parts = [
        '// auto (build/v2416_poolgate_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP,
    ]
    tag = '' if flip is None else '_flip%d' % flip
    tu = os.path.join(RS.OUTD, '_tu_pg_%s%s.cpp' % (pkg, tag))
    exe = os.path.join(RS.OUTD, '_pg_%s%s.exe' % (pkg, tag))
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-4000:])
        raise SystemExit('compile failed')
    return exe


def kv(err, pre):
    d = {}
    for ln in (err or '').split('\n'):
        if not ln.startswith(pre):
            continue
        for it in ln[len(pre):].strip().split():
            p = it.split('=', 1)
            if len(p) == 2:
                try:
                    d[p[0]] = int(p[1])
                except ValueError:
                    pass
    return d


def body_list(err, pre):
    out = []
    for ln in (err or '').split('\n'):
        if ln.startswith(pre):
            out = [int(x) for x in ln[len(pre):].strip().split()]
    return out


def pct(hist, q):
    tot = sum(hist)
    if tot <= 0:
        return None
    need = max(1, (int(tot * q + 0.9999)))
    acc = 0
    for i, c in enumerate(hist):
        acc += c
        if acc >= need:
            return i
    return len(hist) - 1


def stat(hist):
    tot = sum(hist)
    if tot <= 0:
        return None
    mean = sum(i * c for i, c in enumerate(hist)) / float(tot)
    lo = min(i for i, c in enumerate(hist) if c)
    hi = max(i for i, c in enumerate(hist) if c)
    return dict(n=tot, mn=lo, p25=pct(hist, 0.25), p50=pct(hist, 0.50),
                p75=pct(hist, 0.75), mx=hi, mean=mean)


def main():
    flip = 1 if '--flip1' in sys.argv else None
    exe = build_exe(PKG, flip)
    print('pkg=%s bn=%d flip=%s' % (PKG, BN, flip))
    for (nm, n, m, d, k, r, dt, ign, same) in CASES:
        c = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'pg_%s%s.txt' % (nm, '' if flip is None else '_f'))
        raw2, err = ab.run(exe, c, out, BN)
        if raw2 is None:
            print('%-22s CRASH %s' % (nm, (err or '')[-300:]))
            continue
        ok, msg, det = RS.cmp_gold(raw2, c)
        d1 = kv(err, 'PG1 ')
        d2 = kv(err, 'PG2 ')
        hA = body_list(err, 'PGHA')
        hB = body_list(err, 'PGHB')
        rA = {}
        for ln in (err or '').split('\n'):
            if ln.startswith('A> '):
                for it in ln[3:].split():
                    a, b = it.split(':')
                    rA[int(a)] = int(b)
        rB = {}
        for ln in (err or '').split('\n'):
            if ln.startswith('B> '):
                for it in ln[3:].split():
                    a, b = it.split(':')
                    rB[int(a)] = int(b)
        alA = {}
        for ln in (err or '').split('\n'):
            if ln.startswith('C> '):
                for it in ln[3:].split():
                    a, b = it.split(':')
                    alA[int(a)] = int(b)
        qnA = {}
        for ln in (err or '').split('\n'):
            if ln.startswith('Q> '):
                for it in ln[3:].split():
                    a, b = it.split(':')
                    qnA[int(a)] = int(b)
        ccell = body_list(err, 'COREc')
        cspok = body_list(err, 'COREs')
        cq = body_list(err, 'COREq')
        csr = kv(err, 'CSR ')
        print('\n=== %s  %s ===' % (nm, 'PASS' if ok else 'FAIL %s' % msg))
        spok = d1.get('spok', 0)
        nspok = d1.get('nspok', 0)
        print('  [1] spOK 批次=%d  !spOK=%d' % (spok, nspok))
        for tagv, hh in (('real (spOK 批次)', max(rA or {0: 0}) and
                          [rA.get(i, 0) for i in range(0, max(rA) + 1)]),
                         ('al64 (spOK 批次)', max(alA or {0: 0}) and
                          [alA.get(i, 0) for i in range(0, max(alA) + 1)])):
            s = stat(hh if isinstance(hh, list) else [])
            if s:
                print('      %-16s min=%d p25=%d p50=%d p75=%d max=%d mean=%.2f  (Σ=%d)'
                      % (tagv, s['mn'], s['p25'], s['p50'], s['p75'], s['mx'],
                         s['mean'], s['n']))
            else:
                print('      %-16s (空)' % tagv)
        sB = stat([rB.get(i, 0) for i in range(0, (max(rB) + 1) if rB else 0)] or [])
        if sB:
            print('      %-16s min=%d p25=%d p50=%d p75=%d max=%d mean=%.2f  (Σ=%d)'
                  % ('real (!spOK 批次)', sB['mn'], sB['p25'], sB['p50'], sB['p75'],
                     sB['mx'], sB['mean'], sB['n']))
        print('  [2] spNmax==nmax %d 次 ; <512 %d 次 ; <=0 %d 次 ; spCal 假 %d 次'
              % (d1.get('snm_nmax', 0), d1.get('snm_lt512', 0),
                 d1.get('snm_le0', 0), d1.get('spcal_false', 0)))
        print('      calib（RadiusSortCalib 调用次数，= laneprobe 的 calib）= %d  '
              '（40 核上限 40 ⇒ %s）'
              % (d1.get('calib', 0),
                 '40/40 核都建了表' if d1.get('calib', 0) >= BN else '未覆盖全部核'))
        qA, nhA, qB, nhB = (d2.get('qA', 0), d2.get('nhA', 0),
                            d2.get('qB', 0), d2.get('nhB', 0))
        print('  [3] 压实臂: 查询=%d Σnhx=%d  %.2f 命中/查询' %
              (qA, nhA, nhA / float(max(1, qA))))
        print('      标量臂: 查询=%d Σnhx=%d  %.2f 命中/查询' %
              (qB, nhB, nhB / float(max(1, qB))))
        if qB:
            print('      标量臂插入排序: 拒绝=%d  移位=%d  插入=%d  (%.2f 次移位/命中, %.2f 次标量访问/命中)'
                  % (d2.get('rej', 0), d2.get('shift', 0),
                     d2.get('insF', 0) + d2.get('insP', 0),
                     d2.get('shift', 0) / float(max(1, nhB)),
                     (nhB + d2.get('rej', 0) + 2 * d2.get('shift', 0)
                      + d2.get('insF', 0) + d2.get('insP', 0)) / float(max(1, nhB))))
        for lbl, srl, nn in (('压实臂', d1.get('srealA', 0), nhA),
                             ('标量臂', d1.get('srealB', 0), nhB)):
            if srl:
                print('      %s Σreal=%d ⇒ 命中率 Σnhx/Σreal = %.4f' % (lbl, srl, nn / float(srl)))
        sA = stat(hA)
        if sA:
            print('      nhx(压实臂) min=%d p50=%d max=%d' % (sA['mn'], sA['p50'], sA['mx']))
        sB2 = stat(hB)
        if sB2:
            print('      nhx(标量臂) min=%d p50=%d max=%d' % (sB2['mn'], sB2['p50'], sB2['mx']))
        if qnA:
            qh = [qnA.get(i, 0) for i in range(0, max(qnA) + 1)]
            s = stat(qh)
            print('  [4] qn(spOK 批次) min=%d p25=%d p50=%d p75=%d max=%d mean=%.2f'
                  % (s['mn'], s['p25'], s['p50'], s['p75'], s['mx'], s['mean']))
            cum = 0
            for i, cc in enumerate(qh):
                cum += cc
                if cc and (i in (1, 2, 3, 4, 8)):
                    print('      qn=%d 及以下 累计占比 %.1f%%' % (i, 100.0 * cum / s['n']))
        # AGENTS §9 ⑳：每核 ok / 格数 / Σnq==m
        nz = [c for c in ccell[:BN] if c > 0]
        print('  [5] §9(20) bn=%d : CSR ok=%d no=%d | 有格核数=%d/%d | 每核格数 min=%d max=%d | Σnq=%d (m=%d) %s'
              % (BN, csr.get('ok', 0), csr.get('no', 0), len(nz), BN,
                 (min(nz) if nz else 0), (max(nz) if nz else 0),
                 sum(cq[:BN]), m, 'OK' if sum(cq[:BN]) == m else 'MISMATCH'))
        print('      per-core ok(返回值真) 0/1: %s'
              % ''.join('1' if csr.get('ok', 0) == BN else '?'))
        print('      per-core Σnq: %s' % ','.join(str(x) for x in cq[:BN]))
        print('      per-core 格数: %s' % ','.join(str(x) for x in ccell[:BN]))
        print('      per-core 走压实臂的格数: %s' % ','.join(str(x) for x in cspok[:BN]))


if __name__ == '__main__':
    main()
