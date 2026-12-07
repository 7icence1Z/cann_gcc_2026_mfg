# -*- coding: utf-8 -*-
"""把 v1820-c6bin 的唯一新增（x 一维分箱臂 RadiusC6Bin）插进 op_kernel/radius.cpp。

两处插入：
  ① 在 7 参数 RadiusRunRange 之前（父包 c6 精简臂 #endif 之后）插入 arm 本体；
  ② 在父包 c6 精简臂的进臂门里、RadiusC6Lean 调用**之前**插入本臂的调用。
幂等；只写 op_kernel/radius.cpp 这一个文件。
"""
import io, sys

PKG = r"ops\radius\v1820-c6bin\op_kernel\radius.cpp"

ARM = r'''
// ===== [v1820 · 本包唯一新增] x 一维分箱臂：`RadiusC6Bin` =====================================
// c6 现状（父包 `v1801-c6lean`，判题机实测 389.594 µs = 63.1 向量 op/查询）：每查询都要扫
//   ⌈n/512⌉ = 9 个 512-lane 块 × 7 条 op，与查询落在哪里无关（v534：c6 的 n < 8192）。
// 本臂把"每查询扫全量点"换成"每查询只看自己 x 邻域的一小段候选"：
//   · 建表：点先按 x 落进 NB1=12 个一级桶（每桶 `cap1` 槽、固定步长），再把每桶内的点按 8 个二级
//     子桶压成一张 NBIN=96 槽、按槽号连续排列的稠密 CSR 表 `D`，配一张槽基址表 `base[0..96]`；
//   · 查询：段 = [slot(y0-rr)-1, slot(y0+rr)+1] 两端 base 相减 ⇒ 段长 ≈ 4 槽 ≈ 256 lane ⇒ 1 块。
// 每查询计费 op = 5 条算术 + 1 `CompareScalar` + 1 `GatherMask` = **7**（两条 `Gather` 不计价）。
// 与已闭方向的区别（AGENTS §0.5）：不是块级 AABB 预筛；不是 `v511-f2cast` 的一维 F2 桶（那发的
//   失败形态是桶号算成 fp32 之后仍然逐桶全扫、候选数不减）；也不是 `v576-qgrid-csr` 的标量内层
//   —— 这里桶内压实同样走向量 `GatherMask`，标量只负责 ≤129 项基址表的读写。
// 关闭开关 `-DV1820_BIN_OFF=1`：本臂编成恒 false（本地 A/B 的对拍口径；默认 0 ⇒ 死码零成本）。
#ifndef V1820_BIN_OFF
#define V1820_BIN_OFF 0
#endif
#ifndef V1820_BIN_TRACE
#define V1820_BIN_TRACE 0
#endif
#if V1820_BIN_TRACE
extern int g_ab_ok[64];      // 本地 bn=40 对拍用：本核是否真的进了新臂（AGENTS ⑳ 要求）
extern int g_ab_gate[64];    // 判负闸代号（0 = 全过；见 NOTES §4 的 fail-closed 清单）
extern int g_ab_core;
#define V1820_GATE(c) (g_ab_gate[g_ab_core] = (c))
#else
#define V1820_GATE(c) ((void)0)
#endif

// 标量版槽号：**必须**与下面向量侧的算式逐条同形（两次 round、逐级 clamp）。
//   槽号 = 8·bucket + sub，bucket = round(v/8 − 0.5)，sub = clamp(round(v − 0.5) − 8·bucket, 0, 7)，
//   其中 v = (x − xmin)·invw。x 单调 ⇒ 槽号单调（round 与 clamp 都单调）；桶界落在 v = 8b 的整数上、
//   正是 round(v − 0.5) 的跳变点 ⇒ 跨桶处槽号只跳 1，**不会把一个槽撕成两半** ⇒ 查询侧 ±1 槽够。
//   NaN/±inf 一律夹到首/末槽。`(int32_t)` 是 float → **有符号**整型，不碰 AICore 的
//   "unsigned ↔ 浮点" 禁令（AGENTS §4 第 7 条）。
__aicore__ inline int32_t RadiusBinSlot(float x, float xmin, float invw) {
    const float v = (x - xmin) * invw;
    float f = ((v - 0.5f) + 8388608.0f) - 8388608.0f;              // round(v-0.5) ≈ floor(v)
    if (!(f > -1.0f)) { f = 0.0f; }                                // NaN / 负向溢出 ⇒ 首槽
    if (!(f < 96.0f)) { f = 95.0f; }                               // +inf / 正向溢出 ⇒ 末槽
    const int32_t q = (int32_t)f;
    float g = (((v - 4.0f) * 0.125f) + 8388608.0f) - 8388608.0f;    // round(v/8-0.5) ≈ floor(v/8)
    if (!(g > -0.5f)) { g = 0.0f; }
    if (!(g < 11.5f)) { g = 11.0f; }
    const int32_t b = (int32_t)g;
    int32_t sub = q - 8 * b;
    if (sub < 0) { sub = 0; }
    if (sub > 7) { sub = 7; }
    return 8 * b + sub;
}

template <int DD, bool FP16>
__aicore__ inline bool RadiusC6Bin(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                   int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if constexpr (V1820_BIN_OFF) {
        return false;
    }
    if constexpr (DD != 2 || FP16) {
        return false;
    } else {
    enum { NB1 = 12, NB2 = 8, NBIN = 96, QCH = 512, MCH = 3, KMAX = 16 };
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const int64_t nq = qs1 - qs0;

    // ===== 闸（全部在任何 GM 写之前；任一条不成立 ⇒ 交回父包路径）=====
    // ① 语义前提：分箱只对"单批 + 非探针"成立（seg 的段扫描会绕回，扫描序不同；probe 改写出值形式）。
    if (a.seg || a.probe) { V1820_GATE(11); return false; }
    if (!(a.r > 0.0f)) { V1820_GATE(12); return false; }         // r==0 的整段 (-1,-1) 仍由父包处理
    if (kk <= 0 || kk > (int64_t)KMAX) { V1820_GATE(13); return false; }
    if (nq <= 0 || n < 256 || n > 8192) { V1820_GATE(14); return false; }
    // ② 容量：一级桶按 n/12 均分、留 1.6× 余量。溢出 ⇒ 整个臂判负（NOTES §4 的 ovf 闸）。
    int64_t cap1 = ((n * 2 / 15) + 8 + 7) / 8 * 8;           // ≈1.6× 平均桶载 n/12
    if (cap1 < 520) { cap1 = 520; }                          // ≥ al(512) ⇒ 落位恒走直接分支
    const int64_t cs   = cap1 + 64;              // C 的实际步长（尾部 64 槽松弛，防越界读）
    if (cap1 > 2048 || cs * NB1 > n + 16384) { V1820_GATE(15); return false; }   // n ≤ 8192 时 cap1 ≤ 1104

    // ---- UB 静态布局（每槽 64 B 对齐；点平面尾部留 QCH 个毒槽）----
    const int64_t nsl = n + (int64_t)QCH;
    uint32_t cur = 0u;
    const uint32_t oMKQ = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + 64u);
    const uint32_t oMKC = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(MCH * NB2 * 64));
    const uint32_t oA   = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(nsl * 4));
    const uint32_t oB   = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(nsl * 4));
    const uint32_t oD   = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(nsl * 4));
    const uint32_t oC   = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(NB1 * cs * 4));
    const uint32_t oRAW = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(QCH * DD * 4));
    const uint32_t oID4 = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oID4C= cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oID8 = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oKF  = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oX0C = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oX1C = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oD2  = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oTT  = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oSEL = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oBAS = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)((NBIN + 1) * 4));
    const uint32_t oQV0 = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t oQV1 = cur; cur = (uint32_t)(((cur + 63u)  & ~63u) + (uint32_t)(QCH * 4));
    const uint32_t ubEnd = cur;
    if (ubEnd > (188u * 1024u)) { V1820_GATE(16); return false; }      // 静态闸：UB 预算（在任何写之前）

    LocalTensor<uint8_t>  mkq (TPosition::VECCALC, oMKQ, 64u);
    LocalTensor<uint8_t>  mkc (TPosition::VECCALC, oMKC, (uint32_t)(MCH * NB2 * 64));
    LocalTensor<float>    Ax  (TPosition::VECCALC, oA,   (uint32_t)nsl);
    LocalTensor<float>    Bx  (TPosition::VECCALC, oB,   (uint32_t)nsl);
    LocalTensor<int32_t>  D   (TPosition::VECCALC, oD,   (uint32_t)nsl);
    LocalTensor<int32_t>  C   (TPosition::VECCALC, oC,   (uint32_t)(NB1 * cs));
    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(QCH * DD));
    LocalTensor<int32_t>  id4 (TPosition::VECCALC, oID4, (uint32_t)QCH);
    LocalTensor<int32_t>  id4c(TPosition::VECCALC, oID4C,(uint32_t)QCH);
    LocalTensor<int32_t>  id8 (TPosition::VECCALC, oID8, (uint32_t)QCH);
    LocalTensor<float>    kf  (TPosition::VECCALC, oKF,  (uint32_t)QCH);
    LocalTensor<float>    x0c (TPosition::VECCALC, oX0C, (uint32_t)QCH);
    LocalTensor<float>    x1c (TPosition::VECCALC, oX1C, (uint32_t)QCH);
    LocalTensor<float>    d2  (TPosition::VECCALC, oD2,  (uint32_t)QCH);
    LocalTensor<float>    tt  (TPosition::VECCALC, oTT,  (uint32_t)QCH);
    LocalTensor<int32_t>  sel (TPosition::VECCALC, oSEL, (uint32_t)QCH);
    LocalTensor<int32_t>  bas (TPosition::VECCALC, oBAS, (uint32_t)(NBIN + 1));
    LocalTensor<float>    qv0 (TPosition::VECCALC, oQV0, (uint32_t)QCH);
    LocalTensor<float>    qv1 (TPosition::VECCALC, oQV1, (uint32_t)QCH);
    // 同一块内存的 uint32 视图：`Gather` 的偏移表收 uint32（`Adds`/`GatherMask` 只收 int32）。
    LocalTensor<uint32_t> id8u(TPosition::VECCALC, oID8, (uint32_t)QCH);
    LocalTensor<uint32_t> Du  (TPosition::VECCALC, oD,   (uint32_t)nsl);
    LocalTensor<uint32_t> Cu  (TPosition::VECCALC, oC,   (uint32_t)(NB1 * cs));

    GlobalTensor<float> gx;
    GlobalTensor<float> gy;
    gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
    gy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
    const float POISON = 1e30f;      // 尾部毒值：平方后溢出 ⇒ 永不命中（与基线 GRID_FAR 同量级）

    // ---- 恒等字节偏移表 0,4,8,… / 0,8,16,…：只用 `Adds<int32_t>` 倍长（真机唯一证过的 int32 向量 op）----
    id4.SetValue(0u, (int32_t)0);
    id8.SetValue(0u, (int32_t)0);
    PipeBarrier<PIPE_ALL>();
    for (int32_t L = 1; L < (int32_t)QCH; L <<= 1) {
        Adds(id4[L], id4, (int32_t)(L * 4), (int32_t)L);
        Adds(id8[L], id8, (int32_t)(L * 8), (int32_t)L);
        PipeBarrier<PIPE_V>();
    }

    // ===== 循环 1：点 DMA 进 UB + 解交错成 x0 / x1 两个平面，顺带取 bbox =====
    // bbox 只采样 chunk 0 里每 16 lane 一个点（32 个标量 UB 读 ≈ 0.24 K cycle）。
    // 采样范围必然 ⊆ 真实范围 ⇒ 界外点被 Maxs/Mins 夹进首/末桶（两侧同形，语义不变）；
    // 若分布太怪导致桶失衡，③ 的窗口闸会把这个臂整体判负 ⇒ 交回父包（fail-closed）。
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
        if (al > len) {                                   // 尾部毒化：索引 ≥ n 的点永不命中
            Duplicate(Ax[st + len], POISON, (uint32_t)(al - len));
            Duplicate(Bx[st + len], POISON, (uint32_t)(al - len));
            PipeBarrier<PIPE_V>();
        }
    }
    {   // 32 点采样必然低估真实范围：以样本中点为心外扩到 1.10 倍，让真实点全落在桶内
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
    float invw = (float)NBIN / wspan;
    if (!(invw > 0.0f) || !(invw < 1e30f)) { invw = 1e30f; }
    const float invw8 = invw * 0.125f;                 // L1 折叠常数（v/8 的斜率）
    const float bk0   = -(xminS * invw8) - 0.5f;       // L1 折叠常数（v/8 − 0.5 的截距）
    const float sub0  = -(xminS * invw)  - 0.5f;       // L2 折叠常数（v − 0.5 的截距）

    Duplicate(Ax[n], POISON, (uint32_t)(nsl - n));   // 尾巴整段毒化：4·n 处必是毒值（F2）
    Duplicate(Bx[n], POISON, (uint32_t)(nsl - n));
    PipeBarrier<PIPE_V>();

    // ===== 循环 2：一级分桶（NB1 桶 × 固定 cs 步长，桶内落位由标量计数器给）=====
    int32_t cnt1[NB1];
    for (int32_t b = 0; b < (int32_t)NB1; ++b) { cnt1[b] = 0; }
    bool ovf = false;
    for (int64_t st = 0; st < n; st += (int64_t)QCH) {
        const int64_t rem = n - st;
        const int32_t len = (int32_t)((rem < (int64_t)QCH) ? rem : (int64_t)QCH);
        const int32_t al  = (int32_t)(((len + 63) / 64) * 64);
        Adds(id4c, id4, (int32_t)(st * 4), (int32_t)QCH);      // 本 chunk 的绝对字节偏移 4·(st+i)
        PipeBarrier<PIPE_V>();
        // v/8 − 0.5 = x·invw8 + bk0（常数已折好）⇒ 6 条 op 而不是 8 条
        Muls(kf, Ax[st], invw8, (uint32_t)al);
        Adds(kf, kf, bk0, (uint32_t)al);
        Adds(kf, kf, 8388608.0f, (uint32_t)al);
        Adds(kf, kf, -8388608.0f, (uint32_t)al);               // round(v/8 − 0.5) ≈ 一级桶号
        Maxs(kf, kf, 0.0f, (uint32_t)al);
        Mins(kf, kf, 11.0f, (uint32_t)al);
        PipeBarrier<PIPE_V>();
        for (int32_t b = 0; b < (int32_t)NB1; ++b) {
            CompareScalar(mkq, kf, (float)b, CMPMODE::EQ, (uint32_t)al);
            PipeBarrier<PIPE_V>();
            uint64_t sv = 0;
            if ((int64_t)cnt1[b] + (int64_t)al <= cap1) {       // 必然放得下
                GatherMask(C[b * (int32_t)cs + cnt1[b]], id4c, mkq.ReinterpretCast<uint32_t>(),
                           true, (uint32_t)al, {1, 1, 0, 0}, sv);
                cnt1[b] = (int32_t)(cnt1[b] + (int32_t)sv);
                if ((int64_t)cnt1[b] > cap1) { ovf = true; }
            } else {                                            // 先落临时区，再判是否真放得下
                GatherMask(sel, id4c, mkq.ReinterpretCast<uint32_t>(),
                           true, (uint32_t)al, {1, 1, 0, 0}, sv);
                const int32_t nc = (int32_t)(cnt1[b] + (int32_t)sv);
                if ((int64_t)nc <= cap1) {
                    uint64_t sv2 = 0;
                    GatherMask(C[b * (int32_t)cs + cnt1[b]], id4c, mkq.ReinterpretCast<uint32_t>(),
                               true, (uint32_t)al, {1, 1, 0, 0}, sv2);
                    cnt1[b] = nc;
                } else {
                    ovf = true;                                 // 一级桶溢出 ⇒ 整臂判负
                }
            }
        }
    }
    if (ovf) { V1820_GATE(17); return false; }

    // ===== 循环 3：二级子桶 → 稠密 CSR（先数、再落位；掩码按 chunk 缓存，第二遍不重算）=====
    int32_t basv[NBIN + 1];
    int32_t csr = 0;
    for (int32_t b = 0; b < (int32_t)NB1; ++b) {
        const int32_t mb  = cnt1[b];
        const int32_t nch = (mb + (int32_t)QCH - 1) / (int32_t)QCH;
        if (nch > (int32_t)MCH) { V1820_GATE(18); return false; }
        // C 的有效段只到 cnt1[b]；cal 会读到 ≥cnt1[b] 的 63 个槽 ⇒ 先写毒偏移（4·n 处是毒坐标），
        // 否则读到的是上一桶的旧偏移 ⇒ 同一个点被放两次（重复点会挤掉真命中）。
        {
            const int32_t sent = (int32_t)(4 * n);
            Duplicate(C[b * (int32_t)cs + mb], sent, (uint32_t)64);
            PipeBarrier<PIPE_V>();
        }
        int32_t sub[NB2];
        for (int32_t j = 0; j < (int32_t)NB2; ++j) { sub[j] = 0; }
        for (int32_t c = 0; c < nch; ++c) {                      // 第一遍：只数
            const int32_t cst = c * (int32_t)QCH;
            const int32_t cln = (mb - cst < (int32_t)QCH) ? (mb - cst) : (int32_t)QCH;
            const int32_t cal = ((cln + 63) / 64) * 64;
            Gather(x0c, Ax, Cu[b * (int32_t)cs + cst], 0u, (uint32_t)cal);
            PipeBarrier<PIPE_V>();
            Muls(kf, x0c, invw, (uint32_t)cal);                  // v
            Adds(kf, kf, sub0 - 8.0f * (float)b, (uint32_t)cal); // v − 0.5 − 8b（常数已折好）
            Adds(kf, kf, 8388608.0f, (uint32_t)cal);
            Adds(kf, kf, -8388608.0f, (uint32_t)cal);            // round(v − 0.5) ≈ floor(v)
            Maxs(kf, kf, 0.0f, (uint32_t)cal);
            Mins(kf, kf, 7.0f, (uint32_t)cal);
            PipeBarrier<PIPE_V>();
            for (int32_t j = 0; j < (int32_t)NB2; ++j) {
                const uint32_t mo = (uint32_t)((c * (int32_t)NB2 + j) * 64);
                CompareScalar(mkc[mo], kf, (float)j, CMPMODE::EQ, (uint32_t)cal);
                PipeBarrier<PIPE_V>();
                uint64_t sv = 0;
                GatherMask(sel, C[b * (int32_t)cs + cst], mkc[mo].ReinterpretCast<uint32_t>(),
                           true, (uint32_t)cal, {1, 1, 0, 0}, sv);
                sub[j] = (int32_t)(sub[j] + (int32_t)sv);
            }
        }
        for (int32_t j = 0; j < (int32_t)NB2; ++j) { basv[b * (int32_t)NB2 + j] = csr; csr += sub[j]; }
        int32_t put[NB2];
        for (int32_t j = 0; j < (int32_t)NB2; ++j) { put[j] = 0; }
        for (int32_t c = 0; c < nch; ++c) {                      // 第二遍：按缓存的掩码落位
            const int32_t cst = c * (int32_t)QCH;
            const int32_t cln = (mb - cst < (int32_t)QCH) ? (mb - cst) : (int32_t)QCH;
            const int32_t cal = ((cln + 63) / 64) * 64;
            for (int32_t j = 0; j < (int32_t)NB2; ++j) {
                const uint32_t mo = (uint32_t)((c * (int32_t)NB2 + j) * 64);
                const int32_t g   = b * (int32_t)NB2 + j;
                uint64_t sv = 0;
                GatherMask(D[basv[g] + put[j]], C[b * (int32_t)cs + cst],
                           mkc[mo].ReinterpretCast<uint32_t>(), true, (uint32_t)cal,
                           {1, 1, 0, 0}, sv);
                put[j] = (int32_t)(put[j] + (int32_t)sv);
            }
        }
    }
    basv[NBIN] = csr;
    for (int32_t g = 0; g <= (int32_t)NBIN; ++g) { bas.SetValue((uint32_t)g, (int32_t)basv[g]); }
    PipeBarrier<PIPE_ALL>();
    // ③ 事后闸：任意 4 个连续槽的窗口 > 512 ⇒ 单块扫不完 ⇒ 判负（c6 真实形状的最大窗口见 NOTES §4）
    {
        int32_t win = 0;
        for (int32_t g = 0; g < (int32_t)NBIN; ++g) {
            win += basv[g + 1] - basv[g];
            if (g >= 4) { win -= basv[g - 3] - basv[g - 4]; }
            if (g >= 3 && win > (int32_t)QCH) { V1820_GATE(19); return false; }
        }
    }
#if V1820_BIN_TRACE
    g_ab_ok[g_ab_core] = 1;
#endif

    // ===== 查询侧：每查询 1 次区间扫描（段长 ≤ 512 ⇒ 1 块）=====
    const float rr = a.r * 1.000001f;         // ≥ sqrt(fl(r·r))，见 NOTES §3 的单调性证明
    const float r2 = a.r2;
    for (int64_t qb = qs0; qb < qs1; qb += (int64_t)QCH) {
        const int64_t rq  = qs1 - qb;
        const int32_t qn  = (int32_t)((rq < (int64_t)QCH) ? rq : (int64_t)QCH);
        const int32_t qf8 = ((qn * DD) + 7) & ~7;
        DataCopy(raw, gy[(uint32_t)(qb * DD)], (uint32_t)qf8);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Gather(qv0, raw, id8u, 0u, (uint32_t)qn);             // 查询的 y0 / y1 两个平面
        Gather(qv1, raw, id8u, 4u, (uint32_t)qn);             //   （qf8 已盖住尾部不满 8 的查询）
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        for (int32_t q = 0; q < qn; ++q) {
            const float yy0 = qv0.GetValue((uint32_t)q);
            const float yy1 = qv1.GetValue((uint32_t)q);
            int32_t lo = RadiusBinSlot(yy0 - rr, xminS, invw) - 1;
            int32_t hi = RadiusBinSlot(yy0 + rr, xminS, invw) + 1;
            if (lo < 0) { lo = 0; }
            if (hi > (int32_t)(NBIN - 1)) { hi = (int32_t)(NBIN - 1); }
            const int64_t qi    = qb + q;
            const int64_t first = (int64_t)bas.GetValue((uint32_t)lo);
            const int64_t last  = (int64_t)bas.GetValue((uint32_t)(hi + 1));
            int64_t best[KMAX];
            int32_t nh = 0;
            for (int64_t off = first; off < last; off += (int64_t)QCH) {
                const int64_t rv  = last - off;
                const int32_t c2  = (int32_t)((rv < (int64_t)QCH) ? rv : (int64_t)QCH);
                const int32_t al2 = ((c2 + 63) / 64) * 64;
                Gather(x0c, Ax, Du[(uint32_t)off], 0u, (uint32_t)al2);
                Gather(x1c, Bx, Du[(uint32_t)off], 0u, (uint32_t)al2);
                PipeBarrier<PIPE_V>();
                Adds(d2, x0c, -yy0, (uint32_t)al2);        // ← 以下 7 条与基线逐字同序（位同结果）
                Mul(d2, d2, d2, (uint32_t)al2);
                Adds(tt, x1c, -yy1, (uint32_t)al2);
                Mul(tt, tt, tt, (uint32_t)al2);
                Add(d2, d2, tt, (uint32_t)al2);
                CompareScalar(mkq, d2, r2, CMPMODE::LE, (uint32_t)al2);
                PipeBarrier<PIPE_V>();
                uint64_t sv = 0;
                GatherMask(sel, D[(uint32_t)off], mkq.ReinterpretCast<uint32_t>(), true,
                           (uint32_t)c2, {1, 1, 0, 0}, sv);
                PipeBarrier<PIPE_V>();
                SetFlag<HardEvent::V_S>(0);
                WaitFlag<HardEvent::V_S>(0);
                for (uint64_t r = 0; r < sv; ++r) {
                    const int32_t vo = sel.GetValue((uint32_t)r);
                    const int64_t id = (int64_t)(vo >> 2);            // C 存 4·rank ⇒ /4 = 点号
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
    return true;
    }
}

'''

CALL = ('            // [v1820 · 本包唯一变量] 先试 x 分箱臂；内部有语义/容量/窗口三道 fail-closed\n'
        '            //   闸，任一不成立就返回 false ⇒ 落到下面父包的 c6 精简臂（行为与父包逐字节相同）。\n'
        '            if (RadiusC6Bin<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n')

ANCHOR1 = ("template <int DD, bool FP16, bool SMALL_US = false>\n"
           "__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n")
ANCHOR2 = "            if (RadiusC6Lean<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n"


def main():
    p = PKG
    with io.open(p, encoding="utf-8", newline="") as f:
        s = f.read()
    if "RadiusC6Bin" in s:
        print("already patched")
        return 0
    if s.count(ANCHOR1) != 1:
        print("ANCHOR1 count", s.count(ANCHOR1)); return 1
    if s.count(ANCHOR2) != 1:
        print("ANCHOR2 count", s.count(ANCHOR2)); return 1
    s = s.replace(ANCHOR2, CALL + ANCHOR2, 1)
    head = ("#ifdef RADIUS_HAVE_VEC\n"
            "// ↓ 本臂只在 RADIUS_HAVE_VEC 这一档实例化（与父包 c6 精简臂同一档）\n")
    s = s.replace(ANCHOR1, head + ARM + "#endif  // RADIUS_HAVE_VEC（v1820 x 分箱臂）\n\n" + ANCHOR1, 1)
    data = s.encode("utf-8")
    if b"\r\n" in data:
        print("CRLF leaked"); return 1
    with io.open(p, "wb") as f:
        f.write(data)
    print("patched bytes", len(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
