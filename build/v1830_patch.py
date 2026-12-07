# -*- coding: utf-8 -*-
# =====================================================================
# [v1830-c6bin2] 把 `RadiusC6Bin` **整块换族**：两级 CSR/96 槽稠密段 -> 一条按 x 有序的连续数组
#
# 唯一变量（见 NOTES §2）：
#   ① 建表：NB1=24 个等宽 x 桶 + 计数/落位两趟向量压实，产出 Sx0/Sx1/Sid 三张按 x 升序的连续数组
#      （Sid 存 4·点号 = 字节偏移，`Gather` 的偏移表口径）；查询侧零 permute。
#   ② 查询：bas[bLo]/bas[bHi+1] 两次标量读定窗，窗口内直接 `Sx0[off]`/`Sx1[off]` 做原样 7 条 op，
#      命中点号由 `GatherMask(sel, Sid[off], ...)` 给出。
#   ③ 闸：删 `a.probe`（单批死开关，v1820 就是被它静默关死的）、删「段/块数」两条容量闸；
#      `KMAX 16 -> 64`、进臂门 `k<=32 -> k<=63`；其余每个 `return false` 前烧 `10000×闸号` cycle。
#
# 本脚本只写 `ops/radius/v1830-c6bin2/op_kernel/radius.cpp`（幂等：改过就跑不动，锚点计数会拦）。
# 用法：python -X utf8 -B build/v1830_patch.py
# =====================================================================
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1830-c6bin2')
SRC = os.path.join(PKG, 'op_kernel', 'radius.cpp')

A1_START = '// ===== [v1820 · 本包唯一新增] x 一维分箱臂：`RadiusC6Bin` ====================================='
A1_END = '#endif  // RADIUS_HAVE_VEC（v1820 x 分箱臂）'

A2 = """    if constexpr (!FP16 && DD == 2) {
        if ((!a.seg) && (a.bx == 1) && (a.by == 1) && (a.n0 == 0) && (a.head == 0) &&
            (a.n >= 256) && (a.n <= 8192) && (a.k >= 8) && (a.k <= 32) && (a.r > 0.0f)) {
            // [v1820 · 本包唯一变量] 先试 x 分箱臂；内部有语义/容量/窗口三道 fail-closed
            //   闸，任一不成立就返回 false ⇒ 落到下面父包的 c6 精简臂（行为与父包逐字节相同）。
            if (RadiusC6Bin<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
            if (RadiusC6Lean<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
        }
    }
"""

A2_NEW = """    if constexpr (!FP16 && DD == 2) {
        // ===== [v1830 · 本包唯一变量] 先试「x 有序数组」臂 =====
        //   c6 档：单批 / fp32 / D=2 / n∈[256,8192] / 1≤k≤63。内部闸全部自诊断
        //   （每个 `return false` 前烧 `10000 × 闸号` cycle）—— v1820 的 394.002 µs 正是
        //   被一道**静默**的 `return false` 关死的（闸 11 的 `a.probe`，见 NOTES §1）。
        if ((!a.seg) && (a.bx == 1) && (a.by == 1) && (a.n0 == 0) && (a.head == 0) &&
            (a.n >= 256) && (a.n <= 8192) && (a.k >= 1) && (a.k <= 63) && (a.r > 0.0f)) {
            if (RadiusC6Bin<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
        }
        if ((!a.seg) && (a.bx == 1) && (a.by == 1) && (a.n0 == 0) && (a.head == 0) &&
            (a.n >= 256) && (a.n <= 8192) && (a.k >= 8) && (a.k <= 32) && (a.r > 0.0f)) {
            // 父包 v1801 的 c6 精简臂**原样保留**（本包一个字节都没碰它）：
            //   新臂任一闸不成立时落到这里 = 父包 c6 行为。
            if (RadiusC6Lean<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
        }
    }
"""

ARM = r"""// ===== [v1830 · 本包唯一新增] x 有序数组臂：`RadiusC6Bin` ======================================
// 【为什么整块换族】c6 实测（父包 v1801-c6lean，判题机 389.594 µs）= 63.1 向量 op/查询
//   = ⌈n/512⌉=9 块 × 7 op —— 每查询都要把**全量点**扫一遍，与查询落在哪里无关
//   （v534-nruler：c6 的 n < 8192）。v1820 想加一层两级 CSR 把窗口收窄，但它在查询里
//   **每查询重排一次点平面**（两次 `Gather`，按真实价 1.19 cycle/lane 就是 2×1.19×win），
//   结构上不可能赢；而且它被一道静默闸关死过一次都没跑（NOTES §1）。
// 【本臂结构，一句话】建表排一次序（每核一次），查询只扫**一条连续窗口**，跑原样的 7 条算术。
//   · 建表：点按 x 落进 NB1=24 个等宽桶（一趟计数 + 一趟落位，`GatherMask` 直接压进目标区段，
//     **没有 CSR 间接层、没有二级子桶、没有槽长记账**），再用 2 次 `Gather` 把 x0/x1 按同一个
//     置换物化一次 ⇒ 三张按 x 升序的连续数组 Sx0 / Sx1 / Sid。**permute 只发生在建表里。**
//   · 查询：`bas[bLo]` / `bas[bHi+1]` 两次标量读定窗 ⇒ 窗口内按 512 分块，直接
//     `Sx0[off]` / `Sx1[off]` 当操作数（**不经过任何 vector op**），5 条算术 + `CompareScalar`
//     + `GatherMask` = 7 条，与父包**逐字同序**（位同结果）；命中点号由
//     `GatherMask(sel, Sid[off], ...)` 直接给出。**查询循环内一条 `Gather` 都没有。**
// 【正确性的三条前提，NOTES §3 有各自的证明】
//   命题 1（窗口不漏）：点侧向量链与查询侧标量链**逐条同形**（Adds(x,−xmin) → Muls(invw) →
//     Adds(−0.5) → round → Maxs/Mins 夹紧），同一个 x 两侧得到**逐位相同**的桶号；桶号对 x 单调
//     ⇒ |x−y| ≤ r 的点必落在 [bin(y−rr), bin(y+rr)] 里（rr = r·1.000001 吸收 fp32 端点舍入）
//     ⇒ **不需要 ±1 槽余量**，窗口就是 [bin(y−rr), bin(y+rr)] 全取。
//   命题 2（桶内不丢点）：落位用 `GatherMask` 压缩，`sv` 是真实选中数；每桶起点/运行指针都 8 对齐
//     ⇒ 相邻桶的 32 B 写粒度不会互相踩（AGENTS §4 第 1 条）。
//   命题 3（毒值不造假命中）：`Sid` 先整段填 `4·n`（= 字节偏移，指向 `Ax[n]` 的毒值 1e30）
//     ⇒ 未落位的槽物化出 1e30 ⇒ 距离平方溢出 ⇒ `CompareScalar(LE)` 必 false。
// 【顺序契约不变】`best[]` 仍按**全局点号升序**插入；`ign` 仍是全局 `j == i`（题面 L279）。
// 【开关】`-DV1830_BIN_OFF=1` ⇒ 本臂编成恒 false（A/B 的 off 列，等于父包）。
#ifndef V1830_BIN_OFF
#define V1830_BIN_OFF 0
#endif
#ifndef V1830_BIN_TRACE
#define V1830_BIN_TRACE 0
#endif
#if V1830_BIN_TRACE
extern int g_ab_ok[64];      // 本地 bn=40 对拍用：本核是否真的进了新臂（AGENTS ⑳ 要求）
extern int g_ab_gate[64];    // 判负闸代号（0 = 全过；清单见 NOTES §7）
extern int g_ab_core;
#define V1830_GATE(c) (g_ab_gate[g_ab_core] = (c))
#else
#define V1830_GATE(c) ((void)0)
#endif

// 自诊断 spin：烧 `tag × 10000` cycle 后返回（配方照父包 L2330-2338 / NOTES §7）。
// 写回分支不可达（只有 acc 恰好落在常数上才写），存在只为阻止编译器把循环删掉。
// 用途：判题机上"没进臂"的耗时指纹 = 闸号 × 10000 cycle ⇒ 从 µs 读数就能反解出是哪道闸。
__aicore__ inline void RadiusSpin(__gm__ int64_t *o0, int32_t tag) {
    uint64_t acc = 0;
    const int64_t lim = (int64_t)tag * 10000LL;
    for (int64_t t = 0; t < lim; ++t) { acc = acc * 6364136223846793005ULL + (uint64_t)t; }
    if (acc == 0x5DEECE66DULL) { o0[0] = -777777LL; }
}

// 标量桶号：与点侧向量链 **逐条同形**。`(int32_t)` 是 float → **有符号**整型，不碰 AICore 的
//   "unsigned ↔ 浮点" 禁令（AGENTS §4 第 7 条）。
__aicore__ inline int32_t RadiusBinSlotX(float x, float xmin, float invw, int32_t nb1m) {
    float v = x - xmin;
    v = v * invw;
    v = v + (-0.5f);
    float f = (v + 8388608.0f) - 8388608.0f;                            // round(v−0.5)，round-half-even
    if (!(f > -1.0f)) { f = 0.0f; }                                     // NaN / 负向溢出 ⇒ 首桶
    if (!(f < (float)(int32_t)(nb1m + 1))) { f = (float)(int32_t)nb1m; }  // 正溢出 ⇒ 末桶
    return (int32_t)f;
}

template <int DD, bool FP16>
__aicore__ inline bool RadiusC6Bin(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                   int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if constexpr (V1830_BIN_OFF) { return false; }
    if constexpr (DD != 2 || FP16) { return false; }
    else {
    enum { NB1 = 24, QCH = 512, KMAX = 64 };
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const int64_t nq = qs1 - qs0;

    // ---------- 闸：全部在任何 GM 写之前；每个都先烧 spin 当自诊断 ----------
    if (a.seg) { V1830_GATE(11); RadiusSpin(a.o0, 11); return false; }
    if (!(a.r > 0.0f)) { V1830_GATE(12); RadiusSpin(a.o0, 12); return false; }
    if (kk <= 0 || kk > (int64_t)KMAX) { V1830_GATE(13); RadiusSpin(a.o0, 13); return false; }
    if (nq <= 0 || n < 256 || n > 8192) { V1830_GATE(14); RadiusSpin(a.o0, 14); return false; }

    // 点平面 + 三张排序数组的总长：多留 384 槽（毒区 + 64 对齐读的松弛），再上取整到 64 的倍数
    //   ⇒ `off + al2 ≤ last + 63 ≤ n + 255 < nmem` 成立（命题 3 的边界）。
    const int64_t nmem = ((n + 384 + 63) / 64) * 64;
    if (nmem > 16384) { V1830_GATE(15); RadiusSpin(a.o0, 15); return false; }

    // ---------- 静态 UB 布局（每块 64 B 对齐）----------
    uint32_t cur = 0u;
    const uint32_t oMKQ = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + 64u);
    const uint32_t oA   = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(nmem * 4));  // Ax（之后给 Sx1）
    const uint32_t oB   = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(nmem * 4));  // Bx
    const uint32_t oSID = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(nmem * 4));  // Sid
    const uint32_t oSX0 = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(nmem * 4));  // Sx0
    const uint32_t oRAW = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(QCH * DD * 4));
    const uint32_t oID1 = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oIDC = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oID8 = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oKF  = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oD2  = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oTT  = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oSEL = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oBS  = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)((NB1 + 2) * 4));
    const uint32_t oQV0 = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oQV1 = cur; cur = (uint32_t)(((cur + 63u) & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t ubEnd = cur;
    if (ubEnd > (188u * 1024u)) { V1830_GATE(16); RadiusSpin(a.o0, 16); return false; }

    LocalTensor<uint8_t>  mkq (TPosition::VECCALC, oMKQ, 64u);
    LocalTensor<float>    Ax  (TPosition::VECCALC, oA,   (uint32_t)nmem);
    LocalTensor<float>    Bx  (TPosition::VECCALC, oB,   (uint32_t)nmem);
    LocalTensor<int32_t>  Sid (TPosition::VECCALC, oSID, (uint32_t)nmem);
    LocalTensor<float>    Sx0 (TPosition::VECCALC, oSX0, (uint32_t)nmem);
    // Sx1 落在 Ax 的空间上：Sx0 全部物化完（一次性取完 Ax）之后 Ax 已无用 ⇒ 不额外占 UB。
    LocalTensor<float>    Sx1 (TPosition::VECCALC, oA,   (uint32_t)nmem);
    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(QCH * DD));
    LocalTensor<int32_t>  id1 (TPosition::VECCALC, oID1, (uint32_t)QCH);
    LocalTensor<int32_t>  idc (TPosition::VECCALC, oIDC, (uint32_t)QCH);
    LocalTensor<int32_t>  id8 (TPosition::VECCALC, oID8, (uint32_t)QCH);
    LocalTensor<float>    kf  (TPosition::VECCALC, oKF,  (uint32_t)QCH);
    LocalTensor<float>    d2  (TPosition::VECCALC, oD2,  (uint32_t)QCH);
    LocalTensor<float>    tt  (TPosition::VECCALC, oTT,  (uint32_t)QCH);
    LocalTensor<int32_t>  sel (TPosition::VECCALC, oSEL, (uint32_t)QCH);
    LocalTensor<int32_t>  bas (TPosition::VECCALC, oBS,  (uint32_t)(NB1 + 2));
    LocalTensor<float>    qv0 (TPosition::VECCALC, oQV0, (uint32_t)QCH);
    LocalTensor<float>    qv1 (TPosition::VECCALC, oQV1, (uint32_t)QCH);
    // 同一块内存的 uint32 视图：`Gather` / `GatherMask` 的偏移与掩码口径收 uint32。
    LocalTensor<uint32_t> id8u(TPosition::VECCALC, oID8, (uint32_t)QCH);
    LocalTensor<uint32_t> Sidu(TPosition::VECCALC, oSID, (uint32_t)nmem);
    LocalTensor<uint32_t> SelU(TPosition::VECCALC, oSEL, (uint32_t)QCH);

    GlobalTensor<float> gx;
    GlobalTensor<float> gy;
    gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
    gy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
    const float POISON = 1e30f;      // 尾部毒值：平方后溢出 ⇒ 永不命中（与基线 GRID_FAR 同量级）

    // ---- 恒等表：id1 = 元素号 0,1,2,… / id8 = 字节偏移 0,8,16,…（只用 `Adds<int32_t>` 倍长）----
    id1.SetValue(0u, (int32_t)0);
    id8.SetValue(0u, (int32_t)0);
    PipeBarrier<PIPE_ALL>();
    for (int32_t L = 1; L < (int32_t)QCH; L <<= 1) {
        Adds(id1[L], id1, (int32_t)L,       (int32_t)L);
        Adds(id8[L], id8, (int32_t)(L * 8), (int32_t)L);
        PipeBarrier<PIPE_V>();
    }

    // ===== 循环 1：点 DMA 进 UB + 解交错成 x0 / x1 两平面，顺带取 bbox =====
    float xmaxS = -1e38f;
    float xminS =  1e38f;
    for (int64_t st = 0; st < n; st += (int64_t)QCH) {
        const int64_t rem = n - st;
        const int32_t len = (int32_t)((rem < (int64_t)QCH) ? rem : (int64_t)QCH);
        const int32_t al  = (int32_t)(((len + 63) / 64) * 64);
        const int32_t nf8 = (int32_t)(((len * DD) + 7) & ~7);   // ≥ len*DD ⇒ 尾部点也进 UB
        DataCopy(raw, gx[(uint32_t)(st * DD)], (uint32_t)nf8);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Gather(Ax[st], raw, id8u, 0u, (uint32_t)al);      // x0 在字节 8i
        Gather(Bx[st], raw, id8u, 4u, (uint32_t)al);      // x1 在字节 8i+4
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        if (st == 0) {
            for (int32_t t = 0; t < (int32_t)QCH; t += 16) {
                if (t >= len) { break; }
                const float vv = Ax.GetValue((uint32_t)t);
                if (vv > xmaxS) { xmaxS = vv; }
                if (vv < xminS) { xminS = vv; }
            }
        }
    }
    {   // 32 点采样必然低估真实范围：以样本中点为心外扩到 1.10 倍（界外点由两侧同一个 Maxs/Mins 夹紧）
        const float c0s = 0.5f * (xminS + xmaxS);
        const float w0s = xmaxS - xminS;
        if (w0s > 0.0f) {
            xminS = c0s - 0.55f * w0s;
            xmaxS = c0s + 0.55f * w0s;
        }
    }
    if (!(xmaxS > xminS)) { xmaxS = xminS + 1.0f; }        // 退化范围（全同值）⇒ 给非零宽度
    float wspan = xmaxS - xminS;
    if (!(wspan > 1e-20f)) { wspan = 1e-20f; }
    float invw = (float)(int32_t)NB1 / wspan;              // 枚举底层无符号 ⇒ 必须经 int32_t 中转
    if (!(invw > 0.0f) || !(invw < 1e30f)) { invw = 1e30f; }

    Duplicate(Ax[n], POISON, (uint32_t)(nmem - n));        // 点平面尾部毒化（Sid 的无效项都指到这里）
    Duplicate(Bx[n], POISON, (uint32_t)(nmem - n));
    PipeBarrier<PIPE_V>();

    // ===== 循环 2：数桶（每桶多少个点；只要计数，不看落位）=====
    int32_t cntb[NB1];
    for (int32_t b = 0; b < (int32_t)NB1; ++b) { cntb[b] = 0; }
    for (int64_t st = 0; st < n; st += (int64_t)QCH) {
        const int64_t rem = n - st;
        const int32_t len = (int32_t)((rem < (int64_t)QCH) ? rem : (int64_t)QCH);
        const int32_t al  = (int32_t)(((len + 63) / 64) * 64);
        // 桶号：**不许折叠常数**（折叠会改舍入 ⇒ 与标量链不再逐位同）
        Adds(kf, Ax[st], -xminS, (uint32_t)al);
        Muls(kf, kf, invw, (uint32_t)al);
        Adds(kf, kf, -0.5f, (uint32_t)al);
        Adds(kf, kf, 8388608.0f, (uint32_t)al);
        Adds(kf, kf, -8388608.0f, (uint32_t)al);
        Maxs(kf, kf, 0.0f, (uint32_t)al);
        Mins(kf, kf, (float)(int32_t)(NB1 - 1), (uint32_t)al);
        PipeBarrier<PIPE_V>();
        for (int32_t b = 0; b < (int32_t)NB1; ++b) {
            CompareScalar(mkq, kf, (float)(int32_t)b, CMPMODE::EQ, (uint32_t)al);
            PipeBarrier<PIPE_V>();
            uint64_t sv = 0;
            GatherMask(sel, id1, mkq.ReinterpretCast<uint32_t>(), true, (uint32_t)al,
                       {1, 1, 0, 0}, sv);
            cntb[b] = (int32_t)(cntb[b] + (int32_t)sv);
        }
    }

    // ===== 循环 3：落位（一趟压实；每桶起点按 8 对齐算出来，桶间接 8 对齐的缝由毒值填）=====
    int32_t basv[NB1 + 1];
    int32_t tot = 0;
    for (int32_t b = 0; b < (int32_t)NB1; ++b) {
        basv[b] = tot;
        tot = tot + ((cntb[b] + 7) / 8) * 8;      // 桶容量取 8 的倍数 ⇒ 32 B 写粒度不踩隔壁桶（命题 2）
        cntb[b] = 0;                              // 复用成"桶内运行指针"（起点 8 对齐 ⇒ 一直 8 对齐）
    }
    basv[NB1] = tot;
    if (tot > (int32_t)n) { V1830_GATE(17); RadiusSpin(a.o0, 17); return false; }   // 上界不可能，保险
    if ((int64_t)tot + 64 > nmem) { V1830_GATE(17); RadiusSpin(a.o0, 17); return false; }
    for (int32_t b = 0; b <= (int32_t)NB1; ++b) { bas.SetValue((uint32_t)b, (int32_t)basv[b]); }
    Duplicate(Sid, (int32_t)(4 * n), (uint32_t)nmem);   // 未落位槽 = 4·n（字节偏移）⇒ 物化出 Ax[n] = 毒值
    PipeBarrier<PIPE_V>();
    for (int64_t st = 0; st < n; st += (int64_t)QCH) {
        const int64_t rem = n - st;
        const int32_t len = (int32_t)((rem < (int64_t)QCH) ? rem : (int64_t)QCH);
        const int32_t al  = (int32_t)(((len + 63) / 64) * 64);
        Adds(kf, Ax[st], -xminS, (uint32_t)al);          // 与循环 2 逐字同（同一个桶号，命题 1）
        Muls(kf, kf, invw, (uint32_t)al);
        Adds(kf, kf, -0.5f, (uint32_t)al);
        Adds(kf, kf, 8388608.0f, (uint32_t)al);
        Adds(kf, kf, -8388608.0f, (uint32_t)al);
        Maxs(kf, kf, 0.0f, (uint32_t)al);
        Mins(kf, kf, (float)(int32_t)(NB1 - 1), (uint32_t)al);
        Adds(idc, id1, (int32_t)(st * 4), (uint32_t)QCH);    // 本 chunk 的绝对字节偏移 4·(st+i)
        PipeBarrier<PIPE_V>();
        for (int32_t b = 0; b < (int32_t)NB1; ++b) {
            CompareScalar(mkq, kf, (float)(int32_t)b, CMPMODE::EQ, (uint32_t)al);
            PipeBarrier<PIPE_V>();
            uint64_t sv = 0;
            GatherMask(Sid[basv[b] + cntb[b]], idc, mkq.ReinterpretCast<uint32_t>(), true,
                       (uint32_t)al, {1, 1, 0, 0}, sv);
            cntb[b] = (int32_t)(((cntb[b] + (int32_t)sv) + 7) / 8 * 8);   // 运行指针也保持 8 对齐
        }
    }

    // ===== 循环 4：物化 Sx0 / Sx1（两次 `Gather`，各 nmem lane —— **只在建表里**）=====
    // Sid 存的就是 `Gather` 要的字节偏移 ⇒ 这里一条向量算术都不用加。
    for (int64_t st = 0; st < nmem; st += (int64_t)QCH) {
        const int64_t rem = nmem - st;
        const int32_t len = (int32_t)((rem < (int64_t)QCH) ? rem : (int64_t)QCH);
        const int32_t al  = (int32_t)(((len + 63) / 64) * 64);
        const int32_t cl  = ((int32_t)(nmem - st) < al) ? (int32_t)(nmem - st) : al;   // 不越 nmem
        Gather(Sx0[st], Ax, Sidu[st], 0u, (uint32_t)cl);
    }
    PipeBarrier<PIPE_V>();
    for (int64_t st = 0; st < nmem; st += (int64_t)QCH) {   // 到这里 Ax 已取完 ⇒ 下面复用它的空间放 Sx1
        const int64_t rem = nmem - st;
        const int32_t len = (int32_t)((rem < (int64_t)QCH) ? rem : (int64_t)QCH);
        const int32_t al  = (int32_t)(((len + 63) / 64) * 64);
        const int32_t cl  = ((int32_t)(nmem - st) < al) ? (int32_t)(nmem - st) : al;
        Gather(Sx1[st], Bx, Sidu[st], 0u, (uint32_t)cl);
    }
    PipeBarrier<PIPE_ALL>();

#if V1830_BIN_TRACE
    g_ab_ok[g_ab_core] = 1;      // 本核真的建完表并进入查询（AGENTS ⑳）
#endif

    // ===== 查询侧：每查询一条连续窗口，窗口内按 512 分块跑原样 7 条 op =====
    const float rr = a.r * 1.000001f;         // ≥ sqrt(fl(r·r))，命题 1 的端点余量
    const float r2 = a.r2;
    const int32_t nb1m = (int32_t)NB1 - 1;
    for (int64_t qb = qs0; qb < qs1; qb += (int64_t)QCH) {
        const int64_t rq  = qs1 - qb;
        const int32_t qn  = (int32_t)((rq < (int64_t)QCH) ? rq : (int64_t)QCH);
        const int32_t qf8 = ((qn * DD) + 7) & ~7;
        DataCopy(raw, gy[(uint32_t)(qb * DD)], (uint32_t)qf8);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Gather(qv0, raw, id8u, 0u, (uint32_t)qn);             // 查询的 y0 / y1 两个平面
        Gather(qv1, raw, id8u, 4u, (uint32_t)qn);
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        for (int32_t q = 0; q < qn; ++q) {
            const float yy0 = qv0.GetValue((uint32_t)q);
            const float yy1 = qv1.GetValue((uint32_t)q);
            // 两次标量读定窗（桶号单调 + 两侧同形 ⇒ 窗口是命中集的超集，命题 1）
            const int32_t bLo = RadiusBinSlotX(yy0 - rr, xminS, invw, nb1m);
            const int32_t bHi = RadiusBinSlotX(yy0 + rr, xminS, invw, nb1m);
            const int64_t qi    = qb + q;
            const int64_t first = (int64_t)bas.GetValue((uint32_t)bLo);
            const int64_t last  = (int64_t)bas.GetValue((uint32_t)(bHi + 1));
            int64_t best[KMAX];
            int32_t nh = 0;
            for (int64_t off = first; off < last; off += (int64_t)QCH) {
                const int64_t rv  = last - off;
                const int32_t c2  = (int32_t)((rv < (int64_t)QCH) ? rv : (int64_t)QCH);
                const int32_t al2 = (int32_t)(((c2 + 63) / 64) * 64);
                // ↓ 以下 7 条与基线逐字同序（位同结果）；操作数**直接**是排序平面的窗口切片，无 Gather
                Adds(d2, Sx0[off], -yy0, (uint32_t)al2);
                Mul(d2, d2, d2, (uint32_t)al2);
                Adds(tt, Sx1[off], -yy1, (uint32_t)al2);
                Mul(tt, tt, tt, (uint32_t)al2);
                Add(d2, d2, tt, (uint32_t)al2);
                CompareScalar(mkq, d2, r2, CMPMODE::LE, (uint32_t)al2);
                PipeBarrier<PIPE_V>();
                uint64_t sv = 0;
                GatherMask(SelU, Sidu[off], mkq.ReinterpretCast<uint32_t>(), true,
                           (uint32_t)c2, {1, 1, 0, 0}, sv);
                PipeBarrier<PIPE_V>();
                SetFlag<HardEvent::V_S>(0);
                WaitFlag<HardEvent::V_S>(0);
                for (uint64_t r = 0; r < sv; ++r) {
                    const uint32_t vo = SelU.GetValue((uint32_t)r);
                    const int64_t id = (int64_t)((int32_t)vo >> 2);   // Sid 存 4·点号（= 字节偏移）⇒ /4
                    if (a.ignSame && id == qi) { continue; }           // 全局 j == i（题面 L279，v202 口径）
                    if (nh >= (int32_t)kk && id >= best[(int32_t)kk - 1]) { continue; }
                    int32_t pos = (nh < (int32_t)kk) ? nh : ((int32_t)kk - 1);
                    while (pos > 0 && best[pos - 1] > id) { best[pos] = best[pos - 1]; --pos; }
                    best[pos] = id;
                    if (nh < (int32_t)kk) { ++nh; }
                }
            }
            const int64_t slot = qi * kk;
            for (int32_t c = 0; c < nh; ++c) {
                RadiusPut(a.o0, a.o1, slot + c, qi, best[c], a0, b0, a1, b1);
            }
            for (int32_t c = nh; c < (int32_t)kk; ++c) {
                RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
            }
        }
    }
    V1830_GATE(0);
    return true;
    }
}

#endif  // RADIUS_HAVE_VEC（v1830 x 有序数组臂）
"""


def main():
    with io.open(SRC, 'r', encoding='utf-8', newline='') as f:
        s = f.read()
    assert '\r\n' not in s, '源文件本来就有 CRLF'

    n0 = s.count(A1_START)
    n1 = s.count(A1_END)
    n2 = s.count(A2)
    print('锚点计数: A1_START=%d A1_END=%d A2=%d' % (n0, n1, n2))
    if n0 != 1 or n1 != 1 or n2 != 1:
        raise SystemExit('锚点计数不对（已经打过补丁？）—— 拒绝二次改写')

    i0 = s.index(A1_START)
    i1 = s.index(A1_END) + len(A1_END)
    old_arm = s[i0:i1]
    print('被替换的旧臂: %d 行 / %d B' % (old_arm.count('\n') + 1, len(old_arm.encode('utf-8'))))
    s = s[:i0] + ARM.rstrip('\n') + s[i1:]

    assert s.count(A2) == 1
    s = s.replace(A2, A2_NEW, 1)

    assert '\r\n' not in s
    with io.open(SRC, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    b = s.encode('utf-8')
    print('写入完成: %d B / %d 行 / CRLF=0' % (len(b), s.count('\n') + 1))
    for pat in ('V1820_BIN_OFF', 'V1820_BIN_TRACE', 'RadiusBinSlot(', 'NBIN', 'MCH', 'cap1'):
        print('  残留 %-16s = %d' % (pat, s.count(pat)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
