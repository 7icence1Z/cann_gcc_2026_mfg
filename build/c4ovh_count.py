#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
build/c4ovh_count.py —— c4（D=2 / fp32 / K>=64 / 单批 / 判题拓扑 bn=40）的
「每查询各构件执行次数」插桩计数器。

纪律（AGENTS.md §9⑳ / 本次任务书）：
  * 本地只产出 **[LOCAL COUNT]**（执行次数），不产出任何"实测 µs"；
    价格乘法在 build/c4ovh_REPORT.md 里标 **[MODEL]**。
  * 门禁全跑 bn=1，而 `RadiusGlobalCSR` 的入口闸是 `a.bn != 40 -> return false`
    ⇒ 必须跑 **bn=40** 才算覆盖到待测路径。本脚本默认 bn=40，另可 --bn 1 做对照。

用法：
    python -X utf8 -B build/c4ovh_count.py                # bn=40，c4like
    python -X utf8 -B build/c4ovh_count.py --bn 1         # 门禁口径（对照，预期 ok=0）
    python -X utf8 -B build/c4ovh_count.py --n 20180 --m 7585 --r 0.024

改动面：只新建本文件；TU 生成在 %TEMP%\\_c4ovh，不碰任何既有文件。
"""
import argparse
import io
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import ab2dt as ab  # noqa: E402

PKG = 'v2335-us4-fma'
BEGIN = '// ======== [CORE-BEGIN] ========'
END = '// ======== [CORE-END] ========'

# ----------------------------------------------------------------------------
# 计数器（全部落在 AscendC 名字空间里，桩与 CORE 段都能不做限定地用）
# ----------------------------------------------------------------------------
COUNTERS = r'''
namespace AscendC {
static long long g_c4_ph = 0;                 // 当前阶段标记（0=前段 1..6=阶段）
static long long g_ph_lane[8] = {0,0,0,0,0,0,0,0};   // [LOCAL COUNT] 向量 lane 数（按阶段）
static long long g_ph_vec[8]  = {0,0,0,0,0,0,0,0};   // [LOCAL COUNT] 向量指令条数（按阶段）
static long long g_c4_dcp  = 0;               // DataCopyPad GM->UB 调用次数
static long long g_c4_dcpw = 0;               // DataCopyPad UB->GM 调用次数
static long long g_c4_dcp_b = 0;              // GM->UB 字节
static long long g_c4_dcpw_b = 0;             // UB->GM 字节
static long long g_c4_cell = 0;               // 阶段5 进入「装得下」分支的格数
static long long g_c4_cellspan = 0;           // 阶段5 循环总迭代数（含被跳过的格）
static long long g_c4_qn = 0;                 // 这些格的查询数总和
static long long g_c4_real = 0;               // 这些格的真实候选数总和
static long long g_c4_used = 0;               // 对齐前 used 总和
static long long g_c4_nsl = 0;                // slot（行）数总和
static long long g_c4_al = 0;                 // 对齐后池长 al64 总和
static long long g_c4_spok = 0;               // spOK 为真的格数
static long long g_c4_qsarm = 0;              // qsArm 为真的格数
static long long g_c4_sortg = 0;              // RadiusSortPoolG 调用次数
static long long g_c4_sortlanes = 0;          // 其长度总和
static long long g_c4_batch = 0;              // 阶段5 查询批次数
static long long g_c4_nb = 0;                 // 批次内查询数总和（= Σnb）
static long long g_c4_as = 0;                 // 槽宽 as 总和
static long long g_c4_gmst_p = 0;             // 阶段4 点侧 GM 标量存
static long long g_c4_gmst_q = 0;             // 阶段4 查询侧 GM 标量存
static long long g_c4_gmst_cn = 0;            // 阶段5 pCN GM 标量存
static long long g_c4_s6 = 0;                 // 阶段6 vecOut0 的 totN 型 lane-OP 总量
static long long g_c4_okv = 0;                // 本次 core：走到 return true
static long long g_c4_nqv = 0;                // 本次 core 的 nq
static long long g_c4_ok[64] = {0};
static long long g_c4_nq[64] = {0};
static long long g_c4_badd = 0;
static long long g_c4_n_tot = 0;   // [FIXTURE] 全点集大小（阶段 2 全量扫描用）
static long long g_c4_m_tot = 0;   // [FIXTURE] 全查询集大小
}
'''


# ----------------------------------------------------------------------------
# 文本补丁
# ----------------------------------------------------------------------------
def _idx_of(lines, needle, expect=1):
    idx = [i for i, ln in enumerate(lines) if needle in ln]
    if len(idx) != expect:
        raise SystemExit('[patch] 锚点命中 %d 次（要 %d）：%r' % (len(idx), expect, needle))
    return idx[0]


def patch_lines(lines, needle, code, mode='after', expect=1):
    i = _idx_of(lines, needle, expect)
    if mode == 'before':
        lines.insert(i, code)
        return i
    ind = len(lines[i]) - len(lines[i].lstrip())
    lines.insert(i + 1, ' ' * ind + code)
    return i + 1


def patch_all_before(lines, needle, code, expect_min=1):
    """在**每一处**命中行的前面插一行（同一构件在多个分支里各有一份）。"""
    idx = [i for i, ln in enumerate(lines) if needle in ln]
    if len(idx) < expect_min:
        raise SystemExit('[patch] 锚点只命中 %d 次：%r' % (len(idx), needle))
    for i in reversed(idx):
        ind = len(lines[i]) - len(lines[i].lstrip())
        lines.insert(i, ' ' * ind + code)
    return len(idx)


def patch_all_inline(lines, old, new):
    """把**每一处**命中行内部的子串都换掉。"""
    idx = [i for i, ln in enumerate(lines) if old in ln]
    if not idx:
        raise SystemExit('[patch] 锚点未命中：%r' % old)
    for i in idx:
        lines[i] = lines[i].replace(old, new)
    return len(idx)


def patch_inline(lines, old, new, expect=1, k=0):
    """把命中行内部的子串换掉（原地改，不增行）；k = 命中序号。"""
    idx = [i for i, ln in enumerate(lines) if old in ln]
    if len(idx) != expect:
        raise SystemExit('[patch] 锚点命中 %d 次（要 %d）：%r' % (len(idx), expect, old))
    i = idx[k]
    lines[i] = lines[i].replace(old, new)
    return i


def patch_text(text, old, new, expect=1):
    c = text.count(old)
    if c != expect:
        raise SystemExit('[patch] 字面命中 %d 次（要 %d）：%r' % (c, expect, old[:70]))
    return text.replace(old, new)


def patch_core(core):
    lines = core.split('\n')

    # ---- 每核入口：清 ok/nq ----
    patch_lines(lines, 'kAny = false;', 'g_c4_okv = 0; g_c4_nqv = 0;')
    # ---- 每核 nq（分区出来的查询数）----
    patch_lines(lines, 'if (nq > (int64_t)RadiusCsrUB<DD>::pcap) { return false; }',
                'g_c4_nqv = (long long)nq;', mode='before')
    # ---- 阶段标记 ----
    for n, tag in ((1, '// ================= 阶段 1：'),
                   (2, '// ================= 阶段 2：'),
                   (3, '// ================= 阶段 3：'),
                   (4, '// ================= 阶段 4：'),
                   (5, '// ================= 阶段 5：'),
                   (6, '// ================= 阶段 6：')):
        patch_lines(lines, tag, 'g_c4_ph = %d;' % n)
    # ---- [FIXTURE] 40 核必须算出同一个网格：把抽样 bbox 钉成 fixture 的真 bbox ----
    patch_lines(lines, 'u.raw.SetValue(0u, mnx);',
                'mnx = 0.0f; mxx = 1.0f; mny = 0.0f; mxy = 1.0f;   // [FIXTURE] 网格 = fixture 真 bbox（40 核一致）',
                mode='before')
    # ---- 阶段5：格循环 ----
    patch_lines(lines, 'for (int32_t c = cB; c < cE; ++c) {',
                'g_c4_cellspan += (long long)(cE - cB);', mode='before')
    patch_lines(lines, 'if (real > 0 && al64 <= (int32_t)RadiusCsrUB<DD>::pcap) {',
                '{ ++g_c4_cell; g_c4_qn += qn; g_c4_real += real; g_c4_used += used;'
                ' g_c4_nsl += nsl; g_c4_al += (long long)al64; }', mode='before')
    patch_lines(lines, 'const bool qsArm = qsWant && spCal && (spLeg96 != 0);',
                'if (spOK) { ++g_c4_spok; } if (qsArm) { ++g_c4_qsarm; }')
    # ---- 排池：本地桩**没有排序语义**（AGENTS §7）⇒ 只计数、不执行；
    #      其内部 op 量按源码结构在报告里用 [MODEL] 逐条列出（cells/al 是 [LOCAL COUNT]）
    patch_lines(lines, 'if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }',
                '{ ++g_c4_sortg; g_c4_sortlanes += (long long)al; }   // [SKIP-SORT] 排序桩无语义',
                mode='before', expect=1)
    # ---- 阶段5 批次 ----
    patch_lines(lines, 'const int32_t w = nb * as;',
                '++g_c4_batch; g_c4_nb += nb; g_c4_as += (long long)as;')
    # ---- 阶段4 标量 GM 存（点侧 / 查询侧；同一构件每个分支各一份 ⇒ 逐处插）----
    #   ⚠️ 这些存点在源码里常挂在**无花括号的 if/else** 下 ⇒ 不能另起一行插语句（会改语义、真炸），
    #      一律用逗号表达式就地计数。
    patch_inline(lines, 'pSX[(uint32_t)dst] = vx;',
                 '{ if ((uint32_t)dst >= (uint32_t)g_c4_n_tot) { if (g_c4_badd == 0) { g_c4_badd = 1;'
                 ' fprintf(stderr, "[BADD] dst=%d cid=%d cMy0=%.0f cMyCid=%.0f myf=%d cidCache=%d\\n", dst, cid,'
                 ' u.cMy.GetValue(0u), u.cMy.GetValue((uint32_t)cid), (int)myf, (int)cidCache); } dst = 0; }'
                 ' pSX[(uint32_t)dst] = (++g_c4_gmst_p, vx); }')
    patch_inline(lines, 'pSY[(uint32_t)dst] = vy;', 'pSY[(uint32_t)dst] = (++g_c4_gmst_p, vy);')
    patch_inline(lines, 'pSJ[(uint32_t)dst] = fj;', 'pSJ[(uint32_t)dst] = (++g_c4_gmst_p, fj);')
    patch_inline(lines, 'pQX[(uint32_t)dst] = vx;', 'pQX[(uint32_t)dst] = (++g_c4_gmst_q, vx);')
    patch_inline(lines, 'pQY[(uint32_t)dst] = vy;', 'pQY[(uint32_t)dst] = (++g_c4_gmst_q, vy);')
    patch_inline(lines, 'pQJ[(uint32_t)dst] = (float)(int32_t)(st + t);',
                 'pQJ[(uint32_t)dst] = (++g_c4_gmst_q, (float)(int32_t)(st + t));')
    #   pCN：spOK 支 / qsArm 支 / kW 支各一处（逐处计数，expect=2 表示 qi 型两处）
    patch_all_inline(lines, 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;',
                     'pCN[(uint32_t)qi] = (++g_c4_gmst_cn, (float)(int32_t)cnt);')
    patch_all_inline(lines, 'pCN[(uint32_t)qi] = 0.0f;', 'pCN[(uint32_t)qi] = (++g_c4_gmst_cn, 0.0f);')
    # ---- 阶段6 ----
    patch_lines(lines, 'const uint32_t totN = (uint32_t)(nb * kk8);',
                'g_c4_s6 += 10LL * (long long)totN;')
    # ---- [FIXTURE] 40 核协作在本机无法真并行（syncAll 是 no-op）⇒ 把阶段 2 改成
    #      「每核都扫全量、写同一行 0」⇒ 40 行归约 = 1× 正确的全量直方图，40 核看到同一张全局格表。
    #      代价：阶段 2 的计数被放大 40 倍（报告里除以 40）；阶段 4/5 仍按本核区间跑，口径不变。
    patch_inline(lines, 'for (int64_t st = p0; st < p1; st += (int64_t)RadiusCsrUB<DD>::pblk) {',
                 'for (int64_t st = 0; st < g_c4_n_tot; st += (int64_t)RadiusCsrUB<DD>::pblk) {', expect=2, k=0)
    patch_inline(lines, 'for (int64_t st = q0; st < q1; st += (int64_t)RadiusCsrUB<DD>::pblk) {',
                 'for (int64_t st = 0; st < g_c4_m_tot; st += (int64_t)RadiusCsrUB<DD>::pblk) {', expect=2, k=0)
    patch_inline(lines, 'const int64_t rem = p1 - st;', 'const int64_t rem = g_c4_n_tot - st;', expect=2, k=0)
    patch_inline(lines, 'const int64_t rem = q1 - st;', 'const int64_t rem = g_c4_m_tot - st;', expect=2, k=0)
    patch_inline(lines, 'const int32_t pb0 = (int32_t)(st - p0);', 'const int32_t pb0 = (int32_t)st;', expect=2, k=0)
    patch_inline(lines, 'const int32_t qb0 = (int32_t)(st - q0);', 'const int32_t qb0 = (int32_t)st;', expect=2, k=0)
    patch_inline(lines, 'DataCopyPad(gPH[(uint32_t)(a.bid * C)], ', 'DataCopyPad(gPH[(uint32_t)(0u)], ')
    patch_inline(lines, 'DataCopyPad(gQH[(uint32_t)(a.bid * C)], ', 'DataCopyPad(gQH[(uint32_t)(0u)], ')
    # ---- 成功出口（最后一次 return true）----
    last_true = max(i for i, ln in enumerate(lines) if ln.strip() == 'return true;')
    lines.insert(last_true, '    g_c4_okv = 1;')
    return '\n'.join(lines)


def patch_shim(shim):
    # 向量 lane 计数：{ ++g_n_vec;  开头的 8 个逐元素算术（参数名都是 count）
    shim = patch_text(shim, '{ ++g_n_vec;',
                      '{ ++g_n_vec; g_ph_lane[g_c4_ph] += (long long)count; ++g_ph_vec[g_c4_ph];',
                      expect=8)
    shim = patch_text(shim, '++g_n_vec; ++g_n_cmp;',
                      '++g_n_vec; ++g_n_cmp; g_ph_lane[g_c4_ph] += (long long)calCount; ++g_ph_vec[g_c4_ph];')
    shim = patch_text(shim, '(void)srcMode; ++g_n_vec; ++g_n_gmsk;',
                      '(void)srcMode; ++g_n_vec; ++g_n_gmsk;'
                      ' g_ph_lane[g_c4_ph] += (long long)calCount; ++g_ph_vec[g_c4_ph];')
    shim = patch_text(shim, '++g_n_gath;',
                      '++g_n_gath; g_ph_lane[g_c4_ph] += (long long)count; ++g_ph_vec[g_c4_ph];')
    # 本地排序桩没有真语义（AGENTS §7「shim 无排序模型」）⇒ 排出来的下标是垃圾，
    #   `Gather` 会读到 UB 之外。计数与排序正确性无关，这里只把下标夹进 UB 内。
    shim = patch_text(shim,
                      '        const uint32_t byteOff = srcBaseAddr + srcOffset.p[i];\n'
                      '        dst.p[i] = src.p[byteOff / (uint32_t)sizeof(T)];',
                      '        const uint32_t byteOff = srcBaseAddr + srcOffset.p[i];\n'
                      '        const uint32_t zi = byteOff / (uint32_t)sizeof(T);\n'
                      '        dst.p[i] = src.p[zi > (uint32_t)(188 * 1024 / sizeof(T)) ? 0u : zi];')
    # DataCopyPad GM->UB：调用次数 + 字节
    shim = patch_text(shim, '    (void)pp;\n    ++g_n_dc;',
                      '    (void)pp;\n    ++g_n_dc; ++g_c4_dcp; g_c4_dcp_b += (long long)p.blockLen;')
    # DataCopyPad UB->GM
    shim = patch_text(shim,
                      'inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {',
                      'inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {'
                      '\n    ++g_c4_dcpw; g_c4_dcpw_b += (long long)p.blockLen;')
    return shim


def patch_shim_sort(s):
    # Sort32 / MrgSort 的 proposal 数已有计数器；这里只把 lane 量记到阶段桶里
    s = patch_text(s, 'V2202CntAdd(g_sort32_pairs, 32);',
                   'V2202CntAdd(g_sort32_pairs, 32); g_ph_lane[g_c4_ph] += 32;', expect=2)
    return s


# ----------------------------------------------------------------------------
# 驱动（判题形状 c4like）
# ----------------------------------------------------------------------------
STUBS = r'''
// ---- 真机由 kernel_operator.h / 框架提供的少量符号（与 build/gate_kentry.py 逐字同）----
#define __global__
#define GM_ADDR uint8_t*
#define KERNEL_TASK_TYPE_DEFAULT(x) ((void)0)
#define KERNEL_TYPE_MIX_AIV_1_0 0
#define REGISTER_TILING_DEFAULT(x) ((void)0)
#define MTE2_S MTE2_V
namespace AscendC { inline void SyncAll() {} }
static long long g_k_bn = 1;
static long long g_k_bid = 0;
inline int64_t GetBlockNum() { return g_k_bn; }
inline int64_t GetBlockIdx() { return g_k_bid; }
'''

MAIN = r'''
static const int C4_NN = 24576;   // >= n
static const int C4_MM = 8192;    // >= m
static const int C4_KK = 64;

static float  g_x[2 * C4_NN] __attribute__((aligned(64)));
static float  g_y[2 * C4_NN] __attribute__((aligned(64)));
static int64_t g_px[2] __attribute__((aligned(64)));
static int64_t g_py[2] __attribute__((aligned(64)));
static int64_t g_out[2 * (size_t)C4_MM * C4_KK + 16384] __attribute__((aligned(64)));
static uint32_t g_tl[16] __attribute__((aligned(64)));

static unsigned long long g_rng = 88172645463325252ULL;
static double rnd01() {
    g_rng ^= g_rng << 13; g_rng ^= g_rng >> 7; g_rng ^= g_rng << 17;
    return (double)((g_rng >> 11) & ((1ULL << 53) - 1)) / 9007199254740992.0;
}

static void kv(const char *n, long long v) { printf("KV %s %lld\n", n, v); }

template <typename DT, bool SM, bool CSR>
static void launch() {
    radius<DT, SM, CSR>(reinterpret_cast<GM_ADDR>(g_x), reinterpret_cast<GM_ADDR>(g_y),
                        reinterpret_cast<GM_ADDR>(g_px), reinterpret_cast<GM_ADDR>(g_py),
                        reinterpret_cast<GM_ADDR>(g_out), nullptr,
                        reinterpret_cast<GM_ADDR>(g_tl));
}

int main(int argc, char **argv) {
    int bn = 40, n = 20180, m = 7585, k = 64, ign = 0, cores = 1;
    float r = 0.024f;
    for (int i = 1; i < argc; ++i) {
        const char *a = argv[i];
        if (!strcmp(a, "--bn")) { bn = atoi(argv[++i]); }
        else if (!strcmp(a, "--n")) { n = atoi(argv[++i]); }
        else if (!strcmp(a, "--m")) { m = atoi(argv[++i]); }
        else if (!strcmp(a, "--k")) { k = atoi(argv[++i]); }
        else if (!strcmp(a, "--r")) { r = (float)atof(argv[++i]); }
        else if (!strcmp(a, "--ign")) { ign = atoi(argv[++i]); }
        else if (!strcmp(a, "--cores")) { cores = atoi(argv[++i]); }
        else { printf("BADARG %s\n", a); return 2; }
    }
    if (n > 2 * C4_NN || m > C4_MM) { printf("BADFIX\n"); return 2; }

    // ---- fixture：均匀 [0,1)^2（点集与查询集独立 ⇒ ignore_same_index 无意义）----
    for (int i = 0; i < n; ++i) { g_x[2 * i] = (float)rnd01(); g_x[2 * i + 1] = (float)rnd01(); }
    for (int i = 0; i < m; ++i) { g_y[2 * i] = (float)rnd01(); g_y[2 * i + 1] = (float)rnd01(); }
    g_px[0] = 0; g_px[1] = n;
    g_py[0] = 0; g_py[1] = m;
    g_tl[0] = (uint32_t)n; g_tl[1] = (uint32_t)m; g_tl[2] = 2u; g_tl[3] = (uint32_t)k;
    g_tl[4] = 1u; g_tl[5] = 1u; g_tl[6] = 0u; g_tl[7] = (uint32_t)ign;
    { union { float f; uint32_t u; } c; c.f = r * r; g_tl[8] = c.u; c.f = r; g_tl[9] = c.u; }
    g_tl[10] = 0u; g_tl[11] = 32u;

    // ---- 40 行 bbox 预铺真值（syncAll 在本地是 no-op ⇒ 必须先铺，否则每核读到别人的零行）----
    {
        float *bb = reinterpret_cast<float *>(g_out);
        for (int c = 0; c < 40; ++c) {
            bb[c * 8 + 0] = 0.0f; bb[c * 8 + 1] = 1.0f;
            bb[c * 8 + 2] = 0.0f; bb[c * 8 + 3] = 1.0f;
            bb[c * 8 + 4] = 0.0f; bb[c * 8 + 5] = 1.0f;
            bb[c * 8 + 6] = 0.0f; bb[c * 8 + 7] = 0.0f;
        }
    }

    g_k_bn = bn;
    AscendC::g_c4_n_tot = n;
    AscendC::g_c4_m_tot = m;
    long long nq_sum = 0, ok_sum = 0;
    for (int c = 0; c < bn && c < cores; ++c) {
        g_k_bid = c;
        AscendC::g_c4_okv = 0; AscendC::g_c4_nqv = 0;
        fprintf(stderr, "[dbg] core %d launch ...\\n", c); fflush(stderr);
        launch<float, false, true>();
        fprintf(stderr, "[dbg] core %d ok=%lld nq=%lld cells=%lld span=%lld\\n", c,
                AscendC::g_c4_okv, AscendC::g_c4_nqv, AscendC::g_c4_cell, AscendC::g_c4_cellspan);
        fflush(stderr);
        AscendC::g_c4_ok[c] = AscendC::g_c4_okv;
        AscendC::g_c4_nq[c] = AscendC::g_c4_nqv;
        ok_sum += AscendC::g_c4_okv;
        nq_sum += AscendC::g_c4_nqv;
    }

    printf("KV bn %d\n", bn);
    printf("KV n %d\n", n);
    printf("KV m %d\n", m);
    printf("KV k %d\n", k);
    printf("KV ok_cores %lld\n", ok_sum);
    printf("KV sum_nq %lld\n", nq_sum);
    for (int c = 0; c < bn; ++c) {
        printf("PC %d ok %lld nq %lld\n", c, AscendC::g_c4_ok[c], AscendC::g_c4_nq[c]);
    }
    kv("vec", AscendC::g_n_vec);
    kv("cmp", AscendC::g_n_cmp);
    kv("gmsk", AscendC::g_n_gmsk);
    kv("gath", AscendC::g_n_gath);
    kv("get", AscendC::g_n_get);
    kv("set", AscendC::g_n_set);
    kv("get_gm", AscendC::g_n_get_gm);
    kv("bar", AscendC::g_n_bar);
    kv("sf", AscendC::g_n_sf);
    kv("wait", AscendC::g_n_wait);
    kv("dcc", AscendC::g_n_dcc);
    kv("dcp", AscendC::g_c4_dcp);
    kv("dcpw", AscendC::g_c4_dcpw);
    kv("dcp_bytes", AscendC::g_c4_dcp_b);
    kv("dcpw_bytes", AscendC::g_c4_dcpw_b);
    kv("lane", (long long)(AscendC::g_ph_lane[0] + AscendC::g_ph_lane[1] + AscendC::g_ph_lane[2]
        + AscendC::g_ph_lane[3] + AscendC::g_ph_lane[4] + AscendC::g_ph_lane[5] + AscendC::g_ph_lane[6]));
    for (int p = 0; p < 7; ++p) {
        printf("PH %d lane %lld vec %lld\n", p, AscendC::g_ph_lane[p], AscendC::g_ph_vec[p]);
    }
    kv("cells", AscendC::g_c4_cell);
    kv("cellspan", AscendC::g_c4_cellspan);
    kv("cell_qn", AscendC::g_c4_qn);
    kv("cell_real", AscendC::g_c4_real);
    kv("cell_used", AscendC::g_c4_used);
    kv("cell_nsl", AscendC::g_c4_nsl);
    kv("cell_al", AscendC::g_c4_al);
    kv("spok", AscendC::g_c4_spok);
    kv("qsarm", AscendC::g_c4_qsarm);
    kv("sortg", AscendC::g_c4_sortg);
    kv("sortlanes", AscendC::g_c4_sortlanes);
    kv("batch", AscendC::g_c4_batch);
    kv("sum_nb", AscendC::g_c4_nb);
    kv("sum_as", AscendC::g_c4_as);
    kv("gmst_p", AscendC::g_c4_gmst_p);
    kv("gmst_q", AscendC::g_c4_gmst_q);
    kv("gmst_cn", AscendC::g_c4_gmst_cn);
    kv("s6_lane", AscendC::g_c4_s6);
    kv("sort32_calls", g_sort32_calls);
    kv("sort32_pairs", g_sort32_pairs);
    kv("mrgsort_calls", g_mrgsort_calls);
    kv("mrgsort_pairs", g_mrgsort_pairs);
    printf("RESULT: DONE\n");
    return 0;
}
'''


def compose(core_patched):
    kp = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
    tp = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius_tiling.h')
    src = io.open(kp, encoding='utf-8', newline='').read()
    core = src.split(BEGIN, 1)[1].split(END, 1)[0]
    tail = src.split(END, 1)[1].replace('}  // namespace', '', 1)
    til = io.open(tp, encoding='utf-8', newline='').read().replace('#pragma once', '')
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    _OLD = 'static unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));'
    if shim.count(_OLD) == 1:
        shim = shim.replace(_OLD,
                            'static thread_local unsigned char g_vec_ub[192 * 1024] '
                            '__attribute__((aligned(32)));')
    shim_sort = io.open(os.path.join(ROOT, 'build', 'v2202_suite', 'shim_sort.h'),
                        encoding='utf-8').read()
    shim = patch_shim(shim)
    shim_sort = patch_shim_sort(shim_sort)
    core = patch_core(core) if core_patched is None else core_patched
    return '\n'.join([
        '// 自动生成（build/c4ovh_count.py），勿手改  pkg=%s' % PKG,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        '#include <cstdio>', '#include <cstring>', '#include <cstdlib>', '#include <cstdint>',
        SIMPRELUDE(),
        COUNTERS,
        '#define V2202_SHIM_INLINED 1',
        shim, shim_sort,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        til, STUBS, core, tail, MAIN,
    ])


def SIMPRELUDE():
    return '\n'.join([ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bn', default='40')
    ap.add_argument('--n', default='20180')
    ap.add_argument('--m', default='7585')
    ap.add_argument('--k', default='64')
    ap.add_argument('--r', default='0.024')
    ap.add_argument('--ign', default='0')
    ap.add_argument('--cores', default='1', help='只跑前 N 个核（默认 1：本机无法真并行跑 40 核协作）')
    ap.add_argument('--keep', action='store_true')
    args = ap.parse_args()

    kp = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
    src = io.open(kp, encoding='utf-8', newline='').read()
    core = src.split(BEGIN, 1)[1].split(END, 1)[0]
    core_p = patch_core(core)
    text = compose(core_p)

    outd = os.path.join(tempfile.gettempdir(), '_c4ovh')
    os.makedirs(outd, exist_ok=True)
    tu = os.path.join(outd, '_tu_c4ovh.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    exe = os.path.join(outd, '_c4ovh.exe')
    p = subprocess.run([ab.GXX, '-O1', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        err = ((p.stdout or '') + (p.stderr or '')).strip().splitlines()
        keep = [ln for ln in err if 'error' in ln or 'undefined' in ln or 'expected' in ln]
        print('编译失败：')
        print('\n'.join((keep or err)[:40]))
        return 1
    cmd = [exe, '--bn', args.bn, '--n', args.n, '--m', args.m,
           '--k', args.k, '--r', args.r, '--ign', args.ign, '--cores', args.cores]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    sys.stdout.write(r.stdout or '')
    if r.returncode != 0:
        sys.stderr.write(r.stderr or '')
        return r.returncode
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
