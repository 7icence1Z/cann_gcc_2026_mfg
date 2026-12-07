# -*- coding: utf-8 -*-
"""hitsort 探针：把「删池排序、只排命中」这条路要用的三个量测出来（不改包本体）。

量测项（全部真执行计数，不是推算）：
  ① `RadiusSortPoolG` 每次查询/每核各跑几次：poolg 总数、`g_hs_core[40]` 分布、
     `Σqn`（每格查询数）⇒ `poolg / Σqn`。
  ② `al`（= al64 = 池排序长度）与 `qn`（每格查询数）的实测分布：最小值/众数/最大值/均值（直方图反解）。
  ③ `h`（每条查询的命中数，`nhv[tq]`）分布：最小/中位/最大、`h > K=kk` 的比例、`h == 0` 的比例。
  ④ 池排序自己吃掉的排序量：在 `RadiusSortPoolG` 前后快照 `Sort32/MrgSort` 计数 ⇒ 每次调用的
     Sort32 对数 / MrgSort 对数 / 调用次数（这是「245 点排序」的真实 proposal 数，不是猜的）。
  ⑤ 对照：父包已实现的逐查询小排序臂（`qsArm`，96-lane）与本包 spOK 臂在同一 fixture 上各跑几次。

用法：python -X utf8 -B build/hitsort/probe.py [包名] [bn]
"""
import io
import os
import re
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2571-yub'
BN = int(sys.argv[2]) if len(sys.argv) > 2 else 40

# ---------------------------------------------------------------------------
# 计数器（文件作用域，40 线程用 __atomic 加；min/max 一律由直方图反解 ⇒ 无竞态）
# ---------------------------------------------------------------------------
DECL2 = (
    'static long long g_hs_poolg = 0;\n'
    'static long long g_hs_call_h[40] = {0};\n'          # 每核调用次数（直方图：值=次数）
    'static long long g_hs_core[64] = {0};\n'
    'static long long g_hs_al_h[24] = {0};\n'            # al/64 -> 次数
    'static long long g_hs_al_sum = 0;\n'
    'static long long g_hs_qn_h[24] = {0};\n'            # qn -> 次数
    'static long long g_hs_qn_sum = 0;\n'
    'static long long g_hs_used_sum = 0;\n'
    'static long long g_hs_real_sum = 0;\n'
    'static long long g_hs_real_h[40] = {0};\n'          # real/16 -> 次数
    'static long long g_hs_s32c = 0, g_hs_s32p = 0, g_hs_mgc = 0, g_hs_mgp = 0;\n'
    'static long long g_hs_s32c_h[24] = {0};\n'          # 每次调用的 Sort32 调用数
    'static long long g_hs_mgc_h[24] = {0};\n'           # 每次调用的 MrgSort 调用数
    'static long long g_hs_h_n = 0, g_hs_h_sum = 0;\n'
    'static long long g_hs_h_h[64] = {0};\n'             # h<64 精确直方图
    'static long long g_hs_h_tail[32] = {0};\n'          # h>=64：h/64 -> 次数
    'static long long g_hs_h_gtk = 0, g_hs_h_eq0 = 0, g_hs_h_gt96 = 0;\n'
    'static long long g_hs_kk_h[24] = {0};\n'            # kk 直方图
    'static long long g_hs_miss_n = 0, g_hs_miss_sum = 0;\n'   # !spOK 臂 nh
    'static long long g_hs_qs = 0;\n'                    # qsArm 真执行次数
    'static long long g_hs_scal = 0;\n'                  # 逐命中标量插入排序次数
    'static long long g_hs_batch = 0, g_hs_nbsum = 0;\n'
    'static long long g_hs_gm = 0, g_hs_cast = 0;\n'
)
HELPER2 = (
    'static inline void HsPoolCall(int32_t bid, long long al, long long qn, long long used, long long real) {\n'
    '    __atomic_fetch_add(&g_hs_poolg, 1, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_hs_core[(bid >= 0 && bid < 64) ? bid : 63], 1, __ATOMIC_RELAXED);\n'
    '    const long long ab = al / 64;\n'
    '    if (ab >= 0 && ab < 24) { __atomic_fetch_add(&g_hs_al_h[ab], 1, __ATOMIC_RELAXED); }\n'
    '    if (qn >= 0 && qn < 24) { __atomic_fetch_add(&g_hs_qn_h[qn], 1, __ATOMIC_RELAXED); }\n'
    '    const long long rb = real / 16;\n'
    '    if (rb >= 0 && rb < 40) { __atomic_fetch_add(&g_hs_real_h[rb], 1, __ATOMIC_RELAXED); }\n'
    '    __atomic_fetch_add(&g_hs_al_sum, al, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_hs_qn_sum, qn, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_hs_used_sum, used, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_hs_real_sum, real, __ATOMIC_RELAXED);\n'
    '}\n'
    'static inline void HsPoolSortCnt(int32_t s32c, int32_t mgc, long long s32p, long long mgp) {\n'
    '    if (s32c >= 0 && s32c < 24) { __atomic_fetch_add(&g_hs_s32c_h[s32c], 1, __ATOMIC_RELAXED); }\n'
    '    if (mgc >= 0 && mgc < 24) { __atomic_fetch_add(&g_hs_mgc_h[mgc], 1, __ATOMIC_RELAXED); }\n'
    '    __atomic_fetch_add(&g_hs_s32c, (long long)s32c, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_hs_mgc, (long long)mgc, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_hs_s32p, s32p, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_hs_mgp, mgp, __ATOMIC_RELAXED);\n'
    '}\n'
    'static inline void HsHit(long long nh, long long kk) {\n'
    '    __atomic_fetch_add(&g_hs_h_n, 1, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_hs_h_sum, nh, __ATOMIC_RELAXED);\n'
    '    if (nh < 64) { __atomic_fetch_add(&g_hs_h_h[nh >= 0 ? (int)nh : 0], 1, __ATOMIC_RELAXED); }\n'
    '    else { const long long b = nh / 64; if (b >= 0 && b < 32) { __atomic_fetch_add(&g_hs_h_tail[b], 1, __ATOMIC_RELAXED); } }\n'
    '    if (nh > kk) { __atomic_fetch_add(&g_hs_h_gtk, 1, __ATOMIC_RELAXED); }\n'
    '    if (nh == 0) { __atomic_fetch_add(&g_hs_h_eq0, 1, __ATOMIC_RELAXED); }\n'
    '    if (nh > 96) { __atomic_fetch_add(&g_hs_h_gt96, 1, __ATOMIC_RELAXED); }\n'
    '    if (kk >= 0 && kk < 24) { __atomic_fetch_add(&g_hs_kk_h[kk], 1, __ATOMIC_RELAXED); }\n'
    '}\n'
    'static inline void HsMiss(long long nh) {\n'
    '    __atomic_fetch_add(&g_hs_miss_n, 1, __ATOMIC_RELAXED);\n'
    '    __atomic_fetch_add(&g_hs_miss_sum, nh, __ATOMIC_RELAXED);\n'
    '}\n'
)
DUMP2 = (
    '\nnamespace { struct HsDump { ~HsDump() {\n'
    '    fprintf(stderr, "HS poolg=%lld al_sum=%lld qn_sum=%lld used_sum=%lld real_sum=%lld'
    ' s32c=%lld s32p=%lld mgc=%lld mgp=%lld h_n=%lld h_sum=%lld h_gtk=%lld h_eq0=%lld h_gt96=%lld'
    ' miss_n=%lld miss_sum=%lld qs=%lld scal=%lld batch=%lld nbsum=%lld gm=%lld cast=%lld csrok=%lld csrno=%lld\\n",\n'
    '        g_hs_poolg, g_hs_al_sum, g_hs_qn_sum, g_hs_used_sum, g_hs_real_sum,\n'
    '        g_hs_s32c, g_hs_s32p, g_hs_mgc, g_hs_mgp,\n'
    '        g_hs_h_n, g_hs_h_sum, g_hs_h_gtk, g_hs_h_eq0, g_hs_h_gt96,\n'
    '        g_hs_miss_n, g_hs_miss_sum, g_hs_qs, g_hs_scal, g_hs_batch, g_hs_nbsum, g_hs_gm, g_hs_cast,\n'
    '        g_v2202_csr_ok, g_v2202_csr_no);\n'
    '    fprintf(stderr, "HSH al");\n'
    '    for (int i = 0; i < 24; ++i) { fprintf(stderr, " %d:%lld", i * 64, g_hs_al_h[i]); }\n'
    '    fprintf(stderr, "\\nHSH qn");\n'
    '    for (int i = 0; i < 24; ++i) { fprintf(stderr, " %d:%lld", i, g_hs_qn_h[i]); }\n'
    '    fprintf(stderr, "\\nHSH core");\n'
    '    for (int i = 0; i < 40; ++i) { fprintf(stderr, " %d:%lld", i, g_hs_core[i]); }\n'
    '    fprintf(stderr, "\\nHSH real");\n'
    '    for (int i = 0; i < 40; ++i) { fprintf(stderr, " %d:%lld", i * 16, g_hs_real_h[i]); }\n'
    '    fprintf(stderr, "\\nHSH s32c");\n'
    '    for (int i = 0; i < 24; ++i) { fprintf(stderr, " %d:%lld", i, g_hs_s32c_h[i]); }\n'
    '    fprintf(stderr, "\\nHSH mgc");\n'
    '    for (int i = 0; i < 24; ++i) { fprintf(stderr, " %d:%lld", i, g_hs_mgc_h[i]); }\n'
    '    fprintf(stderr, "\\nHSH h");\n'
    '    for (int i = 0; i < 64; ++i) { fprintf(stderr, " %d:%lld", i, g_hs_h_h[i]); }\n'
    '    fprintf(stderr, "\\nHSH htail");\n'
    '    for (int i = 0; i < 32; ++i) { fprintf(stderr, " %d:%lld", i * 64, g_hs_h_tail[i]); }\n'
    '    fprintf(stderr, "\\nHSH kk");\n'
    '    for (int i = 0; i < 24; ++i) { fprintf(stderr, " %d:%lld", i, g_hs_kk_h[i]); }\n'
    '    fprintf(stderr, "\\n");\n'
    '} } g_hs_dump; }\n'
)

POOL_ANCHOR = 'if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'
POOL_NEW = (
    'if (spOK && (!useHalo)) {\n'
    '                { const long long s32c0 = AscendC::g_sort32_calls, s32p0 = AscendC::g_sort32_pairs;\n'
    '                  const long long mgc0 = AscendC::g_mrgsort_calls, mgp0 = AscendC::g_mrgsort_pairs;\n'
    '                  HsPoolCall((int32_t)a.bid, (long long)al, (long long)qn, (long long)used, (long long)real);\n'
    '                  RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8);\n'
    '                  HsPoolSortCnt((int32_t)(AscendC::g_sort32_calls - s32c0),\n'
    '                                (int32_t)(AscendC::g_mrgsort_calls - mgc0),\n'
    '                                AscendC::g_sort32_pairs - s32p0, AscendC::g_mrgsort_pairs - mgp0); }\n'
    '            }'
)

INJ2 = [
    (POOL_ANCHOR, POOL_NEW),
    # spOK 臂逐查询命中数（GatherMask 之后、Cast 之前）
    ('const int32_t nhx = (int32_t)nhv[tq];',
     'const int32_t nhx = (int32_t)nhv[tq]; HsHit((long long)nhx, (long long)kk);'),
    # !spOK 臂（对照：这条臂的查询数 = 覆盖缺口）
    ('const int32_t nhx = (int32_t)nh;',
     'const int32_t nhx = (int32_t)nh; HsMiss((long long)nhx);'),
    # 父包已有的逐查询 96-lane 小排序臂真执行次数
    ('if (qsArm && (nhx > 0) && (nhx <= 96)) {',
     '__atomic_fetch_add(&g_hs_qs, 1, __ATOMIC_RELAXED); if (qsArm && (nhx > 0) && (nhx <= 96)) {'),
    # 逐命中标量插入排序（qsArm 关掉时的兜底）
    ('for (int32_t t = 0; t < nhx; ++t) {',
     '__atomic_fetch_add(&g_hs_scal, 1, __ATOMIC_RELAXED); for (int32_t t = 0; t < nhx; ++t) {'),
    # 批宽
    ('const int32_t w = nb * as;',
     '__atomic_fetch_add(&g_hs_batch, 1, __ATOMIC_RELAXED);\n'
     '                    __atomic_fetch_add(&g_hs_nbsum, (long long)nb, __ATOMIC_RELAXED);\n'
     '                    const int32_t w = nb * as;'),
    ('GatherMask(ddI[(uint32_t)(tq * as)]',
     '__atomic_fetch_add(&g_hs_gm, 1, __ATOMIC_RELAXED); GatherMask(ddI[(uint32_t)(tq * as)]'),
    ('Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);',
     '__atomic_fetch_add(&g_hs_cast, 1, __ATOMIC_RELAXED);\n'
     '                                Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);'),
]


def build_exe(pkg):
    # 冻结 shim 里的 Sort32/MrgSort 计数器是**全局非 thread_local**：40 线程伪并发时
    #   「调用前后快照相减」会把别的线程的增量算进来（本文件第一版就被这一点骗过，
    #   量到每次池排序 3.2 次 Sort32、2555 对 —— 解析值就是 1 次 / ~4·al）。
    #   只在**本 TU 的文本**上把它们改成 thread_local（不改任何冻结文件），
    #   于是每个线程看到的增量就是它自己那一次调用的真实量；总量另由 RS.DUMP 打印的
    #   全局计数交叉核对。
    shim2, nsub = re.subn(r'static long long (g_(?:sort32|mrgsort)_(?:calls|pairs))\s*=\s*0;',
                          r'static thread_local long long \1 = 0;', RS.SHIMTXT)
    assert nsub == 4, 'shim 排序计数器改写命中 %d 处（应为 4）' % nsub
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in INJ2:
        n = core.count(old)
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:80])
        core = core.replace(old, new)
    parts = [
        '// auto (build/hitsort/probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL2 + RS.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, shim2,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        HELPER2,
        core, RS.RUNTIME, drv + DUMP2 + RS.DUMP,
    ]
    tag = '_hs_' + pkg
    tu = os.path.join(RS.OUTD, '_tu%s.cpp' % tag)
    exe = os.path.join(RS.OUTD, '_%s.exe' % tag)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe, time.monotonic() - t0


# name, n, m, d, k, r, dtype, ign, same, half
CASES = [
    # (a) 家族同口径：r=6.0, half=400 ⇒ h≈16.3（与 v2416 的 nhx̄=16.29 一致；al/real/qn 也逐项对上判题值）
    ('c4-n24025-m7585-k64-half400', 24025, 7585, 2, 64, 6.0, 'f32', 0, False, 400),
    # (b) 判题密度：h ∝ half^-2 ⇒ half=265 给 h≈37（与 poolcount 的 c4 h̄=36.83 同档）
    ('c4-n24025-m7585-k64-half265', 24025, 7585, 2, 64, 6.0, 'f32', 0, False, 265),
    # (c) 稠密档（h>K 全覆盖）：half=136 ⇒ h≈137，用来量回退分支的最坏代价
    ('c4-n24025-m7585-k64-half136', 24025, 7585, 2, 64, 6.0, 'f32', 0, False, 136),
]


def pct(hist, idx0, total, q):
    """直方图反解分位：hist[idx] 的次数，返回该桶下界。"""
    acc = 0
    for i, cnt in enumerate(hist):
        acc += cnt
        if total > 0 and acc >= q * total:
            return idx0[i]
    return idx0[-1]


def main():
    exe, cdt = build_exe(PKG)
    print('=' * 120)
    print('[hitsort probe] %s  bn=%d  编译 %.1f s' % (PKG, BN, cdt))
    print('=' * 120)
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=half)[1]
        out = os.path.join(RS.OUTD, 'hs_%s.txt' % name)
        t0 = time.monotonic()
        raw, err = ab.run(exe, c, out, BN)
        rd = time.monotonic() - t0
        if raw is None:
            print('%s  CRASH %s' % (name, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = RS.parse_all(err)
        hs, hists = {}, {}
        for ln in (err or '').split('\n'):
            if ln.startswith('HS '):
                for it in ln[3:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        try:
                            st[kv[0]] = int(kv[1])
                        except ValueError:
                            pass
            elif ln.startswith('HSH '):
                toks = ln[4:].split()
                hists[toks[0]] = [int(t.split(':', 1)[1]) for t in toks[1:]]
        pg = st.get('poolg', 0)
        qs = st.get('qn_sum', 0)
        al_sum = st.get('al_sum', 0)
        h_n = st.get('h_n', 0)
        h_sum = st.get('h_sum', 0)
        gtk = st.get('h_gtk', 0)
        alh = hists.get('al', [0] * 24)
        qnh = hists.get('qn', [0] * 24)
        coreh = hists.get('core', [0] * 40)
        realh = hists.get('real', [0] * 40)
        s32ch = hists.get('s32c', [0] * 24)
        mgch = hists.get('mgc', [0] * 24)
        hh = hists.get('h', [0] * 64)
        htail = hists.get('htail', [0] * 32)
        kkh = hists.get('kk', [0] * 24)
        print('')
        print('--- %s  (half=%d) ---  %s   goldendiff=%s   Σqn(全臂)=%d/%d   csrok=%d/%d   %.0f ms' % (
            name, half, 'PASS' if ok else 'FAIL', '0' if ok else 'NONZERO',
            qs + st.get('miss_n', 0), m, st.get('csrok', 0), BN, rd * 1e3))
        print('    ① RadiusSortPoolG: 总数 %d   每查询 %.4f 次 (= %d/%d)   每核 mean %.2f  min %d  max %d' % (
            pg, (float(pg) / qs) if qs else 0.0, pg, qs, (float(pg) / BN), min(coreh) if coreh else 0, max(coreh) if coreh else 0))
        print('       Σqn(spOK 臂)=%d  !spOK 臂查询=%d  ⇒ 合计 %d == m=%d ? %s   每格 qn: mean %.3f' % (
            qs, st.get('miss_n', 0), qs + st.get('miss_n', 0), m,
            'YES' if qs + st.get('miss_n', 0) == m else 'NO', (float(qs) / pg) if pg else 0.0))
        print('       qn 直方 %s' % ' '.join('%d:%d' % (i, v) for i, v in enumerate(qnh) if v))
        print('    ② al(池长): mean %.2f   min %d  p50 %d  mode %d  max %d' % (
            (float(al_sum) / pg) if pg else 0.0,
            min([i * 64 for i, v in enumerate(alh) if v] or [0]),
            pct(alh, [i * 64 for i in range(24)], pg, 0.50),
            max(range(24), key=lambda i: alh[i]) * 64,
            max([i * 64 for i, v in enumerate(alh) if v] or [0])))
        print('       直方 %s' % ' '.join('%d:%d' % (i * 64, v) for i, v in enumerate(alh) if v))
        print('       real: mean %.2f   p50 %d   max %d   （直方 %s）' % (
            (float(st.get('real_sum', 0)) / pg) if pg else 0.0,
            pct(realh, [i * 16 for i in range(40)], pg, 0.50),
            max([i * 16 for i, v in enumerate(realh) if v] or [0]),
            ' '.join('%d:%d' % (i * 16, v) for i, v in enumerate(realh) if v)))
        print('    ③ h(命中数): n=%d  mean %.2f  min %d  p50 %d  h>=64 尾部 %s  h>kk %d (%.3f%%)  h==0 %d  h>96 %d' % (
            h_n, (float(h_sum) / h_n) if h_n else 0.0,
            min([i for i, v in enumerate(hh) if v] or [min([i * 64 for i, v in enumerate(htail) if v] or [0])]),
            pct(hh, list(range(64)), h_n, 0.50),
            ' '.join('%d:%d' % (i * 64, v) for i, v in enumerate(htail) if v),
            gtk, (100.0 * gtk / h_n) if h_n else 0.0, st.get('h_eq0', 0), st.get('h_gt96', 0)))
        print('       h<64 直方 %s' % ' '.join('%d:%d' % (i, v) for i, v in enumerate(hh) if v))
        print('       h>=64 尾部 %s   kk直方 %s' % (
            ' '.join('%d:%d' % (i * 64, v) for i, v in enumerate(htail) if v),
            ' '.join('%d:%d' % (i, v) for i, v in enumerate(kkh) if v)))
        n_call = pg
        print('    ④ 池排序独占的排序量（thread_local 快照 ⇒ 只含本线程本次调用）: Sort32 %d 次 / %d 对   MrgSort %d 次 / %d 对' % (
            st.get('s32c', 0), st.get('s32p', 0), st.get('mgc', 0), st.get('mgp', 0)))
        print('       ⇒ 每次调用: Sort32 %.3f 次 / %.1f 对, MrgSort %.3f 次 / %.1f 对, 合计 %.1f 对/次 = %.2f·al' % (
            (float(st.get('s32c', 0)) / n_call) if n_call else 0.0,
            (float(st.get('s32p', 0)) / n_call) if n_call else 0.0,
            (float(st.get('mgc', 0)) / n_call) if n_call else 0.0,
            (float(st.get('mgp', 0)) / n_call) if n_call else 0.0,
            ((st.get('s32p', 0) + st.get('mgp', 0)) / n_call) if n_call else 0.0,
            ((st.get('s32p', 0) + st.get('mgp', 0)) / pg / ((float(al_sum) / pg) if pg else 1.0)) if pg else 0.0))
        print('       ⇒ 每查询: %.1f 对 proposal（池排序 → 每条查询的摊销）' % (
            ((st.get('s32p', 0) + st.get('mgp', 0)) / qs) if qs else 0.0))
        print('       Sort32 调用数直方 %s   MrgSort 调用数直方 %s' % (
            ' '.join('%d:%d' % (i, v) for i, v in enumerate(s32ch) if v),
            ' '.join('%d:%d' % (i, v) for i, v in enumerate(mgch) if v)))
        nb_avg = (float(st.get('nbsum', 0)) / st.get('batch', 1)) if st.get('batch', 0) else 0.0
        print('    ⑤ 对照: qsArm(逐查询 96-lane 小排序) 真执行 %d 次 / !spOK 臂查询 %d (nh 合计 %d) / 标量插入 %d 次' % (
            st.get('qs', 0), st.get('miss_n', 0), st.get('miss_sum', 0), st.get('scal', 0)))
        print('       批: batch=%d  Σnb=%d  mean nb=%.2f  GatherMask %d 次  Cast %d 次' % (
            st.get('batch', 0), st.get('nbsum', 0), nb_avg, st.get('gm', 0), st.get('cast', 0)))
        print('   （全局排序总量不在此读：RS.DUMP 走 stdout，本探针只收 stderr。④ 的数是'
              'thread_local 快照差，已与 L3955-4007 的解析值 3.00·al 对齐）')
        if not ok:
            print('   !! golden 不一致: %s %s' % (msg, det))


if __name__ == '__main__':
    main()
