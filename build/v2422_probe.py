# -*- coding: utf-8 -*-
"""[v2422-c6rowbatch] 插桩探针：证明合批臂**真跑**、报 nb̄、报尾槽读写、找截断夹具。

判据（lead 门禁 ③）：
  · `m_merge > 0`（合批臂在判题形状上真执行）＋ 实际 `nb̄`
  · `m_mergerows / m_merge` = 合批臂平均行数
  · `q_rowd`（逐行 DMA 次数）必须 ≈ `q_qif1`（= 非 spOK 查询数）在"全连续"时的一个下界
  · `q_full > 0` ⇒ 截断分支（`cnt >= kk`）真的被执行过
⛔ 不改任何 `ops/radius/` 文件：只在 `ab.SIM.extract_core()` 的**副本**上插桩。
"""
import io
import os
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab

OUT = os.path.join(ROOT, 'build', 'v2422_probe_out')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2422-c6rowbatch'
BN = 40
ONLY = sys.argv[2] if len(sys.argv) > 2 else ''

# (name, n, m, d, k, r, half)   —— 前两条 = 判题 c6 形状；其余 = 截断夹具候选
CASES = [
    ('c6-n5184-m15232-k17-f32', 5184, 15232, 2, 17, 6.0, 400),
    ('c6-n4096-m15232-k31-f32', 4096, 15232, 2, 31, 6.0, 400),
    ('tr-n5184-k17-r32',       5184, 15232, 2, 17, 32.0, 400),
    ('tr-n5184-k17-r48',       5184, 15232, 2, 17, 48.0, 400),
    ('tr-n5184-k9-r32',        5184, 15232, 2, 9, 32.0, 400),
    ('tr-n4096-k31-r48',       4096, 15232, 2, 31, 48.0, 400),
]

CNT = [
    # 包络 / 合批
    'b_cnt', 'b_nb', 'm_guard', 'm_merge', 'm_mergerows', 'm_fall',
    # 写回
    'q_qif1', 'q_rowd', 'q_full', 'q_rmax', 'q_ins',
    # 尾槽
    'tw_sp', 'tw_no', 'tr_s6',
    # 阶段 6
    's6b', 's6nb', 's6_rd',
]
DECL = RS.DECL + ''.join('static long long g_%s = 0;\n' % n for n in CNT) + (
    'static long long g_c6r_dbg[8];\n'
    'static long long g_c6r_nq[64];\n'
    'static long long g_c6r_ok[64];\n')

DUMP = RS.DUMP + (
    '\nnamespace { struct C6RDump { ~C6RDump() {\n'
    '    fprintf(stderr, "C6R'
    + ''.join(' %s=%%lld' % n for n in CNT) + '\\n",\n        '
    + ', '.join('g_' + n for n in CNT) + ');\n'
    '    fprintf(stderr, "C6RD q=%lld qi0=%lld q1=%lld q2=%lld q3=%lld nb=%lld\\n",\n'
    '        g_c6r_dbg[0], g_c6r_dbg[1], g_c6r_dbg[2], g_c6r_dbg[3], g_c6r_dbg[5], g_c6r_dbg[4]);\n'
    '    for (int q = 0; q < 40; ++q) { fprintf(stderr, "C6RC %d %lld %lld\\n", q, g_c6r_nq[q], g_c6r_ok[q]); }\n'
    '} } g_c6r_dump; }\n')

A = '__atomic_fetch_add(&g_%s, %s, __ATOMIC_RELAXED);\n'

INJ = [
    # ---- 包络 ----
    ('const int32_t w = nb * as;',
     (A % ('b_cnt', '1')) + (A % ('b_nb', '(long long)nb')) +
     '                    const int32_t w = nb * as;', 1),
    # ---- 合批臂 ----
    ('if (kW && (!kScal) && (nb > 1)) {',
     'if (kW && (!kScal) && (nb > 1)) { ' + (A % ('m_guard', '1')).strip(), 1),
    ('                    if (kwCont) {',
     '                    if (kwCont) { ' + (A % ('m_merge', '1')).strip() +
     ' ' + (A % ('m_mergerows', '(long long)nb')).strip(), 1),
    # 一次性 dump：bid==0 第一批的 q / qi0m / qif[q..q+2] / nb（查 qif 到底是不是连续）
    ('        qi0m = (int64_t)(int32_t)u.qif.GetValue((uint32_t)q);',
     '        qi0m = (int64_t)(int32_t)u.qif.GetValue((uint32_t)q);\n'
     '        if ((a.bid == 0) && (g_c6r_dbg[0] == 0)) {\n'
     '            g_c6r_dbg[0] = (long long)q + 1;\n'
     '            g_c6r_dbg[1] = (long long)qi0m;\n'
     '            g_c6r_dbg[2] = (long long)(int32_t)u.qif.GetValue((uint32_t)(q + 1));\n'
     '            g_c6r_dbg[3] = (long long)(int32_t)u.qif.GetValue((uint32_t)(q + 2));\n'
     '            g_c6r_dbg[4] = (long long)nb;\n'
     '            g_c6r_dbg[5] = (long long)(int32_t)u.qif.GetValue((uint32_t)(q + 3));\n'
     '        }', 1),
    # `m_fall = m_guard - m_merge`（不必单独埋点：guard 只在 nb>1 且 kW&&!kScal 时进入）
    # ---- 逐行 DMA / 截断 ----
    ('DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],',
     (A % ('q_rowd', '1')) + '                            DataCopyPad(gST[(uint32_t)(qi * rst)],'
     ' u.row32[(uint32_t)(tq * kk8)],', 1),
    ('if (cnt >= (int32_t)kk) {',
     'if (cnt >= (int32_t)kk) { ' + (A % ('q_full', '1')).strip(), 1),
    ('if (jj >= rw.GetValue((uint32_t)((int32_t)kk - 1))) { continue; }',
     'if (jj >= rw.GetValue((uint32_t)((int32_t)kk - 1))) { '
     + (A % ('q_rmax', '1')).strip() + ' continue; }', 1),
    ('rw.SetValue((uint32_t)p, jj);',
     '{ ' + (A % ('q_ins', '1')).strip() + ' rw.SetValue((uint32_t)p, jj); }', 2),
    ('                    for (int32_t tq = 0; tq < nb; ++tq) {\n'
     '                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
     '                    uint64_t nh = 0;',
     '                    for (int32_t tq = 0; tq < nb; ++tq) {\n' + (A % ('q_qif1', '1')) +
     '                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
     '                    uint64_t nh = 0;', 1),
    # ---- 尾槽写 ----
    ('if (kW && (!kScal)) { PipeBarrier<PIPE_ALL>(); rw.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt); }',
     'if (kW && (!kScal)) { ' + (A % ('tw_sp', '1')).strip() +
     ' PipeBarrier<PIPE_ALL>(); rw.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt); }', 1),
    ('if (kW && (!kScal)) { u.row32.SetValue((uint32_t)(tq * kk8 + (kk8 - 1)), (int32_t)cnt); }',
     'if (kW && (!kScal)) { ' + (A % ('tw_no', '1')).strip() +
     ' u.row32.SetValue((uint32_t)(tq * kk8 + (kk8 - 1)), (int32_t)cnt); }', 1),
    # ---- 阶段 6 ----
    ('DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],',
     (A % ('s6b', '1')) + (A % ('s6nb', '(long long)nb')) +
     '            DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],', 1),
    ('for (int32_t rq = 0; rq < nb; ++rq) {',
     'for (int32_t rq = 0; rq < nb; ++rq) { ' + (A % ('tr_s6', '1')).strip(), 1),
    ('DataCopyPad(gO1[(uint32_t)((q0 + tb) * kk)], u.row64(),',
     (A % ('s6_rd', '1')) + '            DataCopyPad(gO1[(uint32_t)((q0 + tb) * kk)], u.row64(),', 1),
    # ---- 每核 nq / ok ----
    ('    const int64_t npt = p1 - p0, nq = q1 - q0;',
     '    const int64_t npt = p1 - p0, nq = q1 - q0;\n'
     '    { const int32_t bi = (int32_t)(a.bid & 63); g_c6r_nq[bi] += nq; }', 1),
    ('    return true;\n}',
     '    { const int32_t bi = (int32_t)(a.bid & 63); g_c6r_ok[bi] = 1; }\n    return true;\n}', 6),
]


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for it in RS.INJ:
        old, new = it[0], it[1]
        assert core.count(old) == 1, 'RS.INJ 锚点命中 %d: %s' % (core.count(old), old[:70])
        core = core.replace(old, new)
    for old, new, n in INJ:
        got = core.count(old)
        assert got == n, '锚点期望 %d 实得 %d: %s' % (n, got, old[:90])
        core = core.replace(old, new)
    parts = [
        '// auto (build/v2422_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP,
    ]
    tag = '_c6r_' + pkg
    tu = os.path.join(OUT, '_tu%s.cpp' % tag)
    exe = os.path.join(OUT, '_%s.exe' % tag)
    os.makedirs(OUT, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe, time.monotonic() - t0


def main():
    exe, cdt = build_exe(PKG)
    print('=' * 128)
    print('[v2422_probe] %s   bn=%d   编译 %.1f s' % (PKG, BN, cdt))
    print('=' * 128)
    for (name, n, m, d, k, r, half) in CASES:
        if ONLY and ONLY not in name:
            continue
        c = ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32',
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=False, bx=1, by=1, half=half)[1]
        out = os.path.join(OUT, 'c6r_%s.txt' % name)
        raw, err = ab.run(exe, c, out, BN)
        if raw is None:
            print('%-26s CRASH %s' % (name, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = {}
        core = {}
        for ln in (err or '').split('\n'):
            if ln.startswith('C6R '):
                for it in ln[4:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2 and kv[0] in CNT:
                        st[kv[0]] = int(kv[1])
            elif ln.startswith('C6RC '):
                f = ln[5:].split()
                if len(f) == 3:
                    core[int(f[0])] = (int(f[1]), int(f[2]))
            elif ln.startswith('SORT '):
                for it in ln[5:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        st['S_' + kv[0]] = int(kv[1])
        with io.open(os.path.join(OUT, 'c6r_%s.log' % name), 'w', encoding='utf-8',
                     newline='\n') as f:
            f.write((err or ''))
        q = st.get('q_qif1', 0)
        nq = q or 1
        s6n = st.get('s6nb', 0) or 1
        snq = sum(v[0] for v in core.values())
        nok = sum(v[1] for v in core.values())
        print('\n%s   %s   m=%d k=%d n=%d r=%.1f half=%d   (bn=%d)' % (name, 'PASS' if ok else 'FAIL', m, k, n, r, half, BN))
        if not ok:
            print('   DIFF %s %s' % (msg, det))
        print('   包络: 非spOK查询=%d (%.2f/核)  批=%d  Σnb=%d  nb̄=%.2f  csr_ok=%d/40  Σnq=%d  ok核=%d'
              % (q, q / 40.0, st.get('b_cnt', 0), st.get('b_nb', 0),
                 st.get('b_nb', 0) / float(st.get('b_cnt', 0) or 1),
                 st.get('S_csrok', 0), snq, nok))
        print('   合批臂: guard=%d merge=%d (行=%d, nb̄=%.2f) fallback=%d  逐行DMA=%d'
              % (st.get('m_guard', 0), st.get('m_merge', 0), st.get('m_mergerows', 0),
                 st.get('m_mergerows', 0) / float(st.get('m_merge', 0) or 1),
                 st.get('m_guard', 0) - st.get('m_merge', 0), st.get('q_rowd', 0)))
        print('   尾槽:  写spOK=%d 写!spOK=%d 阶段6读=%d  (阶段6 批=%d Σnb=%d nb̄=%.2f)'
              % (st.get('tw_sp', 0), st.get('tw_no', 0), st.get('tr_s6', 0),
                 st.get('s6b', 0), st.get('s6nb', 0), st.get('s6nb', 0) / float(st.get('s6b', 0) or 1)))
        print('   截断:  满行(cnt>=kk)=%d  尾比较continue=%d  插入=%d' % (st.get('q_full', 0), st.get('q_rmax', 0), st.get('q_ins', 0)))
        for ln in (err or '').split('\n'):
            if ln.startswith('C6RD '):
                print('   [qif] ' + ln[5:])
        if ONLY:
            print('   [每核] ' + ' '.join('%d:%d/%d' % (q2, core[q2][0], core[q2][1]) for q2 in sorted(core)))


if __name__ == '__main__':
    main()
