# -*- coding: utf-8 -*-
"""c6 `Sigma qn / m = 1.87` 归因探针（v2332-c6qn-dedup 前置，只读包源码）。

目的（唯一）：把 1.87 归到一条具体循环/表达式，证明它是
  R1 核内跨格重复（qOff 划分重叠）、
  R2 跨核切片重叠（Q0i/Q1i 重叠）、
  R3 CSR 多批重入（同一 bid 调多次），
还是
  R4 仪器口径伪影（`qn` 是**每格**的数，却在**每批**锚点上被重复打印）。

四个独立计数，全部按 bid 分核累加（`bn=40` 伪并发，用 __atomic）：
  qncell  : `const int32_t qn = qHi - qLo;` 之后**每格一次**累加 qn
  nbsum   : 每批（`while (q < qm)` 体内）累加 nb        <- 真正处理的查询数
  qnbat   : 同一批锚点重复累加**整格 qn**               <- v2312 的口径，复现 1.87
  qp      : 四个互斥 `for (qp ...)` 查询块循环的进入次数（每格应恰好 1 次）
  ent     : `RadiusGlobalCSR` 每核进入次数（多批重入 = R3）

判据：
  qncell[bid] == Q1i-Q0i  且  Sigma_bid qncell == m   => 无重复（R1/R2 死）
  nbsum[bid]   == Q1i-Q0i  且  Sigma_bid nbsum   == m   => 无重复（查询只处理一次）
  qnbat/m ~= 1.87                                       => 伪影口径复现
  qp[bid] == cells[bid]                                 => 每格只进一个分支（无分支重入）

用法：python -X utf8 -B build\\c6qn_probe.py [包名]
"""
import io
import os
import re
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2332-c6qn-dedup'
BN = 40
OUT = os.path.join(ROOT, 'build', 'c6qn_out')
os.makedirs(OUT, exist_ok=True)
ab.CASE = os.path.join(OUT, '_case_%d.txt' % os.getpid())

# ---------------------------------------------------------------- 计数平面
DECL2 = RS.DECL + (
    'static long long g_c6_ent   = 0;          // CSR 总进入次数\n'
    'static long long g_c6_qpall = 0;          // 四个 qp 循环总进入次数\n'
    'static long long g_c6_ent_b[64];\n'
    'static long long g_c6_q0_b[64];\n'
    'static long long g_c6_q1_b[64];\n'
    'static long long g_c6_m_b[64];\n'
    'static long long g_c6_S_b[64];\n'
    'static long long g_c6_cells_b[64];\n'
    'static long long g_c6_qncell_b[64];\n'
    'static long long g_c6_bat_b[64];\n'
    'static long long g_c6_qnbat_b[64];\n'
    'static long long g_c6_nbsum_b[64];\n'
    'static long long g_c6_qp_b[64];\n'
)

DUMP2 = RS.DUMP + (
    '\nnamespace { struct V2332Dump { ~V2332Dump() {\n'
    '    for (int i = 0; i < 40; ++i) {\n'
    '        fprintf(stderr, "@@P %d %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld\\n",\n'
    '            i, g_c6_q0_b[i], g_c6_q1_b[i], g_c6_m_b[i], g_c6_S_b[i],\n'
    '            g_c6_cells_b[i], g_c6_qncell_b[i], g_c6_bat_b[i], g_c6_qnbat_b[i],\n'
    '            g_c6_nbsum_b[i], g_c6_qp_b[i], g_c6_ent_b[i]);\n'
    '    }\n'
    '    fprintf(stderr, "@@TOT ent=%lld qp=%lld\\n", g_c6_ent, g_c6_qpall);\n'
    '} } g_v2332_dump; }\n'
)

RE_P = re.compile(r'@@P (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)')

# ---------------------------------------------------------------- 注入
FUNC_ENTRY = ('bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {',
              'bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {\n'
              '    const long long _c6b = (long long)a.bid;\n'
              '    { __atomic_fetch_add(&g_c6_ent, 1, __ATOMIC_RELAXED);\n'
              '      __atomic_fetch_add(&g_c6_ent_b[_c6b], 1, __ATOMIC_RELAXED); }')
Q1I = ('const int32_t Q1i = (int32_t)((int64_t)m * (int64_t)(a.bid + 1) / (int64_t)a.bn);',
       'const int32_t Q1i = (int32_t)((int64_t)m * (int64_t)(a.bid + 1) / (int64_t)a.bn);\n'
       '    { g_c6_q0_b[_c6b] = (long long)Q0i; g_c6_q1_b[_c6b] = (long long)Q1i;\n'
       '      g_c6_m_b[_c6b] = (long long)m;   g_c6_S_b[_c6b]  = (long long)S; }')
QNGUARD = ('if (qn <= 0) { continue; }',
           'if (qn > 0) { __atomic_fetch_add(&g_c6_cells_b[_c6b], 1, __ATOMIC_RELAXED);\n'
           '              __atomic_fetch_add(&g_c6_qncell_b[_c6b], (long long)qn, __ATOMIC_RELAXED); }\n'
           '        if (qn <= 0) { continue; }')
BATCH = ('const int32_t w = nb * as;',
         '{ __atomic_fetch_add(&g_c6_bat_b[_c6b], 1, __ATOMIC_RELAXED);\n'
         '  __atomic_fetch_add(&g_c6_qnbat_b[_c6b], (long long)qn, __ATOMIC_RELAXED);\n'
         '  __atomic_fetch_add(&g_c6_nbsum_b[_c6b], (long long)nb, __ATOMIC_RELAXED); }\n'
         '                    const int32_t w = nb * as;')
QP = ('for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {',
      '{ __atomic_fetch_add(&g_c6_qpall, 1, __ATOMIC_RELAXED);\n'
      '                __atomic_fetch_add(&g_c6_qp_b[_c6b], 1, __ATOMIC_RELAXED); }\n'
      '            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {')


def build_exe():
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX %s' % old[:50]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    for old, new in (FUNC_ENTRY, Q1I, QNGUARD, BATCH):
        n = core.count(old)
        assert n == 1, '锚点命中 %d 次: %s' % (n, old[:60])
        core = core.replace(old, new)
    n = core.count(QP[0])
    assert n == 4, 'qp 锚点命中 %d 次（应为 4 个互斥分支）' % n
    core = core.replace(QP[0], QP[1])
    for old, new in RS.INJ:
        assert core.count(old) == 1, 'RS.INJ %s' % old[:50]
        core = core.replace(old, new)
    parts = ['// autogen build/c6qn_probe.py  pkg=%s' % PKG,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             DECL2, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             RS.RUNTIME, drv + DUMP2]
    tu = os.path.join(OUT, '_tu_%s.cpp' % PKG)
    exe = os.path.join(OUT, '_%s.exe' % PKG)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe, time.monotonic() - t0


# name, n, m, k, r   （前 6 条与 build/v2312_c6qn.py 逐字同参，保证 1.87 可复现）
CASES = [
    ('c6_k17_n8192_m12288', 8192, 12288, 17, 0.126),
    ('c6_k17_n8192_m24576', 8192, 24576, 17, 0.126),
    ('c6_k25_n8192_m24576', 8192, 24576, 25, 0.126),
    ('c6_k31_n8192_m24576', 8192, 24576, 31, 0.126),
    ('c6_k17_n4096_m12288', 4096, 12288, 17, 0.126),
    ('c6_k17_n8192_m24576_r2', 8192, 24576, 17, 2.0),
    ('c6_k17_n8192_m24576_r6', 8192, 24576, 17, 6.0),
    ('c6_k9_n8192_m12288_r6', 8192, 12288, 9, 6.0),
]


def main():
    exe, cdt = build_exe()
    log = io.open(os.path.join(OUT, 'probe_log.txt'), 'w', encoding='utf-8', newline='\n')
    log.write('pkg=%s bn=%d 编译 %.1f s\n' % (PKG, BN, cdt))
    print('包=%s  bn=%d  编译 %.1f s' % (PKG, BN, cdt))
    hdr = ('%-26s %-4s %-6s %-6s %-6s %-6s %-6s %-6s %-5s' %
           ('case', 'gold', 'nq/m', 'nbch/m', 'bat/m', 'cells', 'qp/cells', 'ent', 'ok/40'))
    print(hdr)
    log.write(hdr + '\n')
    bad = []
    for (name, n, m, k, r) in CASES:
        c = ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11,
                       nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(OUT, 'x_%s.txt' % name)
        raw, err = ab.run(exe, c, out, BN, 0, 0, 0)
        gold = RS.cmp_gold(raw, c)[0] if raw is not None else None
        rows = [tuple(int(x) for x in mt.groups()) for mt in RE_P.finditer(err or '')]
        ent = qpall = 0
        for ln in (err or '').split('\n'):
            if ln.startswith('@@TOT '):
                for it in ln[6:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        if kv[0] == 'ent':
                            ent = int(kv[1])
                        elif kv[0] == 'qp':
                            qpall = int(kv[1])
        if len(rows) != BN:
            print('%-26s %-4s @@P 行数=%d（应为 40）' % (name, gold, len(rows)))
            bad.append((name, 'rows'))
            continue
        nq = sum(x[6] for x in rows)
        nbc = sum(x[9] for x in rows)
        qnb = sum(x[8] for x in rows)
        cells = sum(x[5] for x in rows)
        qp = sum(x[10] for x in rows)
        entb = sum(x[11] for x in rows)
        okc = sum(1 for x in rows if x[2] - x[1] == x[6] == x[9])
        print('%-26s %-4s %-6.3f %-6.3f %-6.3f %-6d %-6s %-6d %d/40' % (
            name, 'OK' if gold else ('BAD' if gold is False else '?'),
            nq / float(m), nbc / float(m), qnb / float(m), cells,
            '%d/%d' % (qp, cells), ent, okc))
        log.write('\n=== %s  n=%d m=%d k=%d r=%s  gold=%s\n' % (name, n, m, k, r, gold))
        log.write('bid  Q0i    Q1i    owned  cells  qncell  bat  qnbat   nbsum  qp  ent   diff(qncell-owned) diff(nbsum-owned)\n')
        for x in rows:
            bid, q0, q1, mm, S, cl, qc, bt, qb, nbs, qp1, en = x
            own = q1 - q0
            log.write('%3d %6d %6d %6d %6d %7d %4d %7d %7d %4d %4d %6d %6d\n' % (
                bid, q0, q1, own, cl, qc, bt, qb, nbs, qp1, en, qc - own, nbs - own))
        log.write('SUM owned=%d qncell=%d nbsum=%d qnbat=%d cells=%d qp=%d ent=%d | ratios %.4f %.4f %.4f\n' % (
            sum(x[2] - x[1] for x in rows), nq, nbc, qnb, cells, qp, entb,
            nq / float(m), nbc / float(m), qnb / float(m)))
        if not gold:
            bad.append((name, 'DIFF'))
        if nq != m or nbc != m:
            bad.append((name, 'COVER qncell=%d nbsum=%d m=%d' % (nq, nbc, m)))
        if qp != cells:
            bad.append((name, 'QP %d != cells %d' % (qp, cells)))
    log.close()
    print('-' * 110)
    print('结论: %s' % ('全部 PASS' if not bad else 'FAIL %s' % bad))
    print('RESULT: %s' % ('PASS' if not bad else 'FAIL'))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
