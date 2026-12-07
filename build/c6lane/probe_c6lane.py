# -*- coding: utf-8 -*-
"""probe_c6lane.py —— v2566-c6lane 的 c6 自证：臂归属 + 每查询块数 C + 自造用例对拍 + 变异自证。

全部结论来自**执行计数**（插桩只写进本脚本生成的 TU 文本，ops/ 下已冻结的包一字节不动）：
  ① c6 形状到底进哪条臂：pub(UbDirect 进)/pkw(k%8==0 被拒)/pubg(UbDirect 组循环真跑)/
     pt4go(Tile4 过门)/pgs(GridScan 进)/pgsb(GridScan 的 CompareScalar 计数)；
  ② 每查询块数 C 与每次 op 的 lane 数：pgsb / pgsal(=Σal) / pgb(块迭代数) / pseg(segGate 真)；
  ③ 自造 c6 用例对拍「朴素全量扫 + 扫描序 first-K」的 golden（n∈{754,1024,1960,5184}、
     k∈{9,17,31,32}、稀疏 r=6.0 + 稠密 r=2.0、f32/D2/单批、bn∈{20,40}）；
  ④ --mut：把 GridScan 的 `CMPMODE::LE` 改成 `LT`（1 个词，朝错的方向）⇒ c6 用例必须红；
     --mut2：把 `LV_MK` 里的 `NB/8` 改成 `NB/16`（NB=1024 时掩码缓冲不够装 al=1024 位）⇒ 也必须红。

用法（串行、独占）：
  python -X utf8 -B build/c6lane/probe_c6lane.py v2566-c6lane
  python -X utf8 -B build/c6lane/probe_c6lane.py v2566-c6lane --mut
  python -X utf8 -B build/c6lane/probe_c6lane.py v2566-c6lane --mut2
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
    'static long long g_p_ub = 0, g_p_kw = 0, g_p_ubg = 0, g_p_t4go = 0;\n'
    'static long long g_p_gs = 0, g_p_gsb = 0, g_p_gsal = 0, g_p_gb = 0, g_p_seg = 0;\n'
)

A_UB  = '    if constexpr (DD != 2 || FP16) { return false; } else {'
A_KW  = '    if ((kk & 7) == 0) { return false; }'
A_UBG = '    for (int64_t gb = 0; gb < nq; gb += GRP) {'
A_T4G = '        if (a.m <= 0 || a.m > 16777215) { return false; }'
A_GS  = '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);'
A_BLK = '            const uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar 要 64 对齐'
A_CMP = '                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);'
A_MK  = '    const uint32_t LV_MK = (uint32_t)((((NB / 8) + 32) + 31) / 32 * 32);'

INJ = [
    (A_UB,  '    __atomic_fetch_add(&g_p_ub, 1, __ATOMIC_RELAXED);\n' + A_UB),
    (A_KW,  '    __atomic_fetch_add(&g_p_kw, 1, __ATOMIC_RELAXED);\n' + A_KW),
    (A_UBG, '    __atomic_fetch_add(&g_p_ubg, 1, __ATOMIC_RELAXED);\n' + A_UBG),
    (A_T4G, '        __atomic_fetch_add(&g_p_t4go, 1, __ATOMIC_RELAXED);\n' + A_T4G),
    (A_GS,  '    __atomic_fetch_add(&g_p_gs, 1, __ATOMIC_RELAXED);\n' + A_GS +
            '\n    if (segGate) { __atomic_fetch_add(&g_p_seg, 1, __ATOMIC_RELAXED); }'),
    (A_BLK, '            __atomic_fetch_add(&g_p_gb, 1, __ATOMIC_RELAXED);\n' + A_BLK),
    (A_CMP, '                __atomic_fetch_add(&g_p_gsb, 1, __ATOMIC_RELAXED);\n'
            '                __atomic_fetch_add(&g_p_gsal, (long long)al, __ATOMIC_RELAXED);\n'
            + A_CMP),
]
DUMP = ('    fprintf(stderr, "STAT pub=%lld pkw=%lld pubg=%lld pt4go=%lld pgs=%lld '
        'pgsb=%lld pgsal=%lld pgb=%lld pseg=%lld\\n",\n'
        '        g_p_ub, g_p_kw, g_p_ubg, g_p_t4go, g_p_gs, g_p_gsb, g_p_gsal, g_p_gb, g_p_seg);\n')

# (name, n, m, k, r, bn)
CASES = [
    ('c6-n754-k32-b40-sp',   754, 15232, 32, 6.0, 40),
    ('c6-n754-k17-b40-sp',   754, 15232, 17, 6.0, 40),
    ('c6-n754-k9-b40-sp',    754, 15232,  9, 6.0, 40),
    ('c6-n754-k31-b40-dn',   754, 15232, 31, 2.0, 40),
    ('c6-n1024-k17-b40-sp', 1024, 15232, 17, 6.0, 40),
    ('c6-n1024-k31-b40-dn', 1024, 15232, 31, 2.0, 40),
    ('c6-n1960-k32-b40-sp', 1960, 15232, 32, 6.0, 40),
    ('c6-n1960-k17-b40-dn', 1960, 15232, 17, 2.0, 40),
    ('c6-n5184-k17-b40-sp', 5184, 15232, 17, 6.0, 40),
    ('c6-n754-k17-b20-sp',   754, 15232, 17, 6.0, 20),
    ('c6-n754-k31-b20-dn',   754, 15232, 31, 2.0, 20),
]


def main(argv):
    pkg = (argv[1] if len(argv) > 1 else 'v2566-c6lane')
    mut = ('--mut' in argv)
    mut2 = ('--mut2' in argv)
    src = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    body = open(src, encoding='utf-8').read()
    for anchor, _ in INJ:
        c = body.count(anchor)
        if c != 1:
            print('[c6lane] 锚点计数 %d != 1：%r' % (c, anchor[:70]))
            return 2
    RS.DECL = RS.DECL + DECL
    RS.INJ = list(RS.INJ) + INJ
    tag = '_c6l'
    if mut:
        if body.count(A_CMP) != 1:
            print('[c6lane] 变异锚点计数 != 1')
            return 2
        RS.INJ = list(RS.INJ) + [(A_CMP, A_CMP.replace('CMPMODE::LE', 'CMPMODE::LT'))]
        tag = '_c6lm1'
    if mut2:
        if body.count(A_MK) != 1:
            print('[c6lane] 变异2 锚点计数 != 1')
            return 2
        RS.INJ = list(RS.INJ) + [(A_MK, A_MK.replace('(NB / 8)', '(NB / 16)'))]
        tag = '_c6lm2'
    i = RS.DUMP.rindex('} } g_v2202_dump; }')
    RS.DUMP = RS.DUMP[:i] + DUMP + RS.DUMP[i:]
    exe, sec = RS.build_exe(pkg, tag)
    print('[c6lane] %s%s  编译 %.2f s' % (pkg, '  [MUT1 LE->LT]' if mut else ('  [MUT2 NB/8->NB/16]' if mut2 else ''), sec))
    bad = 0
    for name, n, m, k, r, bn in CASES:
        case = RS.ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                             seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                             nohit=False, same=False, bx=1, by=1, half=400)
        c = case[1]
        out = os.path.join(OUTD, '%s%s_%s_b%d.txt' % (pkg, tag, name, bn))
        raw, err = RS.ab.run(exe, c, out, bn)
        if raw is None:
            print('%-22s %-5d CRASH %s' % (name, n, (err or '')[-140:]))
            bad += 1
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = RS.parse_all(err)
        g = lambda key: int(st.get(key, 0) or 0)
        if not ok:
            bad += 1
        nq = (m + bn - 1) // bn
        ss = (g('pgsb') / float(nq)) if nq else 0.0
        la = (g('pgsal') / float(g('pgsb'))) if g('pgsb') else 0.0
        print('%-22s n=%-5d k=%-2d r=%-3.1f b%-2d %-4s ub=%d kw=%d ubg=%d t4go=%d gs=%d '
              'gsb=%d (%.2f/q) al=%d (%.0f) gb=%d seg=%d %s'
              % (name, n, k, r, bn, 'PASS' if ok else 'FAIL', g('pub'), g('pkw'), g('pubg'),
                 g('pt4go'), g('pgs'), g('pgsb'), ss, g('pgsal'), la, g('pgb'), g('pseg'),
                 ('' if ok else msg[:60])))
    print('[c6lane] 用例 %d/%d PASS' % (len(CASES) - bad, len(CASES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
