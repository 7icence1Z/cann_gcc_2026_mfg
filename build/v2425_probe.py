# -*- coding: utf-8 -*-
"""[v2425-c6poolbatch] 插桩探针：③ 池面跨 run 合批的**守卫通过率 / 实省发数**。

判据（lead 施工单第 3 条）：
  · `p_chk`  = 守卫被检查的次数（每个池重建一次）
  · `p_runs` = Σ`nsl`（应该 ≈ 26 × 核数，Step A 口径）
  · `p_eq`   = `sCnt[s] == ucn` 成立的 run 数（"26 run 中 ccnt 相等的 run 数"）
  · `p_merge`= 合批臂真执行次数；`p_sav` = 实际省下的 `DataCopyPad` 下发数
  · 每核 `ok=0/1` + `Σnq == m`（`AGENTS §9⑳`）
⛔ 不改 `ops/radius/` 任何文件：只在 `extract_core()` 的**副本**上插桩。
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

OUT = os.path.join(ROOT, 'build', 'v2425_probe_out')
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2425-c6poolbatch'
BN = 40
ONLY = sys.argv[2] if len(sys.argv) > 2 else ''

# (name, n, m, d, k, r, half)
CASES = [
    ('c6-n5184-m15232-k17-f32', 5184, 15232, 2, 17, 6.0, 400),
    ('c6-n4096-m15232-k31-f32', 4096, 15232, 2, 31, 6.0, 400),
    ('trunc-c6-k17-r32',       5184, 15232, 2, 17, 32.0, 400),
]

CNT = ['p_chk', 'p_runs', 'p_eq', 'p_merge', 'p_sav', 'p_fb', 'p_call',
       'tw_sp', 'tw_no', 'tr_s6', 's6b', 's6nb', 'q_rowd']
DECL = RS.DECL + ''.join('static long long g_%s = 0;\n' % n for n in CNT) + (
    'static long long g_p5_dbg[6];\n'
    'static long long g_p5_e[36];\n'
    'static long long g_p5_h[32];\n'
    'static long long g_p5_cnt = 0;\n'
    'static long long g_p5_nq[64];\n'
    'static long long g_p5_ok[64];\n')

DUMP = RS.DUMP + (
    '\nnamespace { struct P5Dump { ~P5Dump() {\n'
    '    fprintf(stderr, "P5R'
    + ''.join(' %s=%%lld' % n for n in CNT) + '\\n",\n        '
    + ', '.join('g_' + n for n in CNT) + ');\n'
    '    fprintf(stderr, "P5D nsl=%lld ucn=%lld ust=%lld ucn1=%lld ust1=%lld qn=%lld\\n",\n'
    '        g_p5_dbg[0], g_p5_dbg[1], g_p5_dbg[2], g_p5_dbg[3], g_p5_dbg[4], g_p5_dbg[5]);\n'
    '    for (int q = 0; q < 40; ++q) { fprintf(stderr, "P5C %d %lld %lld\\n", q, g_p5_nq[q], g_p5_ok[q]); }\n'
    '    for (int e = 0; e < 12; ++e) { fprintf(stderr, "P5E %d bid=%lld nq=%lld q0=%lld\\n", e,'
    ' g_p5_e[e*3], g_p5_e[e*3+1], g_p5_e[e*3+2]); }\n'
    '    for (int h = 2; h < 32; ++h) { if (g_p5_h[h]) { fprintf(stderr, "P5H nsl=%d 次数=%lld\\n", h, g_p5_h[h]); } }\n'
    '} } g_p5_dump; }\n')

A = '__atomic_fetch_add(&g_%s, %s, __ATOMIC_RELAXED);\n'

INJ = [
    # ---- 守卫：被检查次数 / Σrun / nsl 直方图 / 一次性形状 ----
    ('            if (uniP) {\n'
     '                for (int32_t s = 1; s < nsl; ++s) {',
     '            if (uniP) {\n' + (A % ('p_chk', '1')) + (A % ('p_runs', '(long long)nsl')) +
     '                __atomic_fetch_add(&g_p5_h[nsl & 31], 1, __ATOMIC_RELAXED);\n'
     '                if (g_p5_dbg[0] == 0) {\n'
     '                    g_p5_dbg[0] = (long long)nsl;\n'
     '                    g_p5_dbg[1] = (long long)ucn;\n'
     '                    g_p5_dbg[2] = (long long)ust;\n'
     '                    if (nsl > 1) {\n'
     '                        g_p5_dbg[3] = (long long)sCnt[1];\n'
     '                        g_p5_dbg[4] = (long long)(int32_t)u.cOff.GetValue((uint32_t)sCell[1]);\n'
     '                    }\n'
     '                    g_p5_dbg[5] = (long long)qn;\n'
     '                }\n'
     '                for (int32_t s = 1; s < nsl; ++s) {', 1),
    # ---- 逐 run 的 sCnt 相等计数 ----
    ('                    if ((sCnt[s] != ucn) ||',
     '                    if (sCnt[s] == ucn) { ' + (A % ('p_eq', '1')).strip() + ' }\n'
     '                    if ((sCnt[s] != ucn) ||', 1),
    # ---- 合批臂真跑 + 实省发数 ----
    ('                const uint32_t sB = (uint32_t)(ucn * 4);',
     (A % ('p_merge', '1')) +
     (A % ('p_sav', '(long long)((nsl - 1) * ((DD == 3) ? 4 : 3))')) +
     '                const uint32_t sB = (uint32_t)(ucn * 4);', 1),
    # ---- 回退分支 ----
    ('            } else {\n            for (int32_t s = 0; s < nsl; ++s) {\n'
     '                const int32_t ccnt = sCnt[s];\n'
     '                const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);',
     '            } else {\n' + (A % ('p_fb', '1')) +
     '            for (int32_t s = 0; s < nsl; ++s) {\n'
     '                const int32_t ccnt = sCnt[s];\n'
     '                const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);', 1),
    # ---- ② 尾槽写 ----
    ('if (kW && (!kScal)) { PipeBarrier<PIPE_ALL>(); rw.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt); }',
     'if (kW && (!kScal)) { ' + (A % ('tw_sp', '1')).strip() +
     ' PipeBarrier<PIPE_ALL>(); rw.SetValue((uint32_t)(kk8 - 1), (int32_t)cnt); }', 1),
    ('if (kW && (!kScal)) { u.row32.SetValue((uint32_t)(tq * kk8 + (kk8 - 1)), (int32_t)cnt); }',
     'if (kW && (!kScal)) { ' + (A % ('tw_no', '1')).strip() +
     ' u.row32.SetValue((uint32_t)(tq * kk8 + (kk8 - 1)), (int32_t)cnt); }', 1),
    # ---- ② 阶段 6 回读 ----
    ('for (int32_t rq = 0; rq < nb; ++rq) {',
     'for (int32_t rq = 0; rq < nb; ++rq) { ' + (A % ('tr_s6', '1')).strip(), 1),
    ('DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],',
     (A % ('s6b', '1')) + (A % ('s6nb', '(long long)nb')) +
     '            DataCopyPad(u.row32, gST[(uint32_t)((q0 + tb) * rst)],', 1),
    # ---- 逐行写回（对照量：应当仍 = m） ----
    ('DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32[(uint32_t)(tq * kk8)],',
     (A % ('q_rowd', '1')) + '                            DataCopyPad(gST[(uint32_t)(qi * rst)],'
     ' u.row32[(uint32_t)(tq * kk8)],', 1),
    # ---- 每核 nq / ok ----
    ('    const int64_t npt = p1 - p0, nq = q1 - q0;',
     '    const int64_t npt = p1 - p0, nq = q1 - q0;\n'
     '    { const int32_t bi = (int32_t)(a.bid & 63); g_p5_nq[bi] += nq;\n'
     '      const long long sl = __atomic_fetch_add(&g_p5_cnt, 1, __ATOMIC_RELAXED);\n'
     '      if (sl < 12) { g_p5_e[sl*3] = (long long)a.bid; g_p5_e[sl*3+1] = (long long)nq;'
     ' g_p5_e[sl*3+2] = (long long)q0; } }', 1),
    ('    return true;\n}',
     '    { const int32_t bi = (int32_t)(a.bid & 63); g_p5_ok[bi] = 1; }\n    return true;\n}', 6),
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
        '// auto (build/v2425_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP,
    ]
    tag = '_c6p_' + pkg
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
    print('=' * 118)
    print('[v2425_probe] %s   bn=%d   编译 %.1f s' % (PKG, BN, cdt))
    print('=' * 118)
    for (name, n, m, d, k, r, half) in CASES:
        if ONLY and ONLY not in name:
            continue
        c = ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32',
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=False, bx=1, by=1, half=half)[1]
        out = os.path.join(OUT, 'c6p_%s.txt' % name)
        raw, err = ab.run(exe, c, out, BN)
        if raw is None:
            print('%-26s CRASH %s' % (name, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st, core = {}, {}
        for ln in (err or '').split('\n'):
            if ln.startswith('P5R '):
                for it in ln[4:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2 and kv[0] in CNT:
                        st[kv[0]] = int(kv[1])
            elif ln.startswith('P5C '):
                f = ln[4:].split()
                if len(f) == 3:
                    core[int(f[0])] = (int(f[1]), int(f[2]))
            elif ln.startswith('P5H '):
                st.setdefault('_h', []).append(ln[4:])
            elif ln.startswith('P5D '):
                st['_dbg'] = ln[4:]
            elif ln.startswith('P5E '):
                st.setdefault('_ent', []).append(ln[4:])
            elif ln.startswith('SORT '):
                for it in ln[5:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        st['S_' + kv[0]] = int(kv[1])
        with io.open(os.path.join(OUT, 'c6p_%s.log' % name), 'w', encoding='utf-8',
                     newline='\n') as f:
            f.write((err or ''))
        snq = sum(v[0] for v in core.values())
        nok = sum(v[1] for v in core.values())
        chk = st.get('p_chk', 0) or 1
        print('\n%s   %s   m=%d k=%d n=%d r=%.1f half=%d   (bn=%d)' % (name, 'PASS' if ok else 'FAIL', m, k, n, r, half, BN))
        if not ok:
            print('   DIFF %s %s' % (msg, det))
        print('   包络: csr_ok=%d/40  Σnq=%d (m=%d %s)  ok核=%d  逐行DMA=%d'
              % (st.get('S_csrok', 0), snq, m, '==' if snq == m else '!=', nok, st.get('q_rowd', 0)))
        print('   守卫: 检查=%d次  Σrun=%d (%.1f run/次)  其中 sCnt 相等=%d  run'
              % (chk, st.get('p_runs', 0), st.get('p_runs', 0) / float(chk), st.get('p_eq', 0)))
        print('   合批: 真跑=%d  回退=%d  **实省下发=%d 次** = %.2f 发/核 = %.1f 发/查询'
              % (st.get('p_merge', 0), st.get('p_fb', 0), st.get('p_sav', 0),
                 st.get('p_sav', 0) / 40.0, st.get('p_sav', 0) / float(snq or 1) * 380.8))
        print('   ②尾槽: 写spOK=%d 写!spOK=%d 阶段6读=%d (阶段6 批=%d Σnb=%d)'
              % (st.get('tw_sp', 0), st.get('tw_no', 0), st.get('tr_s6', 0),
                 st.get('s6b', 0), st.get('s6nb', 0)))
        if '_dbg' in st:
            print('   [形状] ' + st['_dbg'])
        for e in st.get('_ent', [])[:12]:
            print('   [入口] ' + e)
        if st.get('_h'):
            print('   [nsl 直方图] ' + '  '.join(st['_h']))
        if ONLY:
            print('   [每核] ' + ' '.join('%d:%d/%d' % (q2, core[q2][0], core[q2][1]) for q2 in sorted(core)))


if __name__ == '__main__':
    main()
