# -*- coding: utf-8 -*-
# =====================================================================
# [v2036] 新臂源码（1D x 分桶 CSR 窄带 + 三段扫描 + 三路归并）的唯一真源。
#   由 `build/_v2036_build.py` 读入并插进 `op_kernel/radius.cpp`。
#   ⚠️ 本文件本身**不是**交付物（只上传 4 个文件）；它是可复现的生成器输入。
# =====================================================================

ARM = r'''// ======== [v2036 · 唯一变量] c6 单批「1D x 分桶 UB-CSR + 三段窄带 + 三路归并」臂 `RadiusC6UbXBand` ========
//
//   血统：`v2032b-csr-sortpool-fix`（本包只改 `op_kernel/radius.cpp`：新增一条**并列**臂 +
//   它的一行调度；`RadiusUbDirect` 与其余七格的代码**一个字节都没动**）。
//
//   动机（结构，**不是**读数）：`RadiusUbDirect` 每条查询都从 `j = 0` 起按 512 lane 全扫，
//   `n = 8192` 时 16 段 × 6 条向量 op，**扫描长度与查询落在域内何处无关**。本臂把点集按 `x0`
//   切成 `nb` 个等宽桶、压实成 UB-CSR（桶内 `j` 升序），查询只扫 `[bLo, bHi]` 这一条**连续**
//   窄带（由 `cw >= r·17/16` 保证 ≤ 3 个桶）⇒ 扫描量从 `alN` 降到 `≈ 3·alN/nb`。
//
//   三条硬约束（题面 / 项目纪律）：
//     ① first-K 是**扫描序**前 K（不是最近 K）⇒ 桶内保持 `j` 升序，跨桶必须按 `j` 三路归并取前 K；
//     ② 未命中槽 `(-1,-1)`、`out` 是 int64、单批无跨批配对（入口已锁死 `bx==1 ∧ by==1`）；
//     ③ 入臂闸与 `RadiusUbDirect` **逐字同构**，所有 fail-closed 都在**任何 UB/GM 输出写之前**
//        ⇒ 任一条不成立都无损退回旧臂（本臂只 return false / return true）。
//
//   ⚠️ 桶号全程在**浮点域**取整（AGENTS §0.5 封了向量 `int ↔ float Cast`，v371 判题 RE）：
//   向量侧只造"整数值浮点"（`±1.5·2^23` 技巧）并用 `CompareScalar(EQ)` 直接比浮点 ⇒ **零 Cast**；
//   标量侧（每查询 2 次）用 6 步二分落成 `int32_t`（全仓无标量 `float→int` 先例，不新开一条）。
//
//   ⚠️ 构建期每个桶要读一次 `GatherMask` 的 selectCnt ⇒ **每桶一次 V→S drain**（`nb <= 32`
//   ⇒ 建表最坏 64 道而非 122 道；查询期已合并成**每查询 1 道**，见 NOTES.md §6）。
//
//   ⚠️ `CompareScalar` 的 `calCount` 必须 **64 对齐**（血统包 L950 / L1197 同一律）；查询期按
//   `cl64 = (cl + 63) & ~63` 发，多出的 <= 63 lane 落在桶尾 / 填充槽 / 尾部哨兵上，
//   标量侧按 `hi` 截断 ⇒ 不参与任何桶的命中集。
//
//   UB 布局（最坏 `alN = 8192` / `nb = 32` ⇒ `CP = 8416`，查询期多读 64 个 float 哨兵
//   ⇒ `CP + 64 = 8480 <= 8640`）：`uEnd = 180 864 B < 188 KB`。
//   时间复用：`uA` = x0 → ixi → (d2+tt)；`uB` = x1 → sid；`uC` = raw/bxT → (位扫描无暂存)；
//   `uD` = ixc → neg → sx0；`uE` = red → sx1 —— 三组**从不同时活**，故 180 864 B 装得下。
__aicore__ inline float RadiusXbRoundTo(float u) {
    //   round-to-nearest(u)，返回**整数值浮点**（|u| < 2^22 时逐位精确，±1.5·2^23 = 12582912）。
    float t = u + 12582912.0f;
    return t - 12582912.0f;
}

__aicore__ inline int32_t RadiusXbIdx(float v) {
    //   `v` 是 [0, 63] 内的整数值浮点 ⇒ 6 步二分落成 int32_t（不做 float→int 强转）。
    int32_t lo = 0;
    int32_t hi = 63;
    while (lo < hi) {
        const int32_t mid = (lo + hi + 1) >> 1;
        if ((float)mid <= v) { lo = mid; } else { hi = mid - 1; }
    }
    return lo;
}

__aicore__ inline int32_t RadiusXbBid(float u, float lo, float hi) {
    //   round + 钳到 [lo, hi] + 二分落 int32_t。`!(x >= lo)` 的写法让 NaN 也落 lo（钳住）。
    float t = RadiusXbRoundTo(u);
    if (!(t >= lo)) { t = lo; }
    if (!(t <= hi)) { t = hi; }
    return RadiusXbIdx(t);
}

template <int DD, bool FP16>
__aicore__ inline bool RadiusC6UbXBand(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                       int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (DD != 2) { return false; }
    if (FP16) { return false; }
    //   入口对齐闸（fail-closed，一个字节都不写）：`DataCopy` 源基址 / `DataCopyPad` 目的基址。
    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }
    if (((reinterpret_cast<uint64_t>(a.o0) & 63u) != 0u) ||
        ((reinterpret_cast<uint64_t>(a.o1) & 63u) != 0u)) { return false; }
    //   严格单批（bx==1 ∧ by==1）⇒ 只有 c6 这一类；其余七格连门都不进。
    if (a.seg || a.bx != 1 || a.by != 1) { return false; }
    if (a.ignSame) { return false; }
    //   毒尾常数 GRID_FAR = 1e30 当"无穷远"用 ⇒ r2 必须显著小于它。
    if (!(a.r > 0.0f) || !(a.r2 < 1.0e29f)) { return false; }
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const int64_t mm = a.m;
    if (n < 512 || n > 8192) { return false; }
    if (kk <= 0 || kk > 32) { return false; }
    if (mm <= 0) { return false; }
    (void)qs0; (void)qs1; (void)a1; (void)b1;
    //   `Process()` 慢路的**接缝调用**（`a0 == b0 == 0`）直接放行：本臂按 `bid/bn` 全局等分，
    //   主调用一次就把本核该写的每个槽写满 ⇒ 接缝调用什么都没欠（同 `RadiusUbDirect`）。
    if (a0 == 0 && b0 == 0) { return true; }
    //   只接 `k % 8 != 0` 档（`k % 8 == 0` 一定走 `Process()` 快路、窗口连续）。
    if ((kk & 7) == 0) { return false; }

    const int32_t kk32 = (int32_t)kk;
    const int32_t kpad = ((kk32 + 7) >> 3) << 3;   // 行跨步：整 32 B
    //   分区粒度 64 B（8 槽）：`qa = 8 / gcd(kk, 8)`，与 `RadiusUbDirect` 同式。
    const int32_t qa = ((kk32 & 3) == 0) ? 2 : (((kk32 & 1) == 0) ? 4 : 8);
    const int64_t bn_u  = a.bn;
    const int64_t bid_u = a.bid;
    if (bn_u <= 0 || bid_u < 0 || bid_u >= bn_u) { return false; }
    if ((mm / bn_u) * (int64_t)kk <= 7) { return false; }
    const int64_t raw0 = mm * bid_u / bn_u;
    const int64_t raw1 = mm * (bid_u + 1) / bn_u;
    int64_t q0 = ((raw0 + qa - 1) / qa) * qa;
    int64_t q1 = ((raw1 + qa - 1) / qa) * qa;
    if (q1 > mm) { q1 = mm; }
    //   本核分区为空 ⇒ true（**绝不**回落旧路：那会把别的核的行再写一遍）。
    if (q1 <= q0) { return true; }
    const int64_t nq = q1 - q0;

    const uint32_t alN = (uint32_t)(((n + 511) / 512) * 512);   // 512 的倍数，<= 8192
    if (alN < 512u) { return false; }

    // ---- UB 偏移表（全部 32 B 对齐；最坏 nb = 32 ⇒ CP = 8416 + 64 尾哨兵 = 8480）----
    constexpr int32_t AU   = 32768;    // alN*4 上界
    constexpr int32_t CU   = 34560;    // CP*4 上界（CP <= 8640）
    const int32_t uA = 0;                    // x0 → ixi → d2[4096] + tt[4096]
    const int32_t uB = uA + AU;              // 32768      x1 → sid[CP]
    const int32_t uC = uB + CU;              // 67328      raw(4096*2)/bxT[alN]
    const int32_t uD = uC + AU;              // 100096     ixc[4096] → neg[alN] → sx0[CP]
    const int32_t uE = uD + CU;              // 134656     red[1024] → sx1[CP]
    const int32_t uMK  = uE + CU;            // 169216     掩码位（17*64 = 1088 <= 1152）
    const int32_t uROWA = uMK + 1152;        // 170368     rowI（int32，GRP×kpad <= 512）
    const int32_t uROWB = uROWA + 2048;      // 172416     rowJ
    const int32_t uMKB  = uROWB + 2048;      // 174464     静态重排掩码
    const int32_t uPK32 = uMKB + 128;        // 174592     压缩后 int32 暂存
    const int32_t uPK64 = uPK32 + 2048;      // 176640     压缩后 int64 暂存
    const int32_t uYI   = uPK64 + 4096;      // 180736     y 分块（GRP×DD）
    const int32_t uEnd  = uYI + 128;         // 180864 < 188 KB
    static_assert(uEnd <= 188 * 1024, "v2036 UB budget violated");

    constexpr int32_t CH  = 4096;   // 点 DMA 分块点数
    constexpr int32_t CHQ = 2048;   // 查询期向量分块点数（d2/tt 各 4096；cl64 <= CHQ）
    constexpr int32_t GRP = 16;     // 每组查询数（压缩掩码按 16 行构造，与血统包一致）

    LocalTensor<float>   x0  (TPosition::VECCALC, uA, (uint32_t)alN);
    LocalTensor<float>   x1  (TPosition::VECCALC, uB, (uint32_t)alN);
    LocalTensor<int32_t> x0i = x0.ReinterpretCast<int32_t>();   // GatherMask 只收 int32_t 张量
    LocalTensor<int32_t> x1i = x1.ReinterpretCast<int32_t>();   // 位拷贝 ⇒ 与 float 视图逐位同一
    LocalTensor<float>   raw (TPosition::VECCALC, uC, (uint32_t)(CH * DD));
    LocalTensor<int32_t> ixc (TPosition::VECCALC, uD, (uint32_t)CH);
    LocalTensor<uint32_t> ixcU = ixc.ReinterpretCast<uint32_t>();
    LocalTensor<float>   bxT (TPosition::VECCALC, uC, (uint32_t)alN);
    LocalTensor<float>   sxAf(TPosition::VECCALC, uD, (uint32_t)(alN + 448));
    LocalTensor<float>   sxBf(TPosition::VECCALC, uE, (uint32_t)(alN + 448));
    LocalTensor<int32_t> sxAi = sxAf.ReinterpretCast<int32_t>();
    LocalTensor<int32_t> sxBi = sxBf.ReinterpretCast<int32_t>();
    LocalTensor<uint8_t> mk  (TPosition::VECCALC, uMK, 1152u);
    LocalTensor<uint32_t> mkU = mk.ReinterpretCast<uint32_t>();
    LocalTensor<int32_t> rowI(TPosition::VECCALC, uROWA, 512u);
    LocalTensor<int32_t> rowJ(TPosition::VECCALC, uROWB, 512u);
    LocalTensor<uint8_t> mkp (TPosition::VECCALC, uMKB, 128u);
    LocalTensor<int32_t> pk32(TPosition::VECCALC, uPK32, 512u);
    LocalTensor<int64_t> pk64(TPosition::VECCALC, uPK64, 512u);
    LocalTensor<float>   yi  (TPosition::VECCALC, uYI, (uint32_t)(GRP * DD));

    // ---- 1. 分块字节偏移表 ixc（`Gather` 解交错用，与血统包逐字同构）----
    {
        for (int32_t j = 0; j < 8; ++j) { ixc.SetValue((uint32_t)j, j * (int32_t)(DD * 4)); }
        PipeBarrier<PIPE_ALL>();
        for (uint32_t sp = 8u; sp < (uint32_t)CH; sp <<= 1) {
            const uint32_t cnt = (((uint32_t)CH - sp) < sp) ? ((uint32_t)CH - sp) : sp;
            const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
            Adds(ixc[sp], ixc, (int32_t)sp * (int32_t)(DD * 4), c8);
            PipeBarrier<PIPE_V>();
        }
        PipeBarrier<PIPE_V>();
    }

    // ---- 2. 点集分块 DMA + 尾部毒化 + `Gather` 解交错 ----
    {
        GlobalTensor<float> gx;
        gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
        for (int64_t base = 0; base < n; base += CH) {
            const int64_t left = n - base;
            const int64_t cnt  = (left < CH) ? left : CH;
            const uint32_t nf  = (uint32_t)(((cnt * DD) + 7) & ~((int64_t)7));
            DataCopy(raw, gx[(uint32_t)(base * DD)], nf);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            if (base + cnt >= n) {
                //   末块：先把 [pf, alN) 投毒成 GRID_FAR，再由本块 Gather 把 [base, n) 覆盖成真值。
                const uint32_t pf  = (uint32_t)((n >> 6) << 6);
                const uint32_t pfl = (uint32_t)(alN - pf);
                if (pfl > 0u) {
                    Duplicate(x0[pf], GRID_FAR, pfl);
                    Duplicate(x1[pf], GRID_FAR, pfl);
                    PipeBarrier<PIPE_V>();
                }
            }
            Gather(x0[(uint32_t)base], raw, ixcU, 0u, (uint32_t)cnt);
            Gather(x1[(uint32_t)base], raw, ixcU, 4u, (uint32_t)cnt);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);
            WaitFlag<HardEvent::V_MTE2>(0);
        }
        //   ixc / raw 到此死亡；下面 neg / bxT 复用它们的 UB ⇒ 排干 V 与 MTE2。
        PipeBarrier<PIPE_ALL>();
    }

    // ---- 3. minX / maxX：向量归约（禁 `Cast`；`ReduceMin` 在 shim / 真机都无此口）----
    //   `WholeReduceMax` 计数形态按 repeat 落值，落点步长在不同机型上是 2 或 8 个元素
    //   ⇒ **两种落点都读一遍取最大**，未落点的槽预填 `-3e38`（最小的 float 量级，永不胜出）。
    //   只归约 `n64 = (n>>6)<<6` 段（毒尾 `[n, alN)` 是 +1e30，会污染 max）；`[n64, n)` 用标量补。
    const uint32_t n64  = (uint32_t)((n >> 6) << 6);   // n >= 512 ⇒ n64 >= 512
    const uint8_t  reps = (uint8_t)(n64 >> 6);         // <= 128
    LocalTensor<float> neg(TPosition::VECCALC, uD, (uint32_t)n64);
    LocalTensor<float> red(TPosition::VECCALC, uE, 1024u);
    float vmax = -3.0e38f;
    float vmaxNeg = -3.0e38f;
    {
        Muls(neg, x0, -1.0f, n64);
        PipeBarrier<PIPE_V>();
        Duplicate(red, -3.0e38f, 1024u);
        PipeBarrier<PIPE_V>();
        WholeReduceMax(red, x0, uint64_t(64), reps, 1, 1, 8);
        PipeBarrier<PIPE_ALL>();
        for (uint32_t r = 0; r < (uint32_t)reps; ++r) {
            const float a8 = red.GetValue(r * 8u);
            const float a2 = red.GetValue(r * 2u);
            if (a8 > vmax) { vmax = a8; }
            if (a2 > vmax) { vmax = a2; }
        }
        Duplicate(red, -3.0e38f, 1024u);
        PipeBarrier<PIPE_V>();
        WholeReduceMax(red, neg, uint64_t(64), reps, 1, 1, 8);
        PipeBarrier<PIPE_ALL>();
        for (uint32_t r = 0; r < (uint32_t)reps; ++r) {
            const float b8 = red.GetValue(r * 8u);
            const float b2 = red.GetValue(r * 2u);
            if (b8 > vmaxNeg) { vmaxNeg = b8; }
            if (b2 > vmaxNeg) { vmaxNeg = b2; }
        }
        PipeBarrier<PIPE_ALL>();
    }
    float maxX = vmax;
    float minX = -vmaxNeg;
    for (int64_t j = (int64_t)n64; j < n; ++j) {
        const float v = x0.GetValue((uint32_t)j);
        if (v < minX) { minX = v; }
        if (v > maxX) { maxX = v; }
    }
    const float span = maxX - minX;
    //   ===== fail-closed 五道（此处仍**未写任何 GM** ⇒ 无损退回 `RadiusUbDirect`）=====
    if (!(span > 0.0f)) { return false; }            // 含 NaN / 全同值 / 退化共线
    if (!(span >= 1.0e-20f)) { return false; }       // 太小 ⇒ invCW 溢出、桶退化
    if (!(span <= 1.0e19f)) { return false; }        // 非有限值 / 域过大
    if (!(2.0f * a.r < span * 0.5f)) { return false; }   // 带宽 >= 半个域 ⇒ 剪枝失效
    //   cw = max(r, span/64) · 17/16：`cw >= r` 保证带 ≤ 3 桶；×17/16 使 |u(x)−u(qx)| ≤ 15/16 < 1
    //   ⇒ round-half-even 的半值边界异常也撑不到 4 桶（证明见 NOTES.md §4）。
    float cw = a.r;
    {
        const float cwMin = span * (1.0f / 64.0f);
        if (cwMin > cw) { cw = cwMin; }
    }
    cw = cw * 1.0625f;
    if (!(cw > 0.0f) || !(cw < 1.0e36f)) { return false; }
    const float invCW = 1.0f / cw;
    if (!(invCW > 0.0f) || !(invCW < 3.0e37f)) { return false; }
    //   nb = clamp(ceil(span/cw), 1, 32)：二分 5 步在浮点域取 ceil（不做 float→int 强转）。
    //   上限 32（而非 64）：建表是 O(nb·n) 的 2 遍 `CompareScalar(alN)` + `GatherMask(alN)`，
    //   而查询期只扫 3/nb 的点 ⇒ nb 翻倍只把建表翻倍、查询只少一半。
    int32_t nb = 32;
    {
        const float qq = span * invCW;
        int32_t lo2 = 1;
        int32_t hi2 = 32;
        while (lo2 < hi2) {
            const int32_t mid = (lo2 + hi2) >> 1;
            if ((float)mid >= qq) { hi2 = mid; } else { lo2 = mid + 1; }
        }
        nb = lo2;
    }
    if (nb < 1) { nb = 1; }
    if (nb > 32) { nb = 32; }
    if (nb <= 4) { return false; }   // 桶太少 ⇒ 剪枝无意义、构建纯亏，退回旧臂
    const float nbF = (float)(int32_t)(nb - 1);

    // ---- 4. 逐点桶号 bf = clamp(round((x0 − minX)·invCW), 0, nb−1)（全程浮点域）----
    {
        Adds(bxT, x0, -minX, alN);
        PipeBarrier<PIPE_V>();
        Muls(bxT, bxT, invCW, alN);
        PipeBarrier<PIPE_V>();
        Adds(bxT, bxT, 12582912.0f, alN);
        PipeBarrier<PIPE_V>();
        Adds(bxT, bxT, -12582912.0f, alN);
        PipeBarrier<PIPE_V>();
        Maxs(bxT, bxT, 0.0f, alN);
        PipeBarrier<PIPE_V>();
        Mins(bxT, bxT, nbF, alN);
        PipeBarrier<PIPE_V>();
    }
    //   桶容量 CP = alN + 7·nb（每桶补齐 <= 7）：nb <= 32 ⇒ CP <= 8192 + 224 = 8416。
    //   查询期按 64 对齐多读 <= 63 lane ⇒ 末桶可读到 CP + 63：尾部必须多留 64 个 float。
    int32_t CP = (int32_t)alN + 7 * nb;
    CP = (CP + 7) & ~7;
    if (CP + 64 > 8640) { return false; }
    //   整槽先铺 GRID_FAR 哨兵 ⇒ 补齐槽永不命中（且让每个落点 32 B 对齐）。
    Duplicate(sxAf, GRID_FAR, (uint32_t)CP);
    PipeBarrier<PIPE_V>();
    Duplicate(sxBf, GRID_FAR, (uint32_t)CP);
    PipeBarrier<PIPE_V>();

    // ---- 5. 逐桶压实 x0 / x1（一次 CompareScalar + 两次 GatherMask，计数直接取 selectCnt）----
    int32_t bOff[34];
    {
        int32_t cur = 0;
        for (int32_t b = 0; b < nb; ++b) {
            CompareScalar(mk, bxT, (float)b, CMPMODE::EQ, alN);
            PipeBarrier<PIPE_V>();
            bOff[b] = cur;
            uint64_t sv = 0;
            GatherMask(sxAi[cur], x0i, mkU, true, alN, {1, 1, 0, 0}, sv);
            GatherMask(sxBi[cur], x1i, mkU, true, alN, {1, 1, 0, 0}, sv);
            PipeBarrier<PIPE_ALL>();              // V→S：读计数（本包最贵的一次 drain）
            const int32_t cb = (int32_t)sv;
            cur += ((cb + 7) & ~7);               // 8 的倍数 ⇒ 每个落点 32 B 对齐
        }
        bOff[nb] = cur;
    }

    // ---- 6. 恒等表 ixi（落 uA：x0 已死）+ 逐桶压实点号 j → sid（落 uB：x1 已死）----
    //   `sid` 与 `sxA`/`sxB` 用**同一张掩码、同一套 bOff** ⇒ 三者第 k 个元素必是同一点。
    LocalTensor<int32_t> ixi(TPosition::VECCALC, uA, (uint32_t)alN);
    {
        for (int32_t j = 0; j < 8; ++j) { ixi.SetValue((uint32_t)j, j); }
        PipeBarrier<PIPE_ALL>();
        for (uint32_t sp = 8u; sp < alN; sp <<= 1) {
            const uint32_t cnt = ((alN - sp) < sp) ? (alN - sp) : sp;
            const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
            Adds(ixi[sp], ixi, (int32_t)sp, c8);
            PipeBarrier<PIPE_V>();
        }
        PipeBarrier<PIPE_V>();
    }
    LocalTensor<int32_t> sid(TPosition::VECCALC, uB, (uint32_t)(alN + 448));
    {
        Duplicate(sid, (int32_t)-1, (uint32_t)CP);
        PipeBarrier<PIPE_V>();
        for (int32_t b = 0; b < nb; ++b) {
            CompareScalar(mk, bxT, (float)b, CMPMODE::EQ, alN);
            PipeBarrier<PIPE_V>();
            uint64_t sv = 0;
            GatherMask(sid[bOff[b]], ixi, mkU, true, alN, {1, 1, 0, 0}, sv);
            PipeBarrier<PIPE_V>();                // 计数不用 ⇒ 无须 V→S
        }
        PipeBarrier<PIPE_ALL>();                  // bxT 到此死亡
    }

    // ---- 7. 查询期暂存：uA = d2[4096] + tt[4096] ----
    LocalTensor<float> d2(TPosition::VECCALC, uA, 4096u);
    LocalTensor<float> tt(TPosition::VECCALC, uA + 16384, 4096u);

    // ---- 8. 静态重排掩码（GRP×kpad 位全 1，每行尾部 gap 位按**字节归属**精确清零）----
    if (kpad != kk32) {
        Duplicate(mkp.ReinterpretCast<int32_t>(), (int32_t)-1, 32u);
        PipeBarrier<PIPE_ALL>();
        for (int32_t r = 0; r < GRP; ++r) {
            for (int32_t t = (r * kpad + kk32); t < (r * kpad + kpad); ++t) {
                const uint32_t b = (uint32_t)(t >> 3);
                uint8_t v = mkp.GetValue(b);
                v = (uint8_t)(v & (uint8_t)(~((uint32_t)1u << (uint32_t)(t & 7))));
                mkp.SetValue(b, v);
            }
        }
        PipeBarrier<PIPE_ALL>();
    }

    // ---- 9. 逐组（GRP 条查询）滚动：y 分块 DMA → 三段窄带扫描 → 三路归并 → 压缩落盘 ----
    int32_t hj[96];       // 3 桶 × 每桶最多 kk(<=32) 个升序点号
    int32_t cnt3[3];
    for (int64_t gb = 0; gb < nq; gb += GRP) {
        const int64_t qg = q0 + gb;
        const int64_t gn = ((nq - gb) < GRP) ? (nq - gb) : GRP;
        {
            //   `DataCopy` 要求 GM 基址 32 B 对齐、长度 8 元素倍数；否则退回逐点标量填。
            const uint32_t nf = (uint32_t)(((gn * DD) + 7) & ~((int64_t)7));
            if (((reinterpret_cast<uint64_t>(a.y) & 31u) == 0u) && (((qg * DD) & 7) == 0)) {
                GlobalTensor<float> gy;
                gy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
                DataCopy(yi, gy[(uint32_t)(qg * DD)], nf);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                PipeBarrier<PIPE_ALL>();
            } else {
                for (int64_t t = 0; t < gn; ++t) {
                    float y0v = 0.0f, y1v = 0.0f, y2v = 0.0f;
                    RadiusLoadPoint<2, false>(a.y, qg + t, y0v, y1v, y2v);
                    yi.SetValue((uint32_t)(t * DD), y0v);
                    yi.SetValue((uint32_t)(t * DD + 1), y1v);
                }
                PipeBarrier<PIPE_ALL>();
            }
        }
        //   行缓冲整组预填 `-1`（未命中槽位与行内 gap 都靠它）。
        Duplicate(rowI, (int32_t)-1, (uint32_t)(gn * kpad));
        Duplicate(rowJ, (int32_t)-1, (uint32_t)(gn * kpad));
        PipeBarrier<PIPE_V>();

        for (int32_t t = 0; t < (int32_t)gn; ++t) {
            const float yy0 = yi.GetValue((uint32_t)(t * DD));
            const float yy1 = yi.GetValue((uint32_t)(t * DD + 1));
            //   查询覆盖带 → 桶区间。[bLo, bHi] 是**保守**上界（±1 桶 + eps），round 单调
            //   ⇒ 任何命中点的桶号必落在区间内（证明见 NOTES.md §4）。
            const float ay0 = (yy0 < 0.0f) ? -yy0 : yy0;
            const float eps = span * 1.0e-5f + (ay0 + a.r) * 1.0e-6f + 1.0e-30f;
            const float rlo = a.r + eps;
            const int32_t bLo = RadiusXbBid((yy0 - rlo - minX) * invCW, 0.0f, nbF);
            const int32_t bHi = RadiusXbBid((yy0 + rlo - minX) * invCW, 0.0f, nbF);
            for (int32_t s = 0; s < 3; ++s) { cnt3[s] = 0; }
            //   ===== 三桶合并成一段**连续扫**：桶 b 的点在 sxA/sxB/sid 里物理连续
            //   ⇒ 一次 [bOff[bLo], bOff[bHi+1]) 长向量算完距离与掩码，**每查询只 1 次 V→S**（原来每桶 1 次）。
            //   桶界用 `bOff` 差在标量侧切回来 ⇒ 桶间 0~7 个填充槽与下一桶的真实点
            //   都不会被算进任何桶（并非靠"尾部恰好是毒值"）。
            const int32_t sB  = bOff[bLo];
            const int32_t tot = bOff[bHi + 1] - sB;
            const int32_t ns  = bHi - bLo;              // 0 / 1 / 2
            const int32_t nwB = ns + 1;
            int32_t off = 0;
            while (off < tot) {
                int32_t cl = tot - off;
                if (cl > CHQ) { cl = CHQ; }
                //   `CompareScalar` 的 `calCount` 必须 64 对齐（血统包 L950 / L1197 同一律）。
                //   多出的 <= 63 lane 落在桶尾 / 填充槽 / 尾部哨兵上；下面按 `hi` 截断 ⇒ 不参与。
                const int32_t cl64 = (cl + 63) & ~63;
                const uint32_t clu = (uint32_t)cl64;
                //   ===== 与 `RadiusUbDirect` **逐位同构**的算术链（同算子、同顺序、同 float 值）=====
                Adds(d2, sxAf[(uint32_t)(sB + off)], -yy0, clu);
                PipeBarrier<PIPE_V>();
                Mul(d2, d2, d2, clu);
                PipeBarrier<PIPE_V>();
                Adds(tt, sxBf[(uint32_t)(sB + off)], -yy1, clu);
                PipeBarrier<PIPE_V>();
                Mul(tt, tt, tt, clu);
                PipeBarrier<PIPE_V>();
                Add(d2, d2, tt, clu);
                PipeBarrier<PIPE_V>();
                //   整块一张掩码落 mk[0]（<= CHQ 位 = 256 B <= 1152 B），不再 512 位一段拼接。
                CompareScalar(mk, d2, a.r2, CMPMODE::LE, clu);
                PipeBarrier<PIPE_V>();
                PipeBarrier<PIPE_ALL>();             // V→S：下面按字读掩码位（每查询 1 道）
                for (int32_t s = 0; s < nwB; ++s) {
                    if (cnt3[s] >= kk32) { continue; }         // 本桶已够 kk 个
                    int32_t lo = bOff[bLo + s] - sB - off;
                    int32_t hi = bOff[bLo + s + 1] - sB - off;
                    if (lo < 0) { lo = 0; }
                    if (hi > cl) { hi = cl; }
                    if (lo >= hi) { continue; }                // 本块与本桶不相交
                    //   位扫描：掩码 LSB-first（v653 判题证实）；桶内 `j` 严格升序、块序亦升序
                    //   ⇒ 顺序取前 kk 个就是**本桶的 first-K**（跨桶再交给三路归并）；
                    //   跨块时 `taken` 累计下去 ⇒ 顺序不变。
                    int32_t taken = cnt3[s];
                    const int32_t wh = (hi + 31) >> 5;
                    for (int32_t w = (lo >> 5); w < wh; ++w) {
                        const uint32_t mw = mkU.GetValue((uint32_t)w);
                        if (mw == 0u) { continue; }
                        for (int32_t p = 0; p < 32; ++p) {
                            if ((mw & (1u << (uint32_t)p)) == 0u) { continue; }
                            const int32_t pos = (w << 5) + p;
                            if (pos < lo) { continue; }
                            if (pos >= hi) { break; }
                            hj[s * 32 + taken] = sid.GetValue((uint32_t)(sB + off + pos));
                            ++taken;
                            if (taken >= kk32) { break; }
                        }
                        if (taken >= kk32) { break; }
                    }
                    cnt3[s] = taken;
                }
                off += cl;
            }
            //   ---- 三路归并（三路各自 `j` 升序、且三路值域互不相同）只取前 <= kk 个 ----
            int32_t i0 = 0, i1 = 0, i2 = 0, out = 0;
            const uint32_t rof = (uint32_t)(t * kpad);
            while (out < kk32) {
                int32_t bj = -1;
                int32_t src = -1;
                if (i0 < cnt3[0]) { bj = hj[i0]; src = 0; }
                if (i1 < cnt3[1]) { const int32_t v = hj[32 + i1]; if (src < 0 || v < bj) { bj = v; src = 1; } }
                if (i2 < cnt3[2]) { const int32_t v = hj[64 + i2]; if (src < 0 || v < bj) { bj = v; src = 2; } }
                if (src < 0) { break; }
                if (src == 0) { ++i0; } else if (src == 1) { ++i1; } else { ++i2; }
                rowI.SetValue(rof + (uint32_t)out, (int32_t)(qg + (int64_t)t));
                rowJ.SetValue(rof + (uint32_t)out, bj);
                ++out;
            }
        }
        // S（`SetValue`/`GetValue`）→ V（`GatherMask`/`Cast`）
        PipeBarrier<PIPE_ALL>();

        // ---- 10. 压缩 + 落盘：本组 gn 行（每行 kpad 槽，前 kk 槽有效），与血统包逐字同构 ----
        const uint32_t gtot = (uint32_t)(gn * kk);
        const uint32_t gdma = (uint32_t)((gtot >> 2) << 2);
        const uint32_t gdma8 = (gdma + 7u) & ~7u;
        if (gdma > 0u) {
            PipeBarrier<PIPE_ALL>();
            if (kpad == kk32) {
                Cast(pk64, rowI, RoundMode::CAST_NONE, (int32_t)gdma8);
            } else {
                uint64_t svp = 0;
                GatherMask(pk32, rowI, mkp.ReinterpretCast<uint32_t>(), true, (uint32_t)(gn * kpad),
                           {1, 1, 0, 0}, svp);
                PipeBarrier<PIPE_V>();
                Cast(pk64, pk32, RoundMode::CAST_NONE, (int32_t)gdma8);
            }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);        // Cast(V) → DataCopyPad(MTE3) 必须显式事件
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g0;
                g0.SetGlobalBuffer(a.o0);
                DataCopyPad(g0[(uint32_t)(qg * kk)], pk64, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            }
            SetFlag<HardEvent::MTE3_V>(0);        // pk64 的 WAR：下一次 Cast 必须等本次搬运读完
            WaitFlag<HardEvent::MTE3_V>(0);
            PipeBarrier<PIPE_ALL>();
            if (kpad == kk32) {
                Cast(pk64, rowJ, RoundMode::CAST_NONE, (int32_t)gdma8);
            } else {
                uint64_t svp2 = 0;
                GatherMask(pk32, rowJ, mkp.ReinterpretCast<uint32_t>(), true, (uint32_t)(gn * kpad),
                           {1, 1, 0, 0}, svp2);
                PipeBarrier<PIPE_V>();
                Cast(pk64, pk32, RoundMode::CAST_NONE, (int32_t)gdma8);
            }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g1;
                g1.SetGlobalBuffer(a.o1);
                DataCopyPad(g1[(uint32_t)(qg * kk)], pk64, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            }
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
        // 尾槽（仅最后一个核被钳到 m 时可能非空，<= 3 槽）：标量补
        if (gdma < gtot) {
            PipeBarrier<PIPE_ALL>();
            for (uint32_t s = gdma; s < gtot; ++s) {
                const int32_t r = (int32_t)(s / (uint32_t)kk);
                const int32_t t2 = (int32_t)(s % (uint32_t)kk);
                __gm__ int64_t *p0 = a.o0 + (qg * kk + (int64_t)s);
                __gm__ int64_t *p1 = a.o1 + (qg * kk + (int64_t)s);
                *p0 = (int64_t)rowI.GetValue((uint32_t)(r * kpad + t2));
                *p1 = (int64_t)rowJ.GetValue((uint32_t)(r * kpad + t2));
            }
        }
    }
    return true;
}
'''
