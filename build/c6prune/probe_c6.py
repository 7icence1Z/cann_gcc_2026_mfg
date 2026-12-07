# -*- coding: utf-8 -*-
"""probe_c6.py —— c6 判题形状：臂归属 + 每查询构件执行次数 + 自造 c6 用例 + 变异自证。

全部结论来自**执行计数**（插桩只加在本脚本生成的 TU 文本里，ops/ 下一字节不动）：
  ① c6 形状进哪条臂：qc / ub / t4 / gs（入口计数，40 核合计）；
  ② 每查询 2 条 y 平面 GM 标量读（L1426-1428）与 1 次 `GatherMask(selt)` 是否真执行；
  ③ 自造 c6 用例（n∈{754,1960,5184,8191}、k∈{17,32}、f32/D2/单批/bn=40、稀疏 r=6 + 稠密 r=2）
     对拍朴素全量扫 + 扫描序 first-K 的 golden；
  ④ `--mut`：把 `RadiusChainBatch` 的 `CMPMODE::LE` 改成 `LT`（1 个词，朝错的方向）⇒ 必须红。

用法：
  python -X utf8 -B build/c6prune/probe_c6.py v2562-c6prune
  python -X utf8 -B build/c6prune/probe_c6.py v2562-c6prune --mut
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

DECL = (
    'static long long g_p_qc = 0, g_p_ub = 0, g_p_t4 = 0, g_p_gs = 0;\n'
    'static long long g_p_t4q = 0, g_p_yr = 0, g_p_sel = 0, g_p_csrok = 0, g_p_csrno = 0;\n'
    'static long long g_p_t4go = 0, g_p_gsb = 0;\n'
)

A_QC = '    const int64_t slots=a.m*a.k;'
A_UB = '    if constexpr (DD != 2 || FP16) { return false; } else {'
A_T4 = '        if (n < 1024 || n > 65536) { return false; }'
A_GS = '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);'
A_YR = ('                    qy0.SetValue((uint32_t)q, yf[0]);\n'
        '                    qy1.SetValue((uint32_t)q, yf[1]);')
A_SEL = ('                        GatherMask(selt, ix.template ReinterpretCast<int32_t>(), mkt, true, nvu,')
A_CMP = '                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);'

INJ = [
    (A_QC,  '    __atomic_fetch_add(&g_p_qc, 1, __ATOMIC_RELAXED);\n' + A_QC),
    (A_UB,  '    __atomic_fetch_add(&g_p_ub, 1, __ATOMIC_RELAXED);\n' + A_UB),
    (A_T4,  '    __atomic_fetch_add(&g_p_t4, 1, __ATOMIC_RELAXED);\n'
            '    __atomic_fetch_add(&g_p_t4q, (long long)nq, __ATOMIC_RELAXED);\n' + A_T4),
    (A_GS,  '    __atomic_fetch_add(&g_p_gs, 1, __ATOMIC_RELAXED);\n' + A_GS),
    (A_YR,  A_YR + '\n                    __atomic_fetch_add(&g_p_yr, 2, __ATOMIC_RELAXED);'),
    (A_SEL, '                        __atomic_fetch_add(&g_p_sel, 1, __ATOMIC_RELAXED);\n' + A_SEL),
    ('        if (a.m <= 0 || a.m > 16777215) { return false; }',
     '        __atomic_fetch_add(&g_p_t4go, 1, __ATOMIC_RELAXED);\n'
     '        if (a.m <= 0 || a.m > 16777215) { return false; }'),
    ('                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);',
     '                __atomic_fetch_add(&g_p_gsb, 1, __ATOMIC_RELAXED);\n'
     '                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);'),
]
DUMP = ('    fprintf(stderr, "STAT pqc=%lld pub=%lld pt4=%lld pt4q=%lld pgs=%lld pyr=%lld '
        'psel=%lld pcsrok=%lld pcsrno=%lld pt4go=%lld pgsb=%lld\\n",\n'
        '        g_p_qc, g_p_ub, g_p_t4, g_p_t4q, g_p_gs, g_p_yr, g_p_sel, g_p_csrok, g_p_csrno,'
        ' g_p_t4go, g_p_gsb);\n')

CASES = [
    ('c6j-n754-k32-sp',   754, 15232, 32, 6.0),
    ('c6j-n1960-k32-sp', 1960, 15232, 32, 6.0),
    ('c6j-n1960-k32-dn', 1960, 15232, 32, 2.0),
    ('c6j-n5184-k32-sp', 5184, 15232, 32, 6.0),
    ('c6j-n8191-k17-sp', 8191, 15232, 17, 6.0),
]


def main(argv):
    pkg = (argv[1] if len(argv) > 1 else 'v2562-c6prune')
    mut = ('--mut' in argv)
    src = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    body = open(src, encoding='utf-8').read()
    for anchor, _ in INJ:
        n = body.count(anchor)
        if n != 1:
            print('[c6prune] 锚点计数 %d != 1：%r' % (n, anchor[:60]))
            return 2
    RS.DECL = RS.DECL + DECL
    RS.INJ = list(RS.INJ) + INJ
    if mut:
        if body.count(A_CMP) != 1:
            print('[c6prune] 变异锚点计数 != 1')
            return 2
        RS.INJ = list(RS.INJ) + [(A_CMP, A_CMP.replace('CMPMODE::LE', 'CMPMODE::LT'))]
    i = RS.DUMP.rindex('} } g_v2202_dump; }')
    RS.DUMP = RS.DUMP[:i] + DUMP + RS.DUMP[i:]
    tag = '_c6pm' if mut else '_c6p'
    exe, sec = RS.build_exe(pkg, tag)
    print('[c6prune] %s%s  编译 %.2f s' % (pkg, '  [MUT: LE->LT]' if mut else '', sec))
    print('%-18s %-6s %-5s %s' % ('case', 'n', 'res', 'qc/ub/t4/gs | yr/sel | csrok/csrno'))
    bad = 0
    for name, n, m, k, r in CASES:
        case = RS.ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                             seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                             nohit=False, same=False, bx=1, by=1, half=400)
        c = case[1]
        out = os.path.join(OUTD, '%s%s_%s_b40.txt' % (pkg, tag, name))
        raw, err = RS.ab.run(exe, c, out, 40)
        if raw is None:
            print('%-18s %-6d CRASH %s' % (name, n, (err or '')[-120:]))
            bad += 1
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = RS.parse_all(err)
        g = lambda key: int(st.get(key, 0) or 0)
        if not ok:
            bad += 1
        print('%-18s %-6d %-5s ub=%d t4=%d/t4go=%d gs=%d/gsb=%d | yr=%d sel=%d | %d/%d  %s' % (
            name, n, 'PASS' if ok else 'FAIL', g('pub'), g('pt4'), g('pt4go'), g('pgs'), g('pgsb'),
            g('pyr'), g('psel'), g('pcsrok'), g('pcsrno'), ('' if ok else msg[:60])))
    print('[c6prune] 用例 %d/%d PASS' % (len(CASES) - bad, len(CASES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
