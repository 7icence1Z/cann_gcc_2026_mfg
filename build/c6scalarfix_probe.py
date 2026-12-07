# -*- coding: utf-8 -*-
"""c6scalarfix_probe —— 只读插桩：c6 形状下 `spOK` 门三个合取项 + 校准路径的逐项直测。

回答 lead 的「第 0 步六个数字」：
  1. qn   的 min/p50/max/均值 + `qn < 2` 次数
  2. real 的 min/p50/max/均值 + `real < 64` 次数
  3. al64 的 min/p50/max/均值 + `al64 > spNmax` 次数 + `al64 < 512` 次数
  4. L4983 进入次数 / L4984 校准 (spTab) 执行次数 / L4990 后 spOK 为真次数
  5. `RadiusSortCalib` 返回的 spNmax 实际值分布
  6. A（L4980 判假）vs B（al64 > spNmax）各成立多少次

只读 + 只计数：不改任何冻结文件、不改既有脚本、不改包本体。
--flip1 / --flip2 只在**内存里的 TU** 上放宽 `real >= 64`，不建包、不落盘到 ops/。
用法：python -X utf8 -B build/c6scalarfix_probe.py <包名> [--flip1|--flip2]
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
    '// DRVFIX 的 40 线程臂引用这两个（只承接驱动的 CS R计数，本探针不解读）\n'
    'static long long g_v2202_csr_ok = 0;\n'
    'static long long g_v2202_csr_no = 0;\n'
    'static inline void c6p_min(long long *p, long long v) {\n'
    '    long long c = __atomic_load_n(p, __ATOMIC_RELAXED);\n'
    '    while (v < c) { if (__atomic_compare_exchange_n(p, &c, v, 0,\n'
    '        __ATOMIC_RELAXED, __ATOMIC_RELAXED)) { break; } }\n'
    '}\n'
    'static inline void c6p_max(long long *p, long long v) {\n'
    '    long long c = __atomic_load_n(p, __ATOMIC_RELAXED);\n'
    '    while (v > c) { if (__atomic_compare_exchange_n(p, &c, v, 0,\n'
    '        __ATOMIC_RELAXED, __ATOMIC_RELAXED)) { break; } }\n'
    '}\n'
    'static long long g_c6p_cell = 0;    // 到 al64 的 cell 迭代数（qn>0）\n'
    'static long long g_c6p_sqn = 0, g_c6p_srl = 0, g_c6p_sal = 0;\n'
    'static long long g_c6p_qnmin = 1 << 30, g_c6p_qnmax = 0;\n'
    'static long long g_c6p_rlmin = 1 << 30, g_c6p_rlmax = 0;\n'
    'static long long g_c6p_almin = 1 << 30, g_c6p_almaxv = 0;\n'
    'static long long g_c6p_qnb[5] = {0};   // 1 / 2-3 / 4-7 / 8-15 / >=16\n'
    'static long long g_c6p_rlb[8] = {0};   // 0 / 1-15 / 16-31 / 32-63 / 64-127 / 128-255 / 256-1023 / >=1024\n'
    'static long long g_c6p_alb[6] = {0};   // <=64 / <=128 / <=256 / <=512 / <=1024 / >1024\n'
    'static long long g_c6p_comb[8] = {0};  // 进入 real>0 && al64<=pcap 后三合取项的真假组合\n'
    'static long long g_c6p_e83 = 0;     // L4983 `if ((!useHalo) && (spOK || qsWant))` 进入次数\n'
    'static long long g_c6p_tab = 0;     // L4984 校准块 (spTab) 执行次数\n'
    'static long long g_c6p_cal = 0;     // L4990 赋值执行次数（= 能进校准的 cell 数）\n'
    'static long long g_c6p_ok2 = 0;     // L4990 之后 spOK 为真\n'
    'static long long g_c6p_b_cal0 = 0;  // B 之一：spCal 为假（spNmax == 0）\n'
    'static long long g_c6p_b_almx = 0;  // B 之二：spCal 真但 al64 > spNmax  ⇒ B 成立\n'
    'static long long g_c6p_sn256 = 0;   // 观测到的 spNmax == 256\n'
    'static long long g_c6p_sn1024 = 0;  // 观测到的 spNmax == 1024（含 >=1024）\n'
    'static long long g_c6p_snother = 0; // 其它非 0 值\n'
    'static long long g_c6p_al464 = 0;   // al64 < 512 的次数（qsWant 的第三个合取项）\n'
    'static long long g_c6p_scr = 0;     // 标量插入排序执行次数\n'
    'static long long g_c6p_sitr = 0;    // 标量插入排序 Σnhx\n'
    'static long long g_c6p_egm = 0;     // else 臂 GatherMask 次数\n'
    'static long long g_c6p_pgc = 0;     // RadiusSortPoolG 调用次数\n'
    'static long long g_c6p_pgg = 0;     // RadiusSortPoolG 内部的标量 GetValue 累计\n'
    'static long long g_c6p_pgs = 0;     // RadiusSortPoolG 内部的标量 SetValue 累计\n'
    'static long long g_c6p_elseg = 0;   // else 臂整段的标量 GetValue 累计\n'
    'static long long g_c6p_elses = 0;   // else 臂整段的标量 SetValue 累计\n'
)

DUMP = (
    '\nnamespace { struct C6PDump { ~C6PDump() {\n'
    '    fprintf(stderr, "C6P cell=%lld sqn=%lld srl=%lld sal=%lld qnmin=%lld qnmax=%lld '
    'rlmin=%lld rlmax=%lld almin=%lld almaxv=%lld e83=%lld tab=%lld cal=%lld ok2=%lld '
    'b_cal0=%lld b_almx=%lld sn256=%lld sn1024=%lld snother=%lld al464=%lld '
    'scr=%lld sitr=%lld egm=%lld pgc=%lld pgg=%lld pgs=%lld elseg=%lld elses=%lld\\n",\n'
    '        g_c6p_cell, g_c6p_sqn, g_c6p_srl, g_c6p_sal, g_c6p_qnmin, g_c6p_qnmax,\n'
    '        g_c6p_rlmin, g_c6p_rlmax, g_c6p_almin, g_c6p_almaxv, g_c6p_e83, g_c6p_tab,\n'
    '        g_c6p_cal, g_c6p_ok2, g_c6p_b_cal0, g_c6p_b_almx, g_c6p_sn256,\n'
    '        g_c6p_sn1024, g_c6p_snother, g_c6p_al464, g_c6p_scr, g_c6p_sitr, g_c6p_egm,\n'
    '        g_c6p_pgc, g_c6p_pgg, g_c6p_pgs, g_c6p_elseg, g_c6p_elses);\n'
    '    fprintf(stderr, "C6B qnb=%lld %lld %lld %lld %lld\\n",\n'
    '        g_c6p_qnb[0], g_c6p_qnb[1], g_c6p_qnb[2], g_c6p_qnb[3], g_c6p_qnb[4]);\n'
    '    fprintf(stderr, "C6R rlb=%lld %lld %lld %lld %lld %lld %lld %lld\\n",\n'
    '        g_c6p_rlb[0], g_c6p_rlb[1], g_c6p_rlb[2], g_c6p_rlb[3], g_c6p_rlb[4],\n'
    '        g_c6p_rlb[5], g_c6p_rlb[6], g_c6p_rlb[7]);\n'
    '    fprintf(stderr, "C6A alb=%lld %lld %lld %lld %lld %lld\\n",\n'
    '        g_c6p_alb[0], g_c6p_alb[1], g_c6p_alb[2], g_c6p_alb[3], g_c6p_alb[4],\n'
    '        g_c6p_alb[5]);\n'
    '    fprintf(stderr, "C6M comb=%lld %lld %lld %lld %lld %lld %lld %lld\\n",\n'
    '        g_c6p_comb[0], g_c6p_comb[1], g_c6p_comb[2], g_c6p_comb[3],\n'
    '        g_c6p_comb[4], g_c6p_comb[5], g_c6p_comb[6], g_c6p_comb[7]);\n'
    '} } g_c6p_dump; }\n'
)

# ---------------- 锚点（每条 assert 命中 1 次） ----------------
A_CELL = (
    '        const int32_t al64 = (used + 63) & ~63;   // CompareScalar/GatherMask 的 count 必须 64 对齐\n'
    '        if (real > 0 && al64 <= (int32_t)RadiusCsrUB<DD>::pcap) {'
)
N_CELL = (
    '        const int32_t al64 = (used + 63) & ~63;   // CompareScalar/GatherMask 的 count 必须 64 对齐\n'
    '        __atomic_fetch_add(&g_c6p_cell, 1, __ATOMIC_RELAXED);\n'
    '        __atomic_fetch_add(&g_c6p_sqn, (long long)qn, __ATOMIC_RELAXED);\n'
    '        __atomic_fetch_add(&g_c6p_srl, (long long)real, __ATOMIC_RELAXED);\n'
    '        __atomic_fetch_add(&g_c6p_sal, (long long)al64, __ATOMIC_RELAXED);\n'
    '        c6p_min(&g_c6p_qnmin, (long long)qn); c6p_max(&g_c6p_qnmax, (long long)qn);\n'
    '        c6p_min(&g_c6p_rlmin, (long long)real); c6p_max(&g_c6p_rlmax, (long long)real);\n'
    '        c6p_min(&g_c6p_almin, (long long)al64); c6p_max(&g_c6p_almaxv, (long long)al64);\n'
    '        { const int32_t qi_ = (qn <= 1) ? 0 : ((qn <= 3) ? 1 : ((qn <= 7) ? 2 : ((qn <= 15) ? 3 : 4)));\n'
    '          __atomic_fetch_add(&g_c6p_qnb[qi_], 1, __ATOMIC_RELAXED); }\n'
    '        { const int32_t ri_ = (real <= 0) ? 0 : ((real < 16) ? 1 : ((real < 32) ? 2 : ((real < 64) ? 3\n'
    '            : ((real < 128) ? 4 : ((real < 256) ? 5 : ((real < 1024) ? 6 : 7))))));\n'
    '          __atomic_fetch_add(&g_c6p_rlb[ri_], 1, __ATOMIC_RELAXED); }\n'
    '        { const int32_t ai_ = (al64 <= 64) ? 0 : ((al64 <= 128) ? 1 : ((al64 <= 256) ? 2\n'
    '            : ((al64 <= 512) ? 3 : ((al64 <= 1024) ? 4 : 5))));\n'
    '          __atomic_fetch_add(&g_c6p_alb[ai_], 1, __ATOMIC_RELAXED); }\n'
    '        if (al64 < 512) { __atomic_fetch_add(&g_c6p_al464, 1, __ATOMIC_RELAXED); }\n'
    '        if (real > 0 && al64 <= (int32_t)RadiusCsrUB<DD>::pcap) {\n'
    '            {\n'
    '                const int32_t mk = ((qn >= 2) ? 1 : 0) | ((real >= 64) ? 2 : 0)\n'
    '                                 | ((al64 <= (int32_t)RadiusCsrUB<DD>::nmax) ? 4 : 0);\n'
    '                __atomic_fetch_add(&g_c6p_comb[mk], 1, __ATOMIC_RELAXED);\n'
    '            }'
)
A_ENT = '            if ((!useHalo) && (spOK || qsWant)) {'
N_ENT = ('            if ((!useHalo) && (spOK || qsWant)) {\n'
         '                __atomic_fetch_add(&g_c6p_e83, 1, __ATOMIC_RELAXED);')
A_TAB = '                if (!spTab) {\n                    spTab = true;'
N_TAB = ('                if (!spTab) {\n'
         '                    __atomic_fetch_add(&g_c6p_tab, 1, __ATOMIC_RELAXED);\n'
         '                    spTab = true;')
A_CAL = '                spOK = spCal && (al64 <= spNmax);'
N_CAL = ('                spOK = spCal && (al64 <= spNmax);\n'
         '                __atomic_fetch_add(&g_c6p_cal, 1, __ATOMIC_RELAXED);\n'
         '                if (spOK) { __atomic_fetch_add(&g_c6p_ok2, 1, __ATOMIC_RELAXED); }\n'
         '                if (!spCal) { __atomic_fetch_add(&g_c6p_b_cal0, 1, __ATOMIC_RELAXED); }\n'
         '                else if (al64 > spNmax) { __atomic_fetch_add(&g_c6p_b_almx, 1, __ATOMIC_RELAXED); }\n'
         '                if (spNmax == 256) { __atomic_fetch_add(&g_c6p_sn256, 1, __ATOMIC_RELAXED); }\n'
         '                else if (spNmax >= 1024) { __atomic_fetch_add(&g_c6p_sn1024, 1, __ATOMIC_RELAXED); }\n'
         '                else if (spNmax > 0) { __atomic_fetch_add(&g_c6p_snother, 1, __ATOMIC_RELAXED); }')
A_SCR = '                    for (int32_t t = 0; t < nhx; ++t) {'
N_SCR = ('                    __atomic_fetch_add(&g_c6p_scr, 1, __ATOMIC_RELAXED);\n'
         '                    __atomic_fetch_add(&g_c6p_sitr, (long long)nhx, __ATOMIC_RELAXED);\n'
         '                    for (int32_t t = 0; t < nhx; ++t) {')
A_EGM = '                    GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),'
N_EGM = ('                    __atomic_fetch_add(&g_c6p_egm, 1, __ATOMIC_RELAXED);\n'
         '                    GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),')

INJ = [(A_CELL, N_CELL), (A_ENT, N_ENT), (A_TAB, N_TAB), (A_CAL, N_CAL),
       (A_SCR, N_SCR), (A_EGM, N_EGM)]

# 池排序自身的标量账：把 `RadiusSortPoolG` 包一层，读 g_n_get/g_n_set 前后差
A_PG = ('        if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, '
        'u.off8); }   // [v2045] 任意长度整池排好')
N_PG = ('        if (spOK && (!useHalo)) {\n'
        '            const long long _pg0 = g_n_get, _ps0 = g_n_set;\n'
        '            RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8);\n'
        '            __atomic_fetch_add(&g_c6p_pgc, 1, __ATOMIC_RELAXED);\n'
        '            __atomic_fetch_add(&g_c6p_pgg, g_n_get - _pg0, __ATOMIC_RELAXED);\n'
        '            __atomic_fetch_add(&g_c6p_pgs, g_n_set - _ps0, __ATOMIC_RELAXED);\n'
        '        }   // [v2045] 任意长度整池排好')
INJ_PG = [(A_PG, N_PG)]

# ---- 路线 A 的语义预演：放宽 L4980 的 `real >= 64`（只在内存里的 TU 上做）----
A_GATE = ('bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && '
          '(al64 <= (int32_t)RadiusCsrUB<DD>::nmax));')


def flip_gate(core, lo):
    assert core.count(A_GATE) == 1, 'spOK 门锚点命中 %d' % core.count(A_GATE)
    print('[flip] L4980 门: (real >= 64) -> (real >= %d)' % lo)
    return core.replace(A_GATE, A_GATE.replace('(real >= 64)', '(real >= %d)' % lo))


CASES = [
    ('c6-n5184-m15232-k17',    5184, 15232, 2, 17, 6.0, 'f32', 0, False, False),
    ('c4-n24025-m7585-k64',   24025,  7585, 2, 64, 6.0, 'f32', 0, False, False),
    ('csr-c4-d2k64-f32',      16385,   512, 2, 64, 6.0, 'f32', 0, False, False),
    ('csr-c6-k12-n8k',         8192,  4096, 2, 12, 6.0, 'f32', 0, False, False),
    ('csr-c6-k10-n6k',         6000,  4096, 2, 10, 6.0, 'f32', 0, False, False),
    ('csr-c3-d2k64-f16',      16385,   512, 2, 64, 6.0, 'f16', 0, False, False),
    ('csr-c5-d3k64-f32',       4096,  1280, 3, 64, 6.0, 'f32', 0, False, False),
]

# `real`（池长）随 n 的标度扫描：用来证明「放宽 real>=64」在判题 c5 的 n 区间（57344~65536）
# 上是**空操作**。只测计数，不对 golden（省掉 Python 全量扫）。
SCALE = [
    ('sc-d3-n04096',   4096, 1280, 3, 64, 6.0, 'f32', 0, False, True),
    ('sc-d3-n08192',   8192, 1280, 3, 64, 6.0, 'f32', 0, False, True),
    ('sc-d3-n16384',  16384, 1280, 3, 64, 6.0, 'f32', 0, False, True),
    ('sc-d3-n24576',  24576, 1280, 3, 64, 6.0, 'f32', 0, False, True),
    ('sc-d3-n32768',  32768, 1280, 3, 64, 6.0, 'f32', 0, False, True),
    ('sc-d2-n00409',   4097,  512, 2, 64, 6.0, 'f32', 0, False, True),
    ('sc-d2-n08192',   8192,  512, 2, 64, 6.0, 'f32', 0, False, True),
    ('sc-d2-n16384',  16384,  512, 2, 64, 6.0, 'f32', 0, False, True),
    ('sc-d2-n24576',  24576,  512, 2, 64, 6.0, 'f32', 0, False, True),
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
    for old, new in INJ + INJ_PG:
        n = core.count(old)
        assert n == 1, '插桩锚点命中 %d 次: %s' % (n, old[:80])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c6scalarfix_probe.py)  pkg=%s' % pkg,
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
    tu = os.path.join(RS.OUTD, '_tu_c6p_%s%s.cpp' % (pkg, tag))
    exe = os.path.join(RS.OUTD, '_c6p_%s%s.exe' % (pkg, tag))
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-4000:])
        raise SystemExit('compile failed')
    return exe


def kv_line(err, pre, strip=None):
    d = {}
    for ln in (err or '').split('\n'):
        if not ln.startswith(pre):
            continue
        body = ln[len(pre):].strip()
        if strip and body.startswith(strip):
            body = body[len(strip):]
        for it in body.split():
            p = it.split('=', 1)
            if len(p) == 2:
                try:
                    d[p[0]] = int(p[1])
                except ValueError:
                    pass
    return d


def p50(buckets, edges):
    """从桶计数推 p50（返回桶下界，标注为 <=）。"""
    tot = sum(buckets)
    if tot <= 0:
        return None
    acc = 0
    for i, c in enumerate(buckets):
        acc += c
        if acc * 2 >= tot:
            return edges[i]
    return edges[-1]


def main():
    flip = None
    if '--flip1' in sys.argv:
        flip = 1
    elif '--flip16' in sys.argv:
        flip = 16
    scale = '--scale' in sys.argv
    exe = build_exe(PKG, flip)
    print('pkg = %s   bn=%d   flip=%s   mode=%s'
          % (PKG, BN, flip, 'scale' if scale else 'main'))
    if scale:
        print('%-14s %6s %6s %8s %8s %8s %8s %8s'
              % ('case', 'cell', 'e83', 'real_min', 'real_max', 'real_mean',
                 'al64<512', 'r<64'))
    for case in (SCALE if scale else CASES):
        nm, n, m, d, k, r, dt, ign, same, skipgold = case
        c = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'c6p_%s%s.txt' % (nm, '' if flip is None else '_f%d' % flip))
        raw2, err = ab.run(exe, c, out, BN)
        if raw2 is None:
            print('%-24s CRASH %s' % (nm, (err or '')[-300:]))
            continue
        ok, msg, det = RS.cmp_gold(raw2, c) if not skipgold else (True, '(skip)', '')
        d_ = kv_line(err, 'C6P ')
        if scale:
            if not d_:
                print('%-14s  (CRASH / 未进 CSR 臂)' % nm)
                continue
            rl_b0 = [int(x) for x in _last_body(err, 'C6R ', 'rlb=')]
            print('%-14s %6d %6d %8d %8d %8.1f %8d %8d'
                  % (nm, d_.get('cell', 0), d_.get('e83', 0),
                     d_.get('rlmin', -1), d_.get('rlmax', -1),
                     d_.get('srl', 0) / float(max(1, d_.get('cell', 0))),
                     d_.get('al464', 0), sum(rl_b0[0:4])))
            continue
        qnb = kv_line(err, 'C6B ', 'qnb=').get('qnb', 0)
        rlb = kv_line(err, 'C6R ', 'rlb=').get('rlb', 0)
        alb = kv_line(err, 'C6A ', 'alb=').get('alb', 0)
        comb = kv_line(err, 'C6M ', 'comb=')
        print('\n=== %-24s %s ===' % (nm, 'PASS' if ok else 'FAIL %s %s' % (msg, det)))
        if not d_:
            print('  (no C6P)')
            continue
        cell = max(1, d_.get('cell', 0))
        # 桶向量：kv_line 只留最后一个同名 key，故桶数组单独取
        qn_b = [int(x) for x in _last_body(err, 'C6B ', 'qnb=')]
        rl_b = [int(x) for x in _last_body(err, 'C6R ', 'rlb=')]
        al_b = [int(x) for x in _last_body(err, 'C6A ', 'alb=')]
        print('  Q1  qn  : min=%d p50<=%s max=%d mean=%.2f | qn<2 次数=%d'
              % (d_.get('qnmin', -1), p50(qn_b, [1, 2, 4, 8, 16]), d_.get('qnmax', -1),
                 d_.get('sqn', 0) / float(cell), qn_b[0]))
        print('  Q2  real: min=%d p50<=%s max=%d mean=%.2f | real<64 次数=%d'
              % (d_.get('rlmin', -1), p50(rl_b, [0, 15, 31, 63, 127, 255, 1023, 4096]),
                 d_.get('rlmax', -1), d_.get('srl', 0) / float(cell), sum(rl_b[0:4])))
        print('  Q3  al64: min=%d p50<=%s max=%d mean=%.2f | al64<spNmax=%d  al64<512 次数=%d'
              % (d_.get('almin', -1), p50(al_b, [64, 128, 256, 512, 1024, 2048]),
                 d_.get('almaxv', -1), d_.get('sal', 0) / float(cell),
                 d_.get('b_almx', 0), d_.get('al464', 0)))
        print('  Q4  L4983 进入=%d ; 校准(spTab)执行=%d ; L4990 执行=%d ; L4990 后 spOK 真=%d'
              % (d_.get('e83', 0), d_.get('tab', 0), d_.get('cal', 0), d_.get('ok2', 0)))
        print('  Q5  spNmax 观测: ==256 次数=%d  >=1024 次数=%d  其它非0=%d  为0(spCal假)=%d'
              % (d_.get('sn256', 0), d_.get('sn1024', 0), d_.get('snother', 0),
                 d_.get('b_cal0', 0)))
        cb = [int(x) for x in _last_body(err, 'C6M ', 'comb=')]
        print('  Q6  A(L4980 判假) = %d 次 ; B(L4990 判假) = %d 次'
              % (cell - (cb[7] if len(cb) > 7 else 0),
                 d_.get('b_almx', 0) + d_.get('b_cal0', 0)))
        print('  [三合取项组合] mask = bit0(qn>=2) | bit1(real>=64)<<1 | bit2(al64<=nmax)<<2')

        def mn(m):
            f = []
            if not (m & 1):
                f.append('qn<2')
            if not (m & 2):
                f.append('real<64')
            if not (m & 4):
                f.append('al64>nmax')
            return '+'.join(f) if f else '全真 ⇒ L4980 spOK 初值真'
        for i in range(8):
            if i < len(cb) and cb[i]:
                print('    mask=%d (%s) : %d 次' % (i, mn(i), cb[i]))
        print('  标量插入排序: 执行 %d 次 Σnhx=%d ; else 臂 GatherMask=%d'
              % (d_.get('scr', 0), d_.get('sitr', 0), d_.get('egm', 0)))
        print('  池排序: 调用 %d 次, 其内部标量 get=%d set=%d (每核 %.0f 次)'
              % (d_.get('pgc', 0), d_.get('pgg', 0), d_.get('pgs', 0),
                 (d_.get('pgg', 0) + d_.get('pgs', 0)) / float(BN)))


def _last_body(err, pre, strip):
    body = ''
    for ln in (err or '').split('\n'):
        if ln.startswith(pre):
            b = ln[len(pre):].strip()
            if b.startswith(strip):
                body = b[len(strip):]
    return body.split()


if __name__ == '__main__':
    main()
