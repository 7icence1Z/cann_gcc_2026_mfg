#!/bin/bash
# r6_1008 — upload chunk 8 (op_kernel/radius.cpp)
set +e
P=/workspace/dsh/c6/proj
mkdir -p $P/op_host $P/op_kernel
cat >> $P/op_kernel/radius.cpp <<'EEOF_r6_1008'
enum { P6_TCH = 2048 };
// [v379 · 填充率门] 每查询空槽数达到这个门槛才值得为它发 DMA。
//   净收益 = gap·C_SCALAR − (2·D_FIX + pad·C_SCALAR)，取 C_SCALAR = 35.5 cyc/(查询·槽)、
//   D_FIX ≈ 80 cyc/发、pad ≤ 6 槽 ⇒ gap > (160 + 213)/35.5 ≈ 10.5 ⇒ 取 11（向上圆整，留余量）。
//   ⇒ 盈亏平衡填充率 = (kk − 11)/kk：kk=64 → 82.8 %、kk=128 → 91.4 %。
//     填充率**高于**它（空槽 < 11）走标量更便宜；**低于**它（空槽 ≥ 11）铺底更便宜。
enum { P6_GAP = 11 };

template <int DD>
struct GrdChunk {
    // [v342 · 第 148 炮] 块宽回到 **2048** —— 这是 v332 第 140/144 炮真机 8/8 Pass 跑过的宽度。
    //   第 147 炮（`NB` = 4864/3840）在用例 3 读 `ACL error 507035`（vector core exception）。
    //   该发的调用形态与 v332 逐字同形，唯二超出的量都由块宽带来：
    //     ① `Gather` 字节偏移上限：4864/3840 ⇒ 38904 / 46068 B；**已证上限 = 2047*12 = 24564 B**（v332 NB=2048）。
    //     ② UB 峰值：164608 B；v332 同结构约 74 KB。
    //   ⇒ 一回退同时消掉两条，且**只改这一个数**（其余逐字不动），保证真机读数可归因。
    enum { NB = 2048 };
    enum { UNIT = NRC_GM_PLANE ? 1 : (DD * 4) };   // 索引表一项 = 几个 float
};

// [v361] `FP16` 是编译期常量：块载入那一段按它二选一，其余逐字同 fp32 版。
template <int DD, bool FP16>
__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t NB  = (int64_t)GrdChunk<DD>::NB;
    const int64_t QM  = GRID_QMAX;
    const int64_t n   = a.n;
    const int64_t kk  = a.k;
    const bool canScan = (a.r > 0.0f) || (a.r2 > 0.0f);

    // ---- UB 静态布局（起点一律 64 元素 = 256 B 对齐：CompareScalar 的 count 必须 64 对齐）----
    uint32_t cur = 0u;
    const uint32_t LV_MK = (uint32_t)((((NB / 8) + 32) + 31) / 32 * 32);   // 掩码字节数（按 32 B 取整）
    const uint32_t oMK  = cur; cur = ((cur + LV_MK + 63u) & ~63u);
    const uint32_t oC0  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oC1  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oC2  = cur; cur = ((cur + (uint32_t)((DD == 3 ? NB : 1) * 4) + 63u) & ~63u);
    const uint32_t oD2  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oTT  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);
    const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);   // 恒等表 ixs（两路都用）
    const uint32_t oIXB = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * 4)) + 63u) & ~63u);  // 字节偏移表 ix（仅 B 路）
    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * DD * 4)) + 63u) & ~63u);
    // [v361] fp16 原始交错平面 NB*DD*2 B。**只在 FP16 实体化里占空间**：
    //   fp32 实体化时 oRAWH = oQY0 且长度 0 ⇒ ubEnd 与基线逐字节相同（c3–c6 的 UB 布局不动）。
    const uint32_t oRAWH = cur; cur = ((cur + (uint32_t)((FP16 && !NRC_GM_PLANE) ? (NB * DD * 2) : 0) + 63u) & ~63u);
    const uint32_t oQY0 = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQY1 = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQY2 = cur; cur = ((cur + (uint32_t)((DD == 3 ? QM : 1) * 4) + 63u) & ~63u);
    const uint32_t oQCT = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    // [v375 · P6] 空槽铺底 DMA 的源缓冲（整段 -1）。**追加在末尾**：上面每个槽的偏移一字不动
    //   ⇒ 其余 7 格的 UB 布局零位移（AGENTS §5 第 5 条）。
    const uint32_t oTAIL = cur; cur = ((cur + (uint32_t)(P6_TCH * 8) + 63u) & ~63u);
    const uint32_t ubEnd = cur;
    // 静态闸：UB 预算 196608 B。实算（伪 UB 逐字节账，g_ub_max 实测同值）：
    //   默认 0 路 DD=2 NB=4864 → 164608 B (83.7%) / DD=3 NB=3840 → 164352 B (83.6%)
    //   备选 1 路 DD=2 NB=8192 → 173248 B (88.1%) / DD=3 NB=6912 → 177024 B (90.0%)
    //   超 188 KB 直接交回门控全扫（宁可慢，不越界）；**此闸在任何写之前**。
    if (ubEnd > (188u * 1024u)) { return false; }

    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, oMK,  LV_MK);
    LocalTensor<float>    c0  (TPosition::VECCALC, oC0,  (uint32_t)NB);
    LocalTensor<float>    c1  (TPosition::VECCALC, oC1,  (uint32_t)NB);
    LocalTensor<float>    c2  (TPosition::VECCALC, oC2,  (uint32_t)(DD == 3 ? NB : 1));
    LocalTensor<float>    d2  (TPosition::VECCALC, oD2,  (uint32_t)NB);
    LocalTensor<float>    tt  (TPosition::VECCALC, oTT,  (uint32_t)NB);
    LocalTensor<int32_t>  sel (TPosition::VECCALC, oTT,  (uint32_t)NB);   // GatherMask 落点（int32；复用 tt：不交叠 src）
    LocalTensor<int32_t>  ixs (TPosition::VECCALC, oIX,  (uint32_t)NB);   // 恒等表 ixs[e]=e（GatherMask 的 src，int32）
#if !NRC_GM_PLANE
    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIXB, (uint32_t)NB);   // 字节偏移 e*(DD*4)（Gather 用；uint32 是第 140/144 炮证过的形态）
#endif
#if !NRC_GM_PLANE
    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(NB * DD));
    // [v361] fp16 侧：长度在 fp32 实体化里是 1 且与 oQY0 同址，但那段代码不会被编译进来。
    LocalTensor<half>     rawH(TPosition::VECCALC, oRAWH, (uint32_t)((FP16 && !NRC_GM_PLANE) ? (NB * DD) : 1));
#endif
    LocalTensor<float>    qy0 (TPosition::VECCALC, oQY0, (uint32_t)QM);
    LocalTensor<float>    qy1 (TPosition::VECCALC, oQY1, (uint32_t)QM);
    LocalTensor<float>    qy2 (TPosition::VECCALC, oQY2, (uint32_t)(DD == 3 ? QM : 1));
    LocalTensor<uint32_t> qct (TPosition::VECCALC, oQCT, (uint32_t)QM);
    LocalTensor<uint32_t> qfl (TPosition::VECCALC, oQFL, (uint32_t)QM);

    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);
    // [v361] fp16 侧的 GM 视图（每次调用只有一次指针赋值，无搬运）
    GlobalTensor<half> gxh;
    gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));

    // [v350 · 第 150 炮 A] **摘掉「探针 1」整块**：它在进函数时无条件执行，且是全文件唯一
    //   拿 `GatherMask` 做"数数"试验的地方（两次、固定 64/32 长度）。探针要测的"掩码字内位序"
    //   现在用不着了 —— 自剔除改成取出时逐槽跳过（D 段），完全不碰掩码。

    // ---- 探针 2（仅 plane 模式）：strided DataCopyPad（blockLen = 4 B）的语义自检 ----
    //   A 路唯一的语义风险就是"blockLen = 4、srcStride = (DD-1)*4"到底按不按预期搬。
    //   拿前 8 个点与 GM 真值逐元素比；不一致 ⇒ **当场交回老路**（NOTES §7 的 RE 归因链）。
#if NRC_GM_PLANE
    if (n >= 8) {
        DataCopyExtParams cpp;
        cpp.blockCount = (uint16_t)8u; cpp.blockLen = 4u;
        cpp.srcStride = (uint32_t)((DD - 1) * 4); cpp.dstStride = 0u; cpp.rsv = 0u;
        DataCopyPadExtParams<float> ppp;
        ppp.isPad = false; ppp.leftPadding = 0u; ppp.rightPadding = 0u; ppp.paddingValue = 0.0f;
        DataCopyPad(c0, gx[0], cpp, ppp);
        DataCopyPad(c1, gx[1], cpp, ppp);
        if (DD == 3) { DataCopyPad(c2, gx[2], cpp, ppp); }
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        bool ok = true;
        for (uint32_t e = 0; e < 8u; ++e) {
            if (c0.GetValue(e) != xgp[e * (uint32_t)DD + 0u]) { ok = false; }
            if (c1.GetValue(e) != xgp[e * (uint32_t)DD + 1u]) { ok = false; }
            if (DD == 3) {
                if (c2.GetValue(e) != xgp[e * (uint32_t)DD + 2u]) { ok = false; }
            }
        }
        if (!ok) { return false; }
    }
#endif

    // ---- 索引表：A = 本地下标（GatherMask 落点直接是块内偏移）；B = 字节偏移（Gather 拆平面用）----
    // 恒等表（两路都用，int32 —— 与官方同题 kernel indexXTensor 和本仓 v344 真机形态一致）
    // [v355] **摘掉顶层 `CreateVecIndex`**：`GatherMask` 已在 v352 里摘掉 ⇒ `ixs` 没有消费者，
    //   这行是纯死代码，却是本包内层里最后一个**真机从未执行过**的 API（v332 L562 自认不敢赌、
    //   v344 的 L1370 在死分支里）。摘掉后内层只剩 v332 8/8 验过的形态 + `CompareScalar`。
    //   槽位 `oIX`（NB*4 B）保留不删：动布局会一次性改变所有槽的地址 ⇒ 多一个变数。
// ===== [v373 · 第 161 炮] 造表只造**会被读到**的项（本炮唯一变量）=====
    // 可证性：L1097-1099 `valid = min(n-nbase, NB)`、`nvu = valid` ⇒ 任何块的 nvu <= min(n, NB)；
    //   两张表的读点只有 `Gather(...,nvu)`（L1121-1123，拆平面）与 `GatherMask(...,nvu)`（L1170，命中压实）
    //   ⇒ 读到的下标恒 < min(n, NB)。n >= NB 时 ntab == NB ⇒ 与原循环界逐字相同（精确 no-op）。
    // 账单：建表在分块循环**之前**，是每核一次性开销（2 x NB 次标量 SetValue）；
    //   n < NB 的格子上少造 (NB-n) x 2 次。c8 是固定开销格，若其 n < 2048 收益显著。
    const uint32_t ntab = (uint32_t)((n < NB) ? n : NB);

#if !NRC_GM_PLANE
    // 字节偏移表（只给 Gather 用；**保持 uint32**，这是第 140/144 炮真机证过的形态，不并为 int32）
    for (uint32_t e = 0; e < ntab; ++e) {
        ix.SetValue(e, e * (uint32_t)(DD * 4));
    }
#endif
    PipeBarrier<PIPE_ALL>();
    // [v358] 恒等表 ixs[e] = e（GatherMask 的 src）。标量建表 = v327 的真机形态；
    //   一次性、每核 2048 次 SetValue，相对稠密扫的 M·n 成本可忽略。
    for (uint32_t e = 0; e < ntab; ++e) { ixs.SetValue(e, (int32_t)e); }

    // ===== [v375 · P6] 空槽 (-1,-1) 收尾：逐槽标量 GM 写 ⇒ 本核槽段一次性 DMA 铺底 =====
    // 病根（真机实测，build/research/speed2/c6.md §1）：空槽收尾是**逐槽标量 GM 写**
    //   （≈34 cycle/槽/查询），基线 K=4→63 时长 301.7→883.1 µs **严格线性 +9.9 µs/槽**（n=2048, m=20000）
    //   ⇒ K=32、命中 3/查询时它占全部时间 ~47%。
    // 做法：本核**自己那批查询**的槽段先整体铺 -1，命中槽由后面的标量写覆盖，删掉逐槽收尾。
    // ⚠ 三个必须踩住的坑（本炮第一版全部踩中）：
    //   ① 快路（off==0 && k&7==0，L1536-1551）把 a*/b* 写成**整条行 [0,e)** 而不是本核份额；
    //      照抄 a*/b* 会让 40 个核各铺一遍全表 = 写放大 40× + 写-写踩踏（实测 m=75 时 mis=2）。
    //      ⇒ 份额取**交集** [max(a*,qs0*kk), min(b*,qs1*kk))。慢路的 a*/b* 本身带 ≤7 槽余量，
    //      取交后恰好等于本核查询区间，语义不变（余量那几槽由邻核负责，原本就重叠覆盖）。
    //   ② 32 B 写粒度（AGENTS §4 第 1 条）：段两端按**绝对字节地址**吸附到 32 B 网格，
    //      网格外 ≤3 槽/端用标量 RadiusPut 补（每核总量 ≤12 槽，可忽略）。
    //   ③ K>=64 的三格（c3/c4/c5）命中稠密 ⇒ 铺底会把命中槽白写一遍（实测 hits~40 慢 14.5%）
    //      ⇒ 门控 `kk < 64` fail-closed 回逐槽标量。
    // 原语形态逐字抄第 162 炮 v372-burstsink L1357-1373（真机 8/8 Pass）：
    //   `SetFlag<S_MTE3>` → `DataCopyPad(GlobalTensor<int64_t>[slot], LocalTensor<int64_t>, cp)` → `SetFlag<MTE3_S>`。
    bool p6Tail = true;
    {
        const uint64_t pb0 = reinterpret_cast<uint64_t>(a.o0);
        const uint64_t pb1 = reinterpret_cast<uint64_t>(a.o1);
        const int64_t qlo = qs0 * kk;
        const int64_t qhi = qs1 * kk;
        int64_t l0 = (a0 > qlo) ? a0 : qlo;
        int64_t h0 = (b0 < qhi) ? b0 : qhi;
        int64_t l1 = (a1 > qlo) ? a1 : qlo;
        int64_t h1 = (b1 < qhi) ? b1 : qhi;
        // 吸附到 32 B 网格（网格外留给标量补边）
        int64_t g0h = l0; int64_t g0t = h0;
        int64_t g1h = l1; int64_t g1t = h1;
        if (h0 > l0) {
            const uint32_t o0b = (uint32_t)((pb0 + (uint64_t)(l0 * 8)) & 31u) >> 3;
            g0h = l0 + (int64_t)((4u - o0b) & 3u);
            g0t = h0 - (int64_t)(((uint32_t)((pb0 + (uint64_t)(h0 * 8)) & 31u)) >> 3);
            if (g0t - g0h < 4) { g0h = l0; g0t = l0; }        // 段太短 ⇒ 整段走标量
        } else { g0h = l0; g0t = l0; }
        if (h1 > l1) {
            const uint32_t o1b = (uint32_t)((pb1 + (uint64_t)(l1 * 8)) & 31u) >> 3;
            g1h = l1 + (int64_t)((4u - o1b) & 3u);
            g1t = h1 - (int64_t)(((uint32_t)((pb1 + (uint64_t)(h1 * 8)) & 31u)) >> 3);
            if (g1t - g1h < 4) { g1h = l1; g1t = l1; }
        } else { g1h = l1; g1t = l1; }
        // [v379-payload门控] 本核最长段 ≥ P6_MIN 槽才走 DMA 铺底，否则整段回落标量。
        //   真机实测（三条独立路径，同一结论）：写端 DMA 的**固定成本 ~1–1.5 µs 是延迟受限**，
        //   而标量存储在 212 条量级上可流水的 ~12 ns/条 ⇒ payload 小的时候 DMA 净亏。
        //   · writeend 运行 4（逐查询 pad）在 c1 形状 +1.06…+2.50 µs，20–29/30 同号 ⇒ 负
        //   · writeend 运行 5（整块预铺 2 次 pad）同样 +0.08…+3.44 µs ⇒ 负
        //   · 本包 P2（c6 dense）1.007× ⇒ 不亏是因为 m_c=500，不是 payload 小
        //   c1/c7 每核输出仅 1.9 KB（m·K=2400 槽 ÷ 20 核 × 2 行 × 8 B）⇒ 必判负。
        //   阈值 512 槽 ≈ 每行 4 KB：节省 512×35.5 = 18 176 cyc = 9.6 µs ≫ 2×1.5 µs DMA
        //   固定成本 ⇒ 6× 余量；而 c1 的每核最长段只有 ~32 槽，安全地落在门外。
        int64_t p6need = g0t - g0h;
        if ((g1t - g1h) > p6need) { p6need = g1t - g1h; }
        if (kk > 0 && kk < 64 && p6need >= 512) {
            // [v379-模板收缩] 铺底模板长度必须随"本核实际最长段"收缩，不能固定 P6_TCH。
            //   实测 SetValue 单价 10.8 cyc/次（第 161 炮 `NB→min(NB,n)` 的 -20.4 µs 反解）
            //   ⇒ 固定铺满 2048 槽 = 22118 cyc = 11.6 µs/核，是**与空槽数无关的固定税**。
            //   c6 每核 ~14500 空槽 ⇒ 11.6 µs 换掉 ~271 µs，划算；
            //   c1/c7 每核只有 ~58 空槽（m_c=2, K=32）⇒ 为省 0.98 µs 付 11.6 µs，
            //   会把 22.34 µs 抬到 ~33 µs（分数 -11）。故 tch = min(P6_TCH, need)。
            int64_t need = g0t - g0h;
            if ((g1t - g1h) > need) { need = g1t - g1h; }
            uint32_t tch = (uint32_t)P6_TCH;
            if ((int64_t)tch > need) {
                int64_t t2 = (need + 3) & ~(int64_t)3;      // 向上取 32 B（4 槽）粒度
                if (t2 < 4) { t2 = 4; }
                tch = (uint32_t)t2;
            }
            LocalTensor<int64_t> tb(TPosition::VECCALC, oTAIL, tch);
            for (uint32_t t = 0; t < tch; ++t) { tb.SetValue(t, (int64_t)-1); }
            SetFlag<HardEvent::S_MTE3>(0);
            WaitFlag<HardEvent::S_MTE3>(0);
            GlobalTensor<int64_t> g0b;
            GlobalTensor<int64_t> g1b;
            g0b.SetGlobalBuffer(a.o0);
            g1b.SetGlobalBuffer(a.o1);
            for (int64_t s = g0h; s < g0t; s += (int64_t)tch) {
                int64_t len = g0t - s;
                if (len > (int64_t)tch) { len = (int64_t)tch; }
                DataCopyExtParams cp;
                cp.blockCount = (uint16_t)1u;
                cp.blockLen = (uint32_t)(len * 8);
                cp.srcStride = 0u;
                cp.dstStride = 0u;
                cp.rsv = 0u;
                DataCopyPad(g0b[s], tb, cp);
            }
            for (int64_t s = g1h; s < g1t; s += (int64_t)tch) {
                int64_t len = g1t - s;
                if (len > (int64_t)tch) { len = (int64_t)tch; }
                DataCopyExtParams cp;
                cp.blockCount = (uint16_t)1u;
                cp.blockLen = (uint32_t)(len * 8);
                cp.srcStride = 0u;
                cp.dstStride = 0u;
                cp.rsv = 0u;
                DataCopyPad(g1b[s], tb, cp);
            }
            SetFlag<HardEvent::MTE3_S>(0);
            WaitFlag<HardEvent::MTE3_S>(0);
            // 网格外补边（每端 ≤3 槽，且都在 [a*,b*) 内 ⇒ RadiusPut 的守卫照旧）
            for (int64_t s = l0; s < g0h; ++s) { RadiusPut(a.o0, a.o1, s, -1, -1, a0, b0, a1, b1); }
            for (int64_t s = g0t; s < h0; ++s) { RadiusPut(a.o0, a.o1, s, -1, -1, a0, b0, a1, b1); }
            for (int64_t s = l1; s < g1h; ++s) { RadiusPut(a.o0, a.o1, s, -1, -1, a0, b0, a1, b1); }
            for (int64_t s = g1t; s < h1; ++s) { RadiusPut(a.o0, a.o1, s, -1, -1, a0, b0, a1, b1); }
            p6Tail = false;
        }
    }

    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {
        const int64_t nq = ((qs1 - qbase) < QM) ? (qs1 - qbase) : QM;
        int64_t remain = 0;
        for (int64_t q = 0; q < nq; ++q) {
            if (FP16) {
                // [v361] 走**原标量函数** RadiusHalf2Float（全 65536 输入与 numpy 逐位对拍过）
                //   ⇒ y0/y1/y2 与标量基线逐位相同，也与 Cast(CAST_NONE) 逐位相同（fp16→fp32 无损）。
                __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (qbase + q) * DD;
                qy0.SetValue((uint32_t)q, RadiusHalf2Float(yh[0]));
                qy1.SetValue((uint32_t)q, RadiusHalf2Float(yh[1]));
                if (DD == 3) { qy2.SetValue((uint32_t)q, RadiusHalf2Float(yh[2])); }
            } else {
                __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;
                qy0.SetValue((uint32_t)q, yf[0]);
                qy1.SetValue((uint32_t)q, yf[1]);
                if (DD == 3) { qy2.SetValue((uint32_t)q, yf[2]); }
            }
            qct.SetValue((uint32_t)q, 0u);
            const bool fl = !canScan;
            qfl.SetValue((uint32_t)q, fl ? 1u : 0u);
            if (!fl) { ++remain; }
        }
        PipeBarrier<PIPE_ALL>();

        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {
            const int64_t valid = ((n - nbase) < NB) ? (n - nbase) : NB;
EEOF_r6_1008
wc -c $P/op_kernel/radius.cpp
