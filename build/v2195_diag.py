# -*- coding: utf-8 -*-
# =============================================================================
# v2195 设计前的只读诊断：判定 c4/c5 在 `RadiusGlobalCSR` 主批循环里**到底走哪条臂**
#
#   为什么需要：派单说「逐查询串行尾」在 `!spOK` 的 qsArm/标量路（pCN 在 L5004），
#   但 `v2192` NOTES §4.3 又声称 c4 进 `spOK` 批。两条说法必须用**插桩计数**裁决，
#   否则会把新分支挂到一条 c4/c5 根本不执行的路上（AGENTS §9 第 20 条）。
#
#   做法：把基线 kernel 复制到 build/v2195_diag_kernel.cpp，按**唯一锚点**插 `MechHook`，
#   用 v2192 门禁的同一套仪器（v2188 DRV / ab2dt shim / 40 线程 SyncAll）跑选定用例，
#   打印每条臂的 40 核合计执行次数。**不改任何既有包、不改任何既有脚本。**
#
#   用法：python -X utf8 -B build/v2195_diag.py [case 子串...]
# =============================================================================
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))

_spec = importlib.util.spec_from_file_location('_v92', os.path.join(HERE, 'v2192_verify.py'))
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
A, ab = M.A, M.ab
v88 = M.v88

PKG = 'v2192-ms-tail3del'
KERN = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'v2195_diag_out')
os.makedirs(OUTD, exist_ok=True)
TMPK = os.path.join(OUTD, 'kernel_probe.cpp')

NM = ['batches', 'spOK_batch', 'spOK_nb_ge2', 'spOK_nb_sum', 'nspOK_batch', 'nspOK_nb_ge2',
      'nspOK_nb_sum', 'spOK_gmask', 'spOK_tail_rs', 'spOK_pcn',
      'nspOK_gmask', 'qsArm_sort', 'scalar_q', 'nspOK_pcn',
      'nhx_gt_kk8', 'nhx_sum', 'cnt_sum', 'cnt_eq_kk', 'contig_pairs', 'all_pairs',
      'qi0_mod8']
MECH_GLOB = r'''
static thread_local long long g_mech[40] = {0};
inline void MechHook(int id, long long v) { g_mech[id] += v; }
'''

# 从 v88.DRV 派生 40 槽版本（只改 mech 数组大小）
DRV = v88.DRV
assert DRV.count('static long long g_pbT[40 * 16];') == 1
DRV = DRV.replace('static long long g_pbT[40 * 16];',
                  'static long long g_pbT[40 * 16];\nstatic long long g_mechT[40 * 40];')
assert DRV.count('for (int i = 0; i < 16; ++i) { g_pbT[t * 16 + i] = g_pb[i]; }') == 1
DRV = DRV.replace('for (int i = 0; i < 16; ++i) { g_pbT[t * 16 + i] = g_pb[i]; }',
                  'for (int i = 0; i < 16; ++i) { g_pbT[t * 16 + i] = g_pb[i]; }\n'
                  '            for (int i = 0; i < 40; ++i) { g_mechT[t * 40 + i] = g_mech[i]; }')
assert DRV.count('long long nqsum = 0, PB[16] = {0}, REG[8][16];') == 1
DRV = DRV.replace('long long nqsum = 0, PB[16] = {0}, REG[8][16];',
                  'long long nqsum = 0, PB[16] = {0}, REG[8][16], MM[40] = {0};')
assert DRV.count('for (int i = 0; i < 16; ++i) { PB[i] += g_pbT[t * 16 + i]; }') == 1
DRV = DRV.replace('for (int i = 0; i < 16; ++i) { PB[i] += g_pbT[t * 16 + i]; }',
                  'for (int i = 0; i < 16; ++i) { PB[i] += g_pbT[t * 16 + i]; }\n'
                  '        for (int i = 0; i < 40; ++i) { MM[i] += g_mechT[t * 40 + i]; }')
_old = ('    for (int i = 0; i < 16; ++i) { std::printf(" %s=%lld", NM[i], PB[i]); }\n'
        '    std::printf("\\n");')
assert DRV.count(_old) == 1
DRV = DRV.replace(_old,
                  '    for (int i = 0; i < 16; ++i) { std::printf(" %s=%lld", NM[i], PB[i]); }\n'
                  '    std::printf(" MECH=");\n'
                  '    for (int i = 0; i < 40; ++i) { std::printf(i ? ",%lld" : "%lld", MM[i]); }\n'
                  '    std::printf("\\n");')


def sub1(txt, old, new, tag):
    n = txt.count(old)
    assert n == 1, 'anchor %s count=%d' % (tag, n)
    return txt.replace(old, new)


def make_probe_kernel():
    txt = io.open(KERN, encoding='utf-8', newline='').read()
    # 0/1/2/3：批循环每次迭代；spOK 与否；nb>=2 计数与 nb 累加
    txt = sub1(txt, '                    const int32_t w = nb * as;',
               '                    MechHook(0, 1);\n'
               '                    MechHook(1, spOK ? 1 : 0);\n'
               '                    MechHook(2, (spOK && (nb >= 2)) ? 1 : 0);\n'
               '                    MechHook(3, spOK ? (long long)nb : 0);\n'
               '                    MechHook(4, spOK ? 0 : 1);\n'
               '                    MechHook(5, (!spOK && (nb >= 2)) ? 1 : 0);\n'
               '                    MechHook(6, spOK ? 0 : (long long)nb);\n'
               '                    const int32_t w = nb * as;', 'w')
    txt = sub1(txt,
               '                            const int32_t nc8 = (cnt + 7) & ~7;\n'
               '                            if (nc8 > 0) {\n'
               '                                Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);',
               '                            MechHook(14, (nhx > (int32_t)kk8) ? 1 : 0);\n'
               '                            MechHook(15, nhx);\n'
               '                            MechHook(16, cnt);\n'
               '                            MechHook(17, (cnt >= (int32_t)kk) ? 1 : 0);\n'
               '                            if (tq + 1 < nb) { MechHook(19, 1); '
               'const int32_t gp = (int32_t)u.qif.GetValue((uint32_t)(q + tq + 1)) - (int32_t)qi; '
               'MechHook(18, (gp == 1) ? 1 : 0); MechHook(21, (gp >= 2 && gp <= 8) ? 1 : 0); '
               'MechHook(22, (gp >= 9 && gp <= 64) ? 1 : 0); MechHook(23, (gp > 64) ? 1 : 0); '
               'MechHook(24, (gp <= 0) ? 1 : 0); }\n'
               '                            const int32_t nc8 = (cnt + 7) & ~7;\n'
               '                            if (nc8 > 0) {\n'
               '                                Cast(rw, u.dd[(uint32_t)(tq * as)], RoundMode::CAST_NONE, (uint32_t)nc8);',
               'spStat')
    txt = sub1(txt, '                    MechHook(0, 1);',
               '                    MechHook(0, 1);\n'
               '                    MechHook(20, spOK ? (long long)al64 : 0);\n'
               '                    MechHook(25, spOK ? (long long)(nb * as) : 0);\n'
               '                    MechHook(26, (spOK && (kk8 <= as)) ? 1 : 0);', 'qw')
    # spOK 臂：GatherMask 批 / 逐查询 Cast 尾 / pCN
    txt = sub1(txt, '                            GatherMask(ddI[(uint32_t)(tq * as)], u.ppj.template ReinterpretCast<int32_t>(),',
               '                            MechHook(7, 1);\n'
               '                            GatherMask(ddI[(uint32_t)(tq * as)], u.ppj.template ReinterpretCast<int32_t>(),', 'spGM')
    txt = sub1(txt,
               '                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
               '                            LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];',
               '                            MechHook(8, 1);\n'
               '                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
               '                            LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];', 'spTail')
    txt = sub1(txt, '                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;',
               '                            MechHook(9, 1);\n'
               '                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;', 'spPCN')
    # !spOK 臂：GatherMask / qsArm 排序 / 标量路 / pCN
    txt = sub1(txt, '                    GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),',
               '                    MechHook(10, 1);\n'
               '                    GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),', 'nsGM')
    txt = sub1(txt, '                    if (qsArm && (nhx > 0) && (nhx <= 96)) {',
               '                    MechHook(11, 1);\n'
               '                    if (qsArm && (nhx > 0) && (nhx <= 96)) {', 'qsSort')
    txt = sub1(txt, '                    if (qsArm) { RadiusProbeHook(4, nhx); }',
               '                    MechHook(12, 1);\n'
               '                    if (qsArm) { RadiusProbeHook(4, nhx); }', 'scalar')
    txt = sub1(txt,
               '                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n'
               '                    }   // tq',
               '                    MechHook(13, 1);\n'
               '                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n'
               '                    }   // tq', 'nsPCN')
    with io.open(TMPK, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    return TMPK


def compose(mech=True):
    shim = A.patch_shim(io.open(A.SHIM, encoding='utf-8').read())
    core = ab.SIM.extract_core(TMPK)
    core = A._sub1(core,
                   'for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }',
                   'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int64_t)src.p[k]; }', 'cast64')
    core = A._sub1(core,
                   'for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }',
                   'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int32_t)src.p[k]; }', 'cast32')
    parts = [
        '// auto-generated by build/v2195_diag.py',
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        A.MYGLOB, MECH_GLOB, shim, A.SORT_ONLY, A.HOOK,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        '#define RADIUS_PROBE 1',
        core, DRV,
    ]
    tu = os.path.join(OUTD, '_tu_diag.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_diag.exe')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile failed')
    return exe


def main():
    want = sys.argv[1:] or ['c4j-k64', 'c4-same', 'c5-f32-k64', 'c5-f16-k64',
                            'c3j-f16', 'c3j-f32', 'c6-k32', 'c6-k20']
    make_probe_kernel()
    exe = compose()
    cases = [c for c in M.CASES if any(w in c[0] for w in want)]
    print('  %-14s %7s %7s %7s %7s %8s %8s %9s %9s  %s' %
          ('case', 'spOK_b', 'nb≥2', 'nbΣ', 'nspOK_b', 'gmask', 'pCN', 'nhx>kk8', 'nhxΣ',
           'gap:  =1 / 2..8 / 9..64 / >64 / <=0   (pairs)'))
    for c in cases:
        dump = os.path.join(OUTD, 'diag.%s.bin' % c[0])
        kv, err = M.run(exe, c, dump)
        if kv is None:
            print('  %-14s RUN FAIL %s' % (c[0], (err or '')[:60]))
            continue
        me = kv['mech']
        print('  %-14s %7d %7d %7d %7d %8d %8d %9d %9d  %d / %d / %d / %d / %d  (of %d)'
              % (c[0], me[1], me[2], me[3], me[4], me[7], me[9], me[14], me[15],
                 me[18], me[21], me[22], me[23], me[24], me[19]))
        bw = me[3] if me[3] else 1
        print('  %-14s   Σal=%d  Σw=%d  ⇒ 平均 as=%d  sentinel lanes/query=%d'
              % (c[0], me[20], me[25], me[20] // max(1, me[1]), (me[25] // bw) if me[1] else 0))
    return 0


if __name__ == '__main__':
    sys.exit(main())
