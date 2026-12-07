# -*- coding: utf-8 -*-
"""[v2122] c6 `ACL error 507015` 根因审计台 —— 对 `v2121-t31-combo` **只读**。

背景（不可改的事实）
--------------------
* T31 判题：c1..c5 有读数（7.103 / 6.863 / 61.608 / 415.748 / 195.414 us），
  **c6 = `ACL error 507015`**，c7/c8 因此 `Skipped`。
* `507015` 在本仓历史里 = **AIV/MTE 非法地址**（向量/搬运指令的基址或寻址越界），
  另一条相近的 `507035` = vector core exception（行跨步非 32 B 整数倍，AGENTS §4-1）。
* **本地 shim 没有一条对齐规则**（AGENTS §4-1 末句：本地 hostsim 100% 全绿）⇒
  `v2121_verify.py` / `v2122_verify.py` 全绿**不能**证伪任何对齐类 bug。
  本脚本的用处：**自己实现真机规则**，逐指令记录基址/长度/越界，把"哪条指令在哪个形状上违规"打出来。

本脚本做三件事（都不改任何包）
-----------------------------
1. **布局模型**：把 `RadiusGlobalCSR` L3853-3931 的 (Gs/Cp, H组落点, qInO0 拆分, 垫存/标量)
   三态搜索在 Python 里逐字重写，先行判出每个 (n,m,k) 会选哪一档（含 `a0/a1/gO` 三个容量数）。
   —— 这是"c6 到底跑的是哪条分支"的唯一可信答案；本地跑出来的分支与它必须一致。
2. **真机规则检查器**：把 shim2098.h 的**每一个**向量/搬运原语在注入点上做
   `AudVec/AudPadGm/AudGather` 三段检查（`build/v2098_us4/shim2098.h` 只读，注入只发生在
   本脚本拼出的临时 TU 里）：
     * 向量 dst/src 基址 32 B 对齐（`507035` 的同一条规则的前半）
     * UB 触及范围 ≤ 188928（本核预算）/ ≤ 196608（硬界）
     * UB→GM `DataCopyPad`：相对 o0/o1 的基址 32 B 对齐、尾部 ≤ gO、最大触及字节
     * `Gather`：dst 基址 32 B、偏移表基址 32 B、**逐 lane 偏移 % sizeof(T) == 0**、
       **逐 lane 源地址落在 UB 内**（这条是真机 `507015` 最典型的形态）
     * `GatherMask`：dst 按 32 B 取整后的尾界（真机按 32 B 粒度落盘）
3. **40 线程真同步驱动**（判题拓扑 `bn=40`），逐用例汇总上面的事实。

判据（可执行）
--------------
* `c4-d2-k64`（`n=20480, m=4096, k=64`，判题 8/8 Pass 的**已证形**）作为**正对照**：
  任何在它身上也非零的计数 ⇒ **不是** c6 的病因，只是本仓常态（脚本会标 `[常态]`）。
* 只有"正对照为 0、c6 形非 0"的计数才是候选根因，脚本标 `[c6 专属]`。

用法
----
    python -B build/v2122_c6_audit.py            # 全集
    python -B build/v2122_c6_audit.py --quick    # 只跑关键交叉点（省时间）
"""
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2121-t31-combo'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2122_c6_audit_out')
os.makedirs(OUTD, exist_ok=True)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ab = _load(os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'), 'ab2dt')
ch = _load(os.path.join(ROOT, 'build', 'v2120_verify_fp16', '_run_v2120_child.py'), '_child2120')

# =====================================================================================
# 1. 布局模型：逐字重写 `RadiusGlobalCSR` L3813-3931（DD==2 档）
# =====================================================================================
PCAP = 4096        # RadiusCsrUB<DD>::pcap
GSC = [32, 24, 16, 12, 8]
NQA_D2 = 4


def align32(x):
    return (x + 31) & ~31


def layout_model(n, m, k, fp16=False, dd=2):
    """返回 dict（或 None = 40 核一致 return false ⇒ 回退标量链）。"""
    kW = (k & 7) != 0
    kAln = (k & 3) != 0
    if m < (1024 if kW else 512):
        return None
    kAny = (dd == 2) and (not fp16) and (1 <= k <= 63) and (256 <= n <= 8192) and (m <= 163840)
    if not kAny:
        # 旧门（T26）：k<64 的 c6 形状一律进不来
        if n < 4096 or m > 131072:
            return None
        if kW:
            if not (dd == 2 and not fp16 and 9 <= k <= 31 and 4096 <= n <= 8192):
                return None
        else:
            if (((16 if (dd == 2 and fp16) else 32) > k) or k > 2048):
                return None
    rst = ((k + 7) & ~7) if kW else k
    qa = 1 if not kAln else (2 if (k & 1) == 0 else 4)
    gO = m * k * 8
    pStep = align32(4 * n)
    pSH = align32(36 * n)
    qStep = align32(4 * m)
    npA = 3 if dd == 2 else 4
    nqA = NQA_D2 if dd == 2 else 5
    haloG = False
    pSE = pSH if haloG else pStep
    stB_full = align32(4 * rst * m) if kW else 0
    F16P = (dd == 2) and fp16
    f16s = F16P and (not kW) and (not haloG)
    pHB = align32(2 * n)
    planeXY = pHB if f16s else pSE
    out = dict(kW=kW, kAln=kAln, rst=rst, qa=qa, gO=gO, pStep=pStep, qStep=qStep,
               stB_full=stB_full, f16s=f16s, nqA=nqA, npA=npA, dd=dd, k=k, n=n, m=m)
    # 起始档 ci0（只有 f16s 才动；c6 = fp32 ⇒ ci0 = 0）
    ci0 = 0
    if f16s and k > 0 and n > 0:
        g0 = 8
        want = (n + k - 1) // k
        while g0 < 32 and (g0 + 1) * (g0 + 1) <= want:
            g0 += 1
        while g0 < 32:
            gg = g0 * g0
            cap = 9 * ((n + gg - 1) // gg)
            if cap * 2 <= PCAP:
                break
            g0 += 1
        while ci0 < 4 and GSC[ci0] > g0:
            ci0 += 1
    out['ci0'] = ci0
    if not ((dd == 2) and (k <= 64)):
        # DD==3 / k>64 兜底档（c6 不会走）
        C = 1024 if dd == 2 else 1000
        hB = 1280 + 320 * C
        a0 = hB + nqA * qStep + npA * pSE + stB_full
        if a0 + 32 > gO:
            return None
        out.update(G=32 if dd == 2 else 10, C=C, hInO1=False, qInO0=nqA,
                   stB=stB_full, kScal=False, a0=a0, a1=0, picked=True)
        return out
    for ci in range(ci0, 5):
        gs = GSC[ci]
        cp = (gs * gs + 7) & ~7
        hB = 1280 + 320 * cp
        plA = (2 * pHB + pSE) if f16s else (npA * pSE)
        hN = 1 if f16s else 2
        for hi in range(hN):
            hO1c = True if f16s else (hi == 1)
            sN = 2 if kW else 1
            for si in range(sN):
                stg = (si == 0)
                stBc = stB_full if (kW and stg) else 0
                qsMin = 0 if (kW and stg) else nqA
                for qs in range(nqA, qsMin - 1, -1):
                    a0 = qs * qStep + plA + (0 if hO1c else hB) + stBc
                    a1 = (hB if hO1c else 0) + (nqA - qs) * qStep
                    if a0 + 32 <= gO and a1 + 32 <= gO:
                        out.update(G=gs, C=cp, hInO1=hO1c, qInO0=qs, stB=stBc,
                                   kScal=(kW and not stg), a0=a0, a1=a1,
                                   picked=True, ci=ci, hi=hi, si=si)
                        return out
    return None


# =====================================================================================
# 2. 注入：真机规则检查器（只注入本脚本拼出的 TU）
# =====================================================================================
AUD_DECL = r'''
// ============ [v2122 audit] 真机硬规则检查器（注入；不写回任何包）============
//  规则出处：AGENTS.md §4-1（向量写 32 B 粒度 / 行跨步基址必须 32 B 对齐 => ACL 507035/507015）；
//           本仓 `RADIUS_ROWSCAL`/`RPAD` 探针（UB->GM DataCopyPad 基址 32 B 对齐）；
//           真机 `Gather` 的 srcOffset 是**字节域**且必须落在 UB 内（越界 => 507015）。
//  计数器（全部共享；40 线程竞态 => 只当"有没有/最大是多少"读，不当精确计数）：
//   0 向量 dst 基址非 32 B      1 向量 src 基址非 32 B
//   2 UB 越 196608（硬界）      3 UB 越 188928（本核预算）
//   4 最大 UB 触及字节          5 检查总次数
//   6 GM DataCopyPad 次数       7 GM 基址(相对 o0/o1)非 32 B
//   8 GM 尾部越 gO              9 GM 最大触及字节
//  10 Gather 次数              11 Gather dst 基址非 32 B
//  12 Gather 偏移表基址非 32 B  13 Gather 偏移表读出越 UB
//  14 Gather srcBaseAddr 非 esz 整除   15 GatherMask dst 取整尾界越 UB
//  16 Gather 偏移表最大触及字节        17 Gather 某 lane 偏移 % esz != 0
//  18 Gather 某 lane 源地址越 UB       19 Gather 表最大 lane 偏移值
//  20 UB 标量(Get/SetValue)越 188928   21 UB 标量最大触及字节
//  22 GM 守卫带被写（驱动侧统计）      23 GM 读段越界（不在 x/y/o0/o1 内）
//  24 DataCopy GM->UB 基址/长度非 32 B 倍数   25 DataCopy UB->GM 基址/长度非 32 B 倍数
//  26 UB->GM DataCopyPad blockCount>1（桩不实现多块，本仓应恒 0；非 0 即"审计盲区"告警）
template <typename T> struct LocalTensor;
static long long g_aud[27];
static long long g_aud_o0 = 0, g_aud_o1 = 0, g_aud_gO = 0;
static long long g_aud_x0 = 0, g_aud_xn = 0, g_aud_y0 = 0, g_aud_yn = 0;
static const char *g_aud_what[10];
static long long g_aud_w1[10], g_aud_w2[10];
static int g_aud_nw = 0;
static inline void AudHit(int slot, const char *what, long long v1, long long v2) {
    ++g_aud[slot];
    if (g_aud_nw < 10) { g_aud_what[g_aud_nw] = what; g_aud_w1[g_aud_nw] = v1; g_aud_w2[g_aud_nw] = v2; ++g_aud_nw; }
}
template <typename T>
static inline long long AudOff(const LocalTensor<T> &t) {
    return (long long)((const char *)(t.p) - (const char *)g_vec_ub);
}
// GM 侧越界：只判"完全落在某个已知 GM 缓冲内"，否则就是越界读（507015 最典型的 MTE2 形态）
static inline int AudGmIn(const void *gp, long long bytes) {
    const long long ad = (long long)(intptr_t)gp;
    if (ad >= g_aud_x0 && ad + bytes <= g_aud_x0 + g_aud_xn) { return 1; }
    if (ad >= g_aud_y0 && ad + bytes <= g_aud_y0 + g_aud_yn) { return 1; }
    if (ad >= g_aud_o0 && ad + bytes <= g_aud_o0 + g_aud_gO) { return 1; }
    if (ad >= g_aud_o1 && ad + bytes <= g_aud_o1 + g_aud_gO) { return 1; }
    return 0;
}
// UB 标量访问（GetValue/SetValue）：真机上是一条 scalar load/store，越界 = 507015
static inline void AudUbScalar(const char *op, long long off, long long bytes) {
    ++g_aud[5];
    if (off < 0 || off + bytes > 196608) { AudHit(2, op, off, bytes); }
    if (off + bytes > 188928) { AudHit(20, op, off, bytes); }
    if (off + bytes > g_aud[21]) { g_aud[21] = off + bytes; }
    if (off + bytes > g_aud[4]) { g_aud[4] = off + bytes; }
}
static inline void AudVec(const char *op, long long off, long long bytes, int isSrc) {
    ++g_aud[5];
    if (off & 31) { AudHit(isSrc ? 1 : 0, op, off, bytes); }
    if (off < 0 || off + bytes > 196608) { AudHit(2, op, off, bytes); }
    if (off + bytes > 188928) { AudHit(3, op, off, bytes); }
    if (off + bytes > g_aud[4]) { g_aud[4] = off + bytes; }
}
static inline void AudPadGm(const void *gp, long long blockLen, long long blockCount,
                            long long srcStride, long long dstStride) {
    ++g_aud[6];
    const long long bc = (blockCount <= 1) ? 1 : blockCount;
    const long long span = (bc - 1) * (blockLen + dstStride * 32) + blockLen;
    if (bc > 1) { AudHit(26, "PadGm/multiblock", bc, blockLen); }
    const long long ad = (long long)(intptr_t)gp;
    long long rel = -1;
    if (ad >= g_aud_o0 && ad < g_aud_o0 + g_aud_gO) { rel = ad - g_aud_o0; }
    else if (ad >= g_aud_o1 && ad < g_aud_o1 + g_aud_gO) { rel = ad - g_aud_o1; }
    if (rel < 0) { return; }
    if (rel & 31) { AudHit(7, "PadGm", rel, span); }
    if (rel + span > g_aud_gO) { AudHit(8, "PadGm", rel, span); }
    if (rel + span > g_aud[9]) { g_aud[9] = rel + span; }
    (void)srcStride;
}
// DataCopy（非 Pad 版）真机规则：**长度**必须 32 B 整数倍；
//   GM 基址 32 B 对齐**不是**必须的（正对照 c4-k64 上 448 次 16 B 对齐的 MTE2 读仍判题 8/8 Pass ⇒ 已证）
static inline void AudDcAln(int slot, const char *op, const void *gp, long long bytes) {
    const long long ad = (long long)(intptr_t)gp;
    if (slot == 25) {   // UB->GM：写端基址也必须在 32 B 边界（否则首 32 B 粒会踩邻居）
        if ((ad & 31) != 0 || (bytes & 31) != 0) { AudHit(slot, op, ad, bytes); }
        return;
    }
    if ((bytes & 31) != 0) { AudHit(slot, op, ad, bytes); }
}
static inline void AudGather(long long dstoff, long long srcoff, long long taboff,
                             unsigned base, unsigned count, long long esz,
                             const unsigned *tab) {
    ++g_aud[10];
    if (dstoff & 31) { AudHit(11, "Gather/dst", dstoff, (long long)count * esz); }
    if (taboff & 31) { AudHit(12, "Gather/tab", taboff, (long long)count * 4); }
    if (taboff < 0 || taboff + (long long)count * 4 > 188928) {
        AudHit(13, "Gather/tabovf", taboff, (long long)count * 4);
    }
    if ((long long)taboff + (long long)count * 4 > g_aud[16]) {
        g_aud[16] = (long long)taboff + (long long)count * 4;
    }
    if (esz > 0 && (long long)base % esz) { AudHit(14, "Gather/base", (long long)base, esz); }
    for (unsigned i = 0; i < count; ++i) {
        const long long o = (long long)base + (long long)tab[i];
        if (o > g_aud[19]) { g_aud[19] = o; }
        if (esz > 0 && (o % esz)) { AudHit(17, "Gather/lane", o, esz); break; }
        if (srcoff < 0 || srcoff + o + esz > 188928) { AudHit(18, "Gather/srcovf", srcoff + o, esz); break; }
    }
}
'''

INJECTIONS = [
    # ---- 逐元素算术 / 搬移：dst+src 双查 ----
    ('inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) { ++g_n_vec;',
     '\n    { AudVec("Duplicate", AudOff(dst), (long long)count * (long long)sizeof(T), 0); }'),
    ('inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;',
     '\n    { AudVec("Adds", AudOff(dst), (long long)count * (long long)sizeof(T), 0);'
     ' AudVec("Adds", AudOff(src), (long long)count * (long long)sizeof(T), 1); }'),
    ('inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;',
     '\n    { AudVec("Muls", AudOff(dst), (long long)count * (long long)sizeof(T), 0);'
     ' AudVec("Muls", AudOff(src), (long long)count * (long long)sizeof(T), 1); }'),
    ('inline void Maxs(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;',
     '\n    { AudVec("Maxs", AudOff(dst), (long long)count * (long long)sizeof(T), 0);'
     ' AudVec("Maxs", AudOff(src), (long long)count * (long long)sizeof(T), 1); }'),
    ('inline void Mins(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) { ++g_n_vec;',
     '\n    { AudVec("Mins", AudOff(dst), (long long)count * (long long)sizeof(T), 0);'
     ' AudVec("Mins", AudOff(src), (long long)count * (long long)sizeof(T), 1); }'),
    ('inline void Add(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;',
     '\n    { AudVec("Add", AudOff(dst), (long long)count * (long long)sizeof(T), 0);'
     ' AudVec("Add/a", AudOff(a), (long long)count * (long long)sizeof(T), 1);'
     ' AudVec("Add/b", AudOff(b), (long long)count * (long long)sizeof(T), 1); }'),
    ('inline void Sub(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;',
     '\n    { AudVec("Sub", AudOff(dst), (long long)count * (long long)sizeof(T), 0);'
     ' AudVec("Sub/a", AudOff(a), (long long)count * (long long)sizeof(T), 1);'
     ' AudVec("Sub/b", AudOff(b), (long long)count * (long long)sizeof(T), 1); }'),
    ('inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;',
     '\n    { AudVec("Mul", AudOff(dst), (long long)count * (long long)sizeof(T), 0);'
     ' AudVec("Mul/a", AudOff(a), (long long)count * (long long)sizeof(T), 1);'
     ' AudVec("Mul/b", AudOff(b), (long long)count * (long long)sizeof(T), 1); }'),
    # ---- Cast 三向 ----
    ('inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) {',
     '\n    { AudVec("CastH2F", AudOff(dst), (long long)count * 4, 0);'
     ' AudVec("CastH2F/s", AudOff(src), (long long)count * 2, 1); }'),
    ('inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {',
     '\n    { AudVec("CastF2H", AudOff(dst), (long long)count * 2, 0);'
     ' AudVec("CastF2H/s", AudOff(src), (long long)count * 4, 1); }'),
    # ---- Gather（逐 lane 查偏移/越界）----
    #   注意 `patched_shim` 的语义是"把 ins 追加在 anchor 之后" ⇒ anchor 必须是**完整的一整行**
    #   （之前用行首片段当 anchor，is 被插进注释行中间 / 插进循环体里，两版都炸过）
    ('    ++g_n_gath;   // 不并进 g_n_vec：`vec` 的口径从第 137 炮起就没算 Gather，别改口径',
     '\n    { AudGather(AudOff(dst), AudOff(src), AudOff(srcOffset), srcBaseAddr, count,'
     ' (long long)sizeof(T), (const unsigned *)srcOffset.p); }'),
    # ---- GatherMask（真机按 32 B 粒度落盘）----
    ('    (void)srcMode; ++g_n_vec; ++g_n_gmsk;',
     '\n    { AudVec("GatherMask/d", AudOff(dst), ((((long long)calCount * (long long)sizeof(T)) + 31) & ~31LL), 0);'
     ' AudVec("GatherMask/s", AudOff(src), (long long)calCount * (long long)sizeof(T), 1);'
     ' AudVec("GatherMask/m", AudOff(mask), ((((long long)calCount + 31) >> 5) * 4), 1);'
     ' if ((((long long)AudOff(dst) + ((((long long)calCount * (long long)sizeof(T)) + 31) & ~31LL))) > 188928)'
     ' { AudHit(15, "GatherMask/end", AudOff(dst), calCount); } }'),
    # ---- UB 标量访问（真机一条 scalar load/store；越界 = 507015）----
    #   anchor 只取到 `{` 之后的第一个语句结束（append 语义会把行尾的 `return p[i]; }` 接回来）
    ('    T GetValue(uint32_t i) const { ++g_n_get;',
     ' AudUbScalar("GetValue", AudOff(*this) + (long long)i * (long long)sizeof(T),'
     ' (long long)sizeof(T));'),
    ('    void SetValue(uint32_t i, T v) { ++g_n_set;',
     ' AudUbScalar("SetValue", AudOff(*this) + (long long)i * (long long)sizeof(T),'
     ' (long long)sizeof(T));'),
    # ---- 搬运 ----
    ('inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {',
     '\n    { AudVec("DataCopyG2U", AudOff(dst), (long long)count * (long long)sizeof(T), 0);'
     ' AudDcAln(24, "DataCopyG2U", (const void *)src.p, (long long)count * (long long)sizeof(T));'
     ' if (!AudGmIn((const void *)src.p, (long long)count * (long long)sizeof(T)))'
     ' { AudHit(23, "DataCopy/rd", (long long)(intptr_t)src.p, (long long)count * (long long)sizeof(T)); } }'),
    ('inline void DataCopy(GlobalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {',
     '\n    { AudVec("DataCopyU2G", AudOff(src), (long long)count * (long long)sizeof(T), 1);'
     ' AudDcAln(25, "DataCopyU2G", (const void *)dst.p, (long long)count * (long long)sizeof(T)); }'),
    ('inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {',
     '\n    { AudVec("PadGm/src", AudOff(src), (((long long)p.blockLen + 31) & ~31LL), 1);'
     ' AudPadGm((const void *)dst.p, (long long)p.blockLen, (long long)p.blockCount,'
     ' (long long)p.srcStride, (long long)p.dstStride); }'),
    ('    (void)pp;',
     '\n    { const long long _bc = (long long)p.blockCount;'
     ' const long long _bl = (long long)p.blockLen;'
     ' const long long _g = (long long)p.dstStride * 32;'
     ' const long long _end = (_bc <= 1) ? _bl : ((_bc - 1) * (_bl + _g) + _bl);'
     ' AudVec("PadG2U/dst", AudOff(dst), ((_end + 31) & ~31LL), 0);'
     ' const long long _rs = (long long)p.srcStride;'
     ' const long long _rend = (_bc <= 1) ? _bl : ((_bc - 1) * (_bl + _rs) + _bl);'
     ' if (!AudGmIn((const void *)src.p, _rend))'
     ' { AudHit(23, "PadG2U/rd", (long long)(intptr_t)src.p, _rend); } }'),
]


def patched_shim():
    with io.open(os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h'), encoding='utf-8') as f:
        shim = f.read()
    for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
        shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    anchor = 'template <typename T>\nstruct LocalTensor {'
    if shim.count(anchor) != 1:
        raise SystemExit('LocalTensor 锚点命中 %d 次' % shim.count(anchor))
    shim = shim.replace(anchor, AUD_DECL + '\n' + anchor)
    for a, ins in INJECTIONS:
        if shim.count(a) != 1:
            raise SystemExit('注入锚点命中 %d 次（要求 1）：%r' % (shim.count(a), a[:70]))
        shim = shim.replace(a, a + ins)
    return shim + ch.SORT_STUB


DRV_AUD = r'''
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <thread>
#include <mutex>
#include <condition_variable>
#include <atomic>
#include <chrono>
#include <vector>

static std::atomic<int> g_stage[40];
struct HostBar {
    std::mutex mu; std::condition_variable cv; int n; int cnt; int gen;
    explicit HostBar(int nn) : n(nn), cnt(0), gen(0) {}
    int genNow() { std::unique_lock<std::mutex> lk(mu); return gen; }
    void wait() {
        std::unique_lock<std::mutex> lk(mu);
        const int g = gen;
        ++cnt;
        if (cnt == n) { cnt = 0; ++gen; cv.notify_all(); return; }
        if (!cv.wait_for(lk, std::chrono::seconds(8), [&] { return g != gen; })) {
            std::fprintf(stderr, "DEADLOCK@bar stage=");
            for (int i = 0; i < 40; ++i) { std::fprintf(stderr, "%d,", g_stage[i].load()); }
            std::fprintf(stderr, "\n"); std::fflush(stderr); std::_Exit(8);
        }
    }
};
static HostBar g_bar(40);
struct HostSync40 { void operator()() const { g_bar.wait(); } };

static uint64_t g_seed = 1;
static inline uint32_t NextU() {
    g_seed = g_seed * 6364136223846793005ULL + 1442695040888963407ULL;
    return (uint32_t)(g_seed >> 33);
}
static inline float NextF(float lo, float hi) {
    const float u = (float)(int32_t)(NextU() & 16777215u) / 16777216.0f;
    return lo + (hi - lo) * u;
}
static uint16_t F2H(float f) {
    uint32_t u; std::memcpy(&u, &f, 4);
    const uint32_t s = (u >> 16) & 0x8000u;
    const int32_t e = (int32_t)((u >> 23) & 255u) - 127 + 15;
    const uint32_t mn = u & 0x7FFFFFu;
    if (e <= 0) { return (uint16_t)s; }
    if (e >= 31) { return (uint16_t)(s | 0x7C00u); }
    return (uint16_t)(s | ((uint32_t)e << 10) | (mn >> 13));
}

int main(int argc, char **argv) {
    // usage: exe n m d k r fp16
    const int64_t n = std::atoll(argv[1]);
    const int64_t m = std::atoll(argv[2]);
    const int dd = std::atoi(argv[3]);
    const int64_t k = std::atoll(argv[4]);
    const float rr = (float)std::atof(argv[5]);
    const int fp16 = std::atoi(argv[6]);
    g_seed = 20261201ULL + (uint64_t)(n * 131 + m * 7 + k * 3);
    std::vector<float> fx((size_t)(n * dd)), fy((size_t)(m * dd));
    for (int64_t i = 0; i < n * dd; ++i) { fx[(size_t)i] = NextF(-1.0f, 1.0f); }
    for (int64_t i = 0; i < m * dd; ++i) { fy[(size_t)i] = NextF(-1.0f, 1.0f); }
    std::vector<unsigned char> xb((size_t)(n * dd * (fp16 ? 2 : 4)));
    std::vector<unsigned char> yb((size_t)(m * dd * (fp16 ? 2 : 4)));
    for (size_t t = 0; t < (size_t)(n * dd); ++t) {
        if (fp16) { const uint16_t h = F2H(fx[t]); std::memcpy(&xb[t * 2], &h, 2); }
        else { std::memcpy(&xb[t * 4], &fx[t], 4); }
    }
    for (size_t t = 0; t < (size_t)(m * dd); ++t) {
        if (fp16) { const uint16_t h = F2H(fy[t]); std::memcpy(&yb[t * 2], &h, 2); }
        else { std::memcpy(&yb[t * 4], &fy[t], 4); }
    }
    std::vector<int64_t> segbuf(4, 0);
    // 守卫带：out 前后各 128 个 int64 填魔数 ⇒ 任何越出 [o0, o1+m*k) 的标量/向量写都能被抓到。
    //   （507015 要求地址**落在分配之外**；分配内的 o0/o1 互相踏踩不会报错，故只守两端。）
    const int64_t eN = m * k;
    std::vector<int64_t> out((size_t)(2 * eN + 512), (int64_t)0x5A5A5A5A5A5A5A5ALL);
    int64_t *base = (int64_t *)((((uintptr_t)out.data()) + 63u) & ~(uintptr_t)63u);
    int64_t *o0p = base + 128;
    const int64_t *gpre = o0p - 128;
    const int64_t *gpost = o0p + 2 * eN;

    RadiusCoreArgs a;
    a.m = m; a.k = k; a.by = 1; a.bx = 1; a.n = n; a.q0 = 0; a.q1 = m;
    a.r2 = rr * rr; a.r = rr; a.ignSame = false;
    a.x = xb.data(); a.y = yb.data(); a.px = segbuf.data(); a.py = segbuf.data();
    a.seg = false; a.probe = false; a.bhead = false;
    a.o0 = o0p; a.o1 = o0p + (size_t)(m * k);
    a.qblk = 0; a.n0 = 0; a.head = 0; a.bn = 40; a.bid = 0;

    g_aud_o0 = (long long)(intptr_t)a.o0;
    g_aud_o1 = (long long)(intptr_t)a.o1;
    g_aud_gO = (long long)(m * k * 8);
    g_aud_x0 = (long long)(intptr_t)xb.data();
    g_aud_xn = (long long)xb.size();
    g_aud_y0 = (long long)(intptr_t)yb.data();
    g_aud_yn = (long long)yb.size();

    std::vector<int> okv(40, 0);
    std::vector<int64_t> nqv(40, 0);
    std::vector<long long> pbv2(40 * 8, 0);
    {
        std::vector<std::thread> th;
        th.reserve(40);
        for (int t = 0; t < 40; ++t) {
            th.emplace_back([&, t] {
                RadiusCoreArgs a2 = a;
                a2.bn = 40; a2.bid = (int64_t)t;
                a2.q0 = m * t / 40; a2.q1 = m * (t + 1) / 40;
                nqv[t] = a2.q1 - a2.q0;
                g_stage[t].store(0);
                bool ok = false;
                if (dd == 2) {
                    if (fp16) { ok = RadiusGlobalCSR<2, true>(a2, HostSync40{}); }
                    else { ok = RadiusGlobalCSR<2, false>(a2, HostSync40{}); }
                } else {
                    if (fp16) { ok = RadiusGlobalCSR<3, true>(a2, HostSync40{}); }
                    else { ok = RadiusGlobalCSR<3, false>(a2, HostSync40{}); }
                }
                okv[t] = ok ? 1 : 0;
                for (int i = 0; i < 8; ++i) { pbv2[t * 8 + i] = g_pb2[i]; }
                g_stage[t].store(ok ? 1 : 2);
            });
        }
        for (auto &x : th) { x.join(); }
    }
    int okc = 0; long long nqs = 0;
    for (int t = 0; t < 40; ++t) { okc += okv[t]; nqs += (long long)nqv[t]; }
    long long aln = 0, alnrem = 0;
    for (int t = 0; t < 40; ++t) { aln += pbv2[t * 8 + 4]; alnrem += pbv2[t * 8 + 5]; }
    long long gd = 0;
    for (int i = 0; i < 128; ++i) {
        if (gpre[i] != (int64_t)0x5A5A5A5A5A5A5A5ALL) { ++gd; }
        if (gpost[i] != (int64_t)0x5A5A5A5A5A5A5A5ALL) { ++gd; }
    }
    g_aud[22] = gd;
    std::printf("AUD ok=%d nqsum=%lld aln=%lld alnrem=%lld", okc, nqs, aln, alnrem);
    for (int i = 0; i < 27; ++i) { std::printf(" %lld", g_aud[i]); }
    std::printf("\nNOTE");
    for (int i = 0; i < g_aud_nw; ++i) {
        std::printf(" [%s,%lld,%lld]", g_aud_what[i], g_aud_w1[i], g_aud_w2[i]);
    }
    std::printf("\n");
    return 0;
}
'''


def compile_aud():
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// auto-gen v2122_c6_audit (read-only audit of %s)' % PKG,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        patched_shim(),
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        '#define RADIUS_PROBE 1',
        core, DRV_AUD,
    ]
    tu = os.path.join(OUTD, '_tu_aud.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_aud.exe')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        log = (p.stdout or '') + (p.stderr or '')
        with io.open(os.path.join(OUTD, '_cc.log'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(log)
        errs = [ln for ln in log.split('\n') if ' error: ' in ln]
        sys.stderr.write('--- 前 12 条 error ---\n' + '\n'.join(errs[:12]) + '\n')
        raise SystemExit('Compile failed')
    print('  Compile OK: %s' % os.path.basename(exe))
    return exe


AUD_NAMES = ['ub_ovf', 'ub_bud', 'maxub', 'tot',
             'pad', 'padaln', 'padovf', 'padmax',
             'gath', 'gdst', 'gtab', 'gtabovf',
             'gbase', 'gmask', 'gtabmax', 'glane',
             'gsrcovf', 'gmaxoff',
             'aln_dst', 'aln_src']


def run_case(exe, n, m, d, k, r, f16):
    p = subprocess.run([exe, str(n), str(m), str(d), str(k), '%.6f' % r, str(f16)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900)
    txt = (p.stdout or '') + '\n' + (p.stderr or '')
    if p.returncode != 0:
        return None, txt
    ma = re.search(r'AUD ok=(\d+) nqsum=(\d+) aln=(\d+) alnrem=(\d+)((?: -?\d+){27})', txt)
    if not ma:
        return None, txt
    nums = [int(x) for x in ma.group(5).split()]
    rec = dict(ok=int(ma.group(1)), nqsum=int(ma.group(2)),
               aln=int(ma.group(3)), alnrem=int(ma.group(4)))
    # g_aud 下标 -> 名字
    rec['ub_ovf'] = nums[2]
    rec['ub_bud'] = nums[3]
    rec['maxub'] = nums[4]
    rec['tot'] = nums[5]
    rec['pad'] = nums[6]
    rec['padaln'] = nums[7]
    rec['padovf'] = nums[8]
    rec['padmax'] = nums[9]
    rec['gath'] = nums[10]
    rec['gdst'] = nums[11]
    rec['gtab'] = nums[12]
    rec['gtabovf'] = nums[13]
    rec['gbase'] = nums[14]
    rec['gmask'] = nums[15]
    rec['gtabmax'] = nums[16]
    rec['glane'] = nums[17]
    rec['gsrcovf'] = nums[18]
    rec['gmaxoff'] = nums[19]
    rec['aln_dst'] = nums[0]
    rec['aln_src'] = nums[1]
    rec['ubscal'] = nums[20]
    rec['ubscalmax'] = nums[21]
    rec['guard'] = nums[22]
    rec['gmrd'] = nums[23]
    rec['dcrd'] = nums[24]
    rec['dcwr'] = nums[25]
    rec['padmulti'] = nums[26]
    mn = re.search(r'\nNOTE(.*)', txt)
    rec['note'] = (mn.group(1).strip() if mn else '')[:300]
    return rec, txt


# (name, n, m, k, fp16, 备注)
CASES = [
    # ---- 正对照：判题 8/8 Pass 的已证形（任何计数在这里非零 => 本仓常态，不是 c6 病因）----
    ('c4-k64-f32', 20480, 4096, 64, 0, 'POSITIVE CONTROL 判题 8/8 Pass'),
    ('c5-d2-k64',  61440, 5120, 64, 0, '也进 CSR 的大形'),
    # ---- c6 形：k 网格（AGENTS 0.3：D=2 / fp32 / !seg / k<64 / n<8192）----
    ('c6-k1',   8192, 131072, 1, 0, 'kW rst=8  gO=1MiB'),
    ('c6-k2',   8192, 65536,  2, 0, 'kW rst=8'),
    ('c6-k3',   8192, 65536,  3, 0, 'kW rst=8  qa=4'),
    ('c6-k3-m53', 8192, 53248, 3, 0, 'kW rst=8  kScal 交界'),
    ('c6-k4',   8192, 65536,  4, 0, 'kAln=0 qa=1 rst=8  <-- 只此档 qa=1'),
    ('c6-k5',   8192, 65536,  5, 0, 'kW rst=8  qa=4'),
    ('c6-k7',   8192, 65536,  7, 0, 'kW rst=8  qa=4'),
    ('c6-k8',   8192, 65536,  8, 0, '!kW  rst=8'),
    ('c6-k9',   8192, 65536,  9, 0, 'kW rst=16 qa=4'),
    ('c6-k15',  8192, 65536, 15, 0, 'kW rst=16'),
    ('c6-k16',  8192, 65536, 16, 0, '!kW rst=16'),
    ('c6-k31',  8192, 65536, 31, 0, 'kW rst=32'),
    ('c6-k32',  8192, 65536, 32, 0, '!kW rst=32'),
    ('c6-k48',  8192, 65536, 48, 0, '!kW rst=48'),
    ('c6-k63',  8192, 65536, 63, 0, 'kW rst=64'),
    # ---- [v2122 补盲] 查询面拆分 qInO0 ∈ {0,1,2,3}：本地/真机此前从未执行过 qInO0<4 的档 ----
    ('c6-q1',    256,  1024,  5, 0, 'qInO0=1 只有 1 个查询面在 o0'),
    ('c6-q3',    256,  1536,  6, 0, 'qInO0=3 三个查询面在 o0'),
    ('c6-q2',   8192, 65536,  6, 0, 'qInO0=2'),
    ('c6-q3b',  8192, 163840, 6, 0, 'qInO0=3 + m 上界 163840'),
    ('c6-q0',   8192, 65536,  5, 0, 'qInO0=0 四个查询面全在 o1'),
    ('c6-k7b',  2048,  4096,  7, 0, '小 gO 档 staged'),
    ('c6-k6ks', 1024,  2048,  6, 0, 'kScal + qInO0=4'),
    # ---- n 网格（k=3，m 给足）----
    ('c6-n256',  256, 65536, 3, 0, 'npt=6  最窄'),
    ('c6-n257',  257, 65536, 3, 0, 'npt 非 8 倍数'),
    ('c6-n512',  512, 65536, 3, 0, ''),
    ('c6-n1024', 1024, 65536, 3, 0, ''),
    ('c6-n2048', 2048, 65536, 3, 0, ''),
    ('c6-n4096', 4096, 65536, 3, 0, ''),
    ('c6-n6000', 6000, 65536, 3, 0, ''),
    ('c6-n8191', 8191, 65536, 3, 0, 'n 上界-1'),
    # ---- m 网格（k=3, n=6000）----
    ('c6-m512',   6000, 512,   3, 0, 'kW 门 m>=1024 => 回退'),
    ('c6-m1024',  6000, 1024,  3, 0, ''),
    ('c6-m1025',  6000, 1025,  3, 0, ''),
    ('c6-m2047',  6000, 2047,  3, 0, ''),
    ('c6-m4096',  6000, 4096,  3, 0, ''),
    ('c6-m10000', 6000, 10000, 3, 0, ''),
    ('c6-m163840', 8192, 163840, 3, 0, 'm 上界'),
]


def fmt_layout(L):
    if L is None:
        return 'FALLBACK'
    return ('G=%2d C=%4d hO1=%d qInO0=%d kScal=%d stB=%dKiB a0=%dKiB a1=%dKiB gO=%dKiB rst=%d qa=%d'
            % (L['G'], L['C'], 1 if L['hInO1'] else 0, L['qInO0'], 1 if L['kScal'] else 0,
               L['stB'] // 1024, L['a0'] // 1024, L['a1'] // 1024, L['gO'] // 1024,
               L['rst'], L['qa']))


def main():
    quick = '--quick' in sys.argv
    print('=== [v2122] c6 / ACL 507015 审计台（只读审计 %s）===' % PKG)
    exe = compile_aud()

    cases = CASES
    if quick:
        keep = ('c4-k64-f32', 'c6-k1', 'c6-k3', 'c6-k4', 'c6-k8', 'c6-k9', 'c6-k63', 'c6-n256', 'c6-n8191')
        cases = [c for c in CASES if c[0] in keep]

    rows = []
    skipped = []
    print('\n=== 布局模型（L3853-3931 逐字重写）+ 真机规则检查 ===')
    for (name, n, m, k, f16, note) in cases:
        L = layout_model(n, m, k, bool(f16))
        if L is None:
            print('  %-12s n=%-6d m=%-6d k=%-2d  %-100s  模型=回退（跳过执行）' % (name, n, m, k, note))
            skipped.append((name, note))
            continue
        r = 0.126
        rec, txt = run_case(exe, n, m, 2, k, r, f16)
        if rec is None:
            print('  %-12s n=%-6d m=%-6d k=%-2d  EXEC FAIL\n%s' % (name, n, m, k, txt[:600]))
            skipped.append((name, 'exec-fail'))
            continue
        rec['name'] = name
        rec['L'] = L
        rows.append(rec)
        print('  %-12s n=%-6d m=%-6d k=%-2d ok=%2d/40 | %s' % (name, n, m, k, rec['ok'], fmt_layout(L)))
        print('      UB[ovf=%d bud=%d max=%d scal=%d scalmax=%d] GM[pad=%d aln=%d ovf=%d max=%d/%d rd=%d guard=%d '
              'dcrd=%d dcwr=%d multi=%d] '
              'Gather[n=%d dst=%d tab=%d tabovf=%d base=%d lane=%d srcovf=%d maxoff=%d] '
              'GMask[%d] VerAln[d=%d s=%d] RPAD[n=%d rem=%d]'
              % (rec['ub_ovf'], rec['ub_bud'], rec['maxub'], rec['ubscal'], rec['ubscalmax'],
                 rec['pad'], rec['padaln'], rec['padovf'], rec['padmax'], L['gO'], rec['gmrd'], rec['guard'],
                 rec['dcrd'], rec['dcwr'], rec['padmulti'],
                 rec['gath'], rec['gdst'], rec['gtab'], rec['gtabovf'], rec['gbase'],
                 rec['glane'], rec['gsrcovf'], rec['gmaxoff'],
                 rec['gmask'], rec['aln_dst'], rec['aln_src'], rec['aln'], rec['alnrem']))
        if rec['note']:
            print('      NOTE %s' % rec['note'])

    # ---- 判定：正对照为 0 而 c6 形非 0 的计数 = 候选根因 ----
    print('\n=== 归因（正对照 vs c6 形）===')
    ctrl = [r for r in rows if r['name'].startswith(('c4-', 'c5-'))]
    c6 = [r for r in rows if r['name'].startswith('c6-')]
    keys = ['ub_ovf', 'ub_bud', 'ubscal', 'aln_dst', 'aln_src', 'padaln', 'padovf',
            'gmrd', 'guard', 'dcrd', 'dcwr', 'padmulti',
            'gdst', 'gtab', 'gtabovf', 'gbase', 'glane', 'gsrcovf', 'gmask']
    verdict = []
    for kk in keys:
        cv = max([r[kk] for r in ctrl], default=0)
        c6v = max([r[kk] for r in c6], default=0)
        if c6v == 0:
            continue
        tag = '[c6 专属]' if cv == 0 else '[常态]'
        verdict.append((kk, cv, c6v, tag))
        print('  %-10s 正对照 max=%-6d  c6 形 max=%-6d  %s' % (kk, cv, c6v, tag))
    if not verdict:
        print('  无违规计数（所有检查项在 c6 形上都是 0）')
    print('\n  模型判定的 c6 档位：')
    for r in c6:
        L = r['L']
        print('    %-12s %s' % (r['name'], fmt_layout(L)))
    if skipped:
        print('\n  跳过（模型回退 / 执行失败）：%s' % ', '.join(n for n, _ in skipped))
    print('\nRESULT: %s' % ('AUDIT DONE' if rows else 'NO CASE RAN'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
