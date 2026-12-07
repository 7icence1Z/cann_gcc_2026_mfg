// ===== [v1791 新建 / v1930 逐查询循环 / v1952 单 GatherMask / v1981 管道裂解（本包唯一变量）] =====
//   RadiusSmallDirect<DD, FP16> —— µs 四格（c1/c2/c7/c8）的入口级独立小核。
//
// ## 本包唯一机制变量：把 `v1980-cells-pipesplit` 的「架构 D：管道裂解」移植到本函数
//   向量侧只留「距离链 + 整批一次 `CompareScalar`」，掩码走查与写回**全部交给标量管道**。
//   相对 v1978 的父实现，删掉的东西是**四个构件整段消失**：
//     ① `ixf`（float 恒等表 8 KB，给 `GatherMask` 用）**整张表消失**
//        ⇒ 造表倍增的 `Adds` 从 2 条/轮降到 1 条/轮（这是"省一半造表"的唯一来源）；
//     ② 每查询 11 条向量收尾链（`Duplicate(-1)` + `GatherMask` + `Cast(o1i)` +
//        `Mins/Adds/Muls/Adds` 浮点魔数链 + `Cast(o0i)`）**整段消失**，连同 8 道
//        `PipeBarrier<PIPE_V>()` 一起消失；
//     ③ 整核 2 条 `Cast(int64←int32)` + 2 条 `DataCopyPad` + `V_MTE3/MTE3_V` **整段消失**；
//     ④ `o0i/o1i/o0l/o1l` 四块写回缓冲（4+12+8+8 = 32 KB）**不再需要**
//        ⇒ UB 峰值 124.25 KB → 100.5 KB（`static_assert` 守门）。
//
// ## 新形态：每批 `Tb = clamp(4096/al, 1, 16)` 条查询
//   c1/c7 的画像（`m = 75`、`bn = 20` ⇒ `nq <= 4`、`n <= 1024` ⇒ `al <= 1024`）
//   通常**整核一批就装下**（`4 × 1024 = 4096`）。一批内：
//     for d in 0..DD-1:
//         for t in 0..rem-1: Adds(tgt[t*al], packed(d), -yy[d][t], al);   // 铺 lane，替代 Duplicate+Sub
//         PipeBarrier<PIPE_V>();  Mul(tgt, tgt, tgt, rem*al);  PipeBarrier<PIPE_V>();
//         if (d) { Add(dB, dB, tgt, rem*al); PipeBarrier<PIPE_V>(); }
//     CompareScalar(mk[b&1], dB, a.r2, CMPMODE::LE, rem*al);   // 整批**唯一**一次
//     SetFlag<V_S>(b&1)  →  标量走查  →  SetFlag<S_V>(b&1)
//   ⇒ 每批 `DD*(rem+1)+DD-1` 条向量 op 服务 `rem` 条查询（父包是每条查询 11 条 + 8 道屏障）。
//   **累加序与父包逐位相同**（d=0 先平方、再 `Add` 进 dB，逐维推进）⇒ `A == B` 逐字节可比。
//
// ## 标量侧：64 位 LSB-first `ctz` 位走查 + 直接标量写 GM
//   照抄 `v1980` 实证过的两条一手口径：
//     * `RadiusSplitCtz64`（本文件 L1739，`v653-bitscan` 的 `RadiusF2Ctz` 64 位同构、纯整数、无内建函数）；
//     * `LocalTensor<int64_t>::GetValue`（`v658-mk64` 真机 8/8 Pass）。
//   掩码位序 LSB-first 由 `v653-bitscan` 在判题机证实（AGENTS §0.7 第 4 条）。
//   **与 cells 臂不同的、本包更省的一点**：`RadiusSmallDirect` 的 lane **就是点号 j**
//   （`c0/c1/c2` 是 `Gather` **解交错后**的按点排布平面，lane i ↔ 点 i）
//   ⇒ **连 `packed(3)` 那张点号表都不用读**：`j = (w << 6) + bit` 直接就是输出下标。
//
// ## 为什么不是已封方向（逐条对齐 AGENTS.md）
//   * §0.5 第 4 条封的是「命中先攒进 UB、再按输出行分段落盘的 **burst sink**」这一种批量 DMA 形态；
//     本包是**反方向**：不攒、不定长 DMA，改成逐槽标量 GM 存 —— 与 `v1980` 在 cells 臂上
//     已经跑通的那条标量写回同构（那一发的判题包 = `v1977` + 本形态，8/8 Pass）。
//   * §0.1 末段把「逐命中取出 ≈0.7 µs」与「每查询一次 V→S」列为**当前实现的性质**、要求降下来；
//     本包把 V→S 从**每查询一次**降到**每批一次**（c1/c7 常常整核只 1 批）。
//   * §0.5 第 1 条封的是「造表的向量化换形态」；本包**只删一张表**，不换造表形态，
//     也不碰 `Muls<int32>` / int↔float 向量 `Cast` / `CreateVecIndex` 那四个雷。
//
// ## 流水（每对 flag 严格 1-to-1，账与 `v1980` L1826-1889 逐行同构）
//   掩码 ping-pong：`mask0` 在 UB 偏移 0（512 B = 4096 bit），`mask1` 借 `oIX` 的前 512 B
//   （`ix` 的最后一次读是 `Gather`，批循环开始时已死）⇒ **零新增 UB**。
//     V_S：set = nbat，wait = nbat（`b ∈ [1, nbat]` 各一次）；
//     S_V：set = nbat，wait = nbat-2（`b ∈ [2, nbat-1]`）+ 收尾逐缓冲各 1 次 ⇒ 恒等。
//   数据冒险：批 b 的向量只写 `mk[b&1]` / `dB` / `tB`；标量只读 `mk[(b-1)&1]`、
//   只写 GM ⇒ 两条管道无共享写，`dB/tB` 批间复用不需要跨管道同步。
//
// ## 边界（全部 fail-closed：任一不满足 ⇒ **未写一个字节** ⇒ 调用点落回 `Process()` 原路）
//   * `(kk & 7) == 0` **保留父包语义、本包一格不放宽**：`kk*8` 字节必须是 64 B 缓存行的整数倍，
//     否则相邻查询共享一行（标量存不挑 32 B 粒度，但相邻核/相邻行走同一 cache line ⇒
//     false sharing 与写序风险）。c8（`k % 8 != 0`）继续回 `Process()`；
//     入口 `fastOK` 的 `(tvK & 7) == 0u` **也一个字节没动**。
//     ⇒ 「c8 的零对齐开销直通」是**下一步的单变量**（见 NOTES.md §6 的预登记）：
//        本形态把 32 B 写粒度的约束彻底去掉了，剩下的只有 64 B 行共享，属于性能而非正确性。
//   * `o0/o1` 本核窗口基址 **64 B 对齐**（`& 63`，比父包的 32 B 更严；入口 `fastOK` 已要求
//     `out & 63 == 0`，且 `sLo = qs0*kk` 在 `kk%8==0` 下是 8 槽倍数 ⇒ 恒成立）。
//   * `nq <= 16`：`Tb` 与栈上 `yv[16]` 的上限（入口本来就卡 `nq <= 16 && nq*kk <= 1024`）。
//   * `n ∈ [64, 2048]` / `kk ∈ [1, 64]` / `nq*al <= 4096`（由 `Tb` 保证）—— 全是入口已有闸。
//   * `[n, al)` 尾 lane：`c0/c1/c2` 由 `GRID_FAR = 1e30f` 投毒（平方溢出成 `+inf` ⇒ 永不 `<= r2`），
//     **仍**保留显式 `if (idx >= n) { over = true; break; }` 的截断，不依赖数值性质。
//   * `ignore_same_index`：标量 `if (a.ignSame && idx == qi) continue;`（**零额外向量 op**），
//     与父包 `d2.SetValue(qi, GRID_FAR)` 逐位等价（父包让该 lane 不进掩码，本包进了再剔）。
//   * 尾空槽 `(-1,-1)`：`for (; cnt < kk; ++cnt)` **显式写满整行** ⇒ 不依赖预填、不依赖写序。
//   * 整行独占：本核写的槽区间恒为 `[qs0*kk, qs1*kk)`（`fastW` 闸），与相邻核**无重叠**。
//   * ⚠️ **性能仍是 `[UNVERIFIED]`**：本机无 NPU/CANN，五道门只证语义，不证更快。
// 硬件依据（真机已判题实证的两条）：`v1977/1980` 血统在 Atlas A2 上 8/8 Pass 的
//   「整批 `CompareScalar(..., 4096)` + `LocalTensor<int64_t>::GetValue` + ctz 位走查 +
//   逐槽标量 GM 写回」；`v658-mk64` 的 `LocalTensor<int64_t>::GetValue`。
template <int DD, bool FP16>
__aicore__ inline bool RadiusSmallDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const int64_t nq = qs1 - qs0;
    // 入口闸：与父包同一组合取（拒绝式）。`a.m >= 16777215` 那条父包是为魔数链的
    // fp32 整数精确性设的；本包已经没有魔数链，但**保留**它（零代价 fail-closed，
    // 唯一变量原则：不顺手放宽任何父包闸）。
    if (!((!a.seg) || (a.bx == 1)) || n < 64 || n > 2048 || kk <= 0 || kk > 64 ||
        nq <= 0 || nq > 16 || ((kk & 7) != 0) || !(a.r > 0.0f) ||
        !(a.r2 <= 3.402823466e38f) || a.m >= 16777215) {
        return false;
    }
    const int64_t sLo = qs0 * kk;
    const int64_t sHi = qs1 * kk;
    // 写窗口：本核独占 `[sLo, sHi)`。入口形态恒给 `a0 = 0 / b0 = ze = m*kk`（`Process()` 慢路的
    // 错位窗口**不进本快路**，那两条闸对 c1/c7 恒真）。
    const bool fastW = ((kk & 7) == 0) && sLo >= a0 && sHi <= b0 && sLo >= a1 && sHi <= b1;
    __gm__ int64_t *p0 = &a.o0[sLo];
    __gm__ int64_t *p1 = &a.o1[sLo];
    if (!fastW) { return false; }        // (kk & 7) != 0 已在上面拒掉 ⇒ 这里等价父包那条"旧形态零改动闸"
    if ((((uint64_t)(uintptr_t)p0) & 63u) != 0u ||
        (((uint64_t)(uintptr_t)p1) & 63u) != 0u) {
        return false;
    }

    // ===== 静态 UB 布局（全部 256 B 对齐；峰值 100.5 KB <= 188 KB）=====
    //   [v1981] 相对父包的布局变化：`oMK` 256 B → 512 B（4096 bit 整批掩码）；`oD2/oTT` 各 8 KB → 16 KB
    //   （4096 float 的整批 `d2`/`tt`）；`oIXI`（ixf）与 `oO0I/oO1I/oO0/oO1`（写回四缓冲）**整块删除**。
    //   其余偏移随之前移，但都保持 256 B 对齐。
    constexpr uint32_t NB = 2048u;
    constexpr uint32_t oMK   = 0u;                     // 512 B  (4096 bit)
    constexpr uint32_t oC0   = oMK + 512u;             // 8 KB   float[NB]
    constexpr uint32_t oC1   = oC0 + 8192u;            // 8 KB
    constexpr uint32_t oC2   = oC1 + 8192u;            // 8 KB
    constexpr uint32_t oD2   = oC2 + 8192u;            // 16 KB  float[4096]  整批 d2
    constexpr uint32_t oTT   = oD2 + 16384u;           // 16 KB  float[4096]  整批 tt（复用为第二累加器）
    constexpr uint32_t oIX   = oTT + 16384u;           // 8 KB   Gather 字节偏移表（前 512 B 批循环里复用为 mask1）
    constexpr uint32_t oRAW  = oIX + 8192u;            // 24 KB  float[NB*3]
    constexpr uint32_t oRAWH = oRAW + 24576u;          // 12 KB  half[NB*3]
    constexpr uint32_t uEnd  = oRAWH + 12288u;         // = 102 912 B
    static_assert(uEnd <= 188u * 1024u, "RadiusSmallDirect UB overflow");

    LocalTensor<uint8_t>  mk0 (TPosition::VECCALC, oMK,   512u);
    LocalTensor<uint8_t>  mkb1(TPosition::VECCALC, oIX,   512u);   // 借用 oIX 前 512 B（Gather 之后才写）
    LocalTensor<float>    c0  (TPosition::VECCALC, oC0,   NB);
    LocalTensor<float>    c1  (TPosition::VECCALC, oC1,   NB);
    LocalTensor<float>    c2  (TPosition::VECCALC, oC2,   NB);
    LocalTensor<float>    dB  (TPosition::VECCALC, oD2,   4096u);
    LocalTensor<float>    tB  (TPosition::VECCALC, oTT,   4096u);
    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIX,   NB);
    LocalTensor<int32_t>  ixs (TPosition::VECCALC, oIX,   NB);
    LocalTensor<float>    raw (TPosition::VECCALC, oRAW,  NB * 3u);
    LocalTensor<half>     rawH(TPosition::VECCALC, oRAWH, NB * 3u);

    const uint32_t nvu = (uint32_t)n;
    const uint32_t al  = (nvu + 63u) & ~63u;           // 64 的倍数（CompareScalar 的 count 必须 64 对齐）
    const uint32_t al3 = al * (uint32_t)DD;

    // 1. MTE2 点数据 DMA 立刻发射（与下方建表 / y 预取并行隐藏）
    if (FP16) {
        GlobalTensor<half> gxh;
        gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));
        const uint32_t nfh = (uint32_t)(((n * DD) + 15) & ~((int64_t)15));
        DataCopy(rawH, gxh, nfh);
    } else {
        GlobalTensor<float> gx;
        gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
        const uint32_t nf8 = (uint32_t)(((n * DD) + 7) & ~((int64_t)7));
        DataCopy(raw, gx, nf8);
    }

    // 2. [v1981] 查询点坐标**整批预取**（父包在每条查询的距离链之前才读，正好压在关键路径上）。
    //    提前到这里 ⇒ DD*nq 条 GM 标量读与 MTE2 点 DMA、与下面的向量建表**重叠**。
    //    `nq <= 16` 由入口闸保证；`yv*[16]` 在栈上（同族先例：本文件 `float yv0[F2_QMD]` 的写法）。
    float yv0[16];
    float yv1[16];
    float yv2[16];
    for (int64_t q = 0; q < nq; ++q) {
        RadiusLoadPoint<DD, FP16>(a.y, qs0 + q, yv0[q], yv1[q], yv2[q]);
    }

    // 3. 向量倍增建 `ix`（Gather 的字节偏移表，步长 `DD*4`）。[v1981] **只有这一张表**：
    //    父包的 `ixf`（float 恒等表）随 `GatherMask` 一起删除 ⇒ 每轮倍增从 2 条 `Adds` 降到 1 条。
    //    精确性：`n <= 2048`，`j*st <= 2047*12 < 2^24` ⇒ int32 逐位精确。
    const int32_t st = (int32_t)(DD * 4);
    for (int32_t j = 0; j < 8; ++j) { ixs.SetValue((uint32_t)j, j * st); }
    PipeBarrier<PIPE_ALL>();                            // S→V：标量写的 8 项必须先对向量可见
    for (uint32_t sp = 8u; sp < nvu; sp <<= 1) {
        const uint32_t cnt = (nvu - sp < sp) ? (nvu - sp) : sp;
        const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
        Adds(ixs[sp], ixs, (int32_t)sp * st, c8);
        PipeBarrier<PIPE_V>();
    }

    // 4. 等点数据 DMA → fp16 解码 → 尾部投毒 → Gather 解交错（与父包逐字同）
    SetFlag<HardEvent::MTE2_V>(0);
    WaitFlag<HardEvent::MTE2_V>(0);
    if (FP16) {
        Cast(raw, rawH, RoundMode::CAST_NONE, (int32_t)al3);
        PipeBarrier<PIPE_V>();
    }
    const uint32_t pf  = (nvu / 64u) * 64u;
    const uint32_t pfl = al - pf;
    if (pfl > 0u) {
        Duplicate(c0[pf], GRID_FAR, pfl);
        Duplicate(c1[pf], GRID_FAR, pfl);
        if (DD == 3) { Duplicate(c2[pf], GRID_FAR, pfl); }
        PipeBarrier<PIPE_V>();
    }
    Gather(c0, raw, ix, 0u, nvu);
    Gather(c1, raw, ix, 4u, nvu);
    if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }
    PipeBarrier<PIPE_V>();

    // 5. 批循环：向量（距离链 + 整批一次 CompareScalar）与标量（掩码走查 + 写回）流水裂解
    int Tb = (int)(4096u / al);
    if (Tb > 16) { Tb = 16; }
    if (Tb < 1)  { Tb = 1; }
    const int wordsPerQ = (int)(al >> 6);              // 每条查询的掩码字数（64 lane = 1 个 int64_t）
    const int nqi       = (int)nq;
    const int ni        = (int)n;
    const int32_t kki   = (int32_t)kk;
    const int nbat      = (nqi + Tb - 1) / Tb;
    for (int b = 0; b <= nbat; ++b) {
        // ---- S_V：本批要写的掩码缓冲，两批之前那次标量走查已读完 ----
        if (b >= 2 && b < nbat) { WaitFlag<HardEvent::S_V>(b & 1); }
        // ---- V：批 b 的距离链 + 整批一次 CompareScalar ----
        if (b < nbat) {
            const int q0  = b * Tb;
            const int rem = (nqi - q0 < Tb) ? (nqi - q0) : Tb;
            const uint32_t tt = (uint32_t)rem * al;    // 64 的倍数，<= 4096
            for (int d = 0; d < DD; ++d) {
                LocalTensor<float> tgt = d ? tB : dB;
                LocalTensor<float> src = (d == 0) ? c0 : ((d == 1) ? c1 : c2);
                // 同一维的 `rem` 条 `Adds` 互相独立（切片互不重叠、只读 `src`）⇒ 中间不插屏障
                for (int t = 0; t < rem; ++t) {
                    const float yy = (d == 0) ? yv0[q0 + t]
                                             : ((d == 1) ? yv1[q0 + t] : yv2[q0 + t]);
                    Adds(tgt[(uint32_t)t * al], src, -yy, al);
                }
                PipeBarrier<PIPE_V>();
                Mul(tgt, tgt, tgt, tt);
                PipeBarrier<PIPE_V>();
                if (d) { Add(dB, dB, tgt, tt); PipeBarrier<PIPE_V>(); }
            }
            LocalTensor<uint8_t> mkb = (b & 1) ? mkb1 : mk0;
            CompareScalar(mkb, dB, a.r2, CMPMODE::LE, tt);
            SetFlag<HardEvent::V_S>(b & 1);            // 整批结束，只需一次 V→S
        }
        // ---- S：走查批 b-1 的掩码 + 标量写 GM（在批 b 的向量影子里执行）----
        if (b >= 1) {
            const int pb   = b - 1;
            const int q0s  = pb * Tb;
            const int rems = (nqi - q0s < Tb) ? (nqi - q0s) : Tb;
            WaitFlag<HardEvent::V_S>(pb & 1);
            LocalTensor<uint8_t> mkb = (pb & 1) ? mkb1 : mk0;
            LocalTensor<int64_t> mk64 = mkb.ReinterpretCast<int64_t>();
            for (int t = 0; t < rems; ++t) {
                const int64_t qi = qs0 + (int64_t)(q0s + t);
                __gm__ int64_t *q0p = &a.o0[qi * kk];
                __gm__ int64_t *q1p = &a.o1[qi * kk];
                int32_t cnt = 0;
                const uint32_t wBase = (uint32_t)(t * wordsPerQ);
                bool over = false;
                for (int w = 0; w < wordsPerQ && cnt < kki && !over; ++w) {
                    uint64_t bits = (uint64_t)mk64.GetValue(wBase + (uint32_t)w);
                    if (bits == 0ull) { continue; }
                    const int baseIdx = w << 6;
                    while (bits != 0ull && cnt < kki) {
                        const int bit = (int)RadiusSplitCtz64(bits);   // LSB-first：最低置位 = 最小 lane = 最小点号
                        bits &= (bits - 1ull);                         // 清最低位
                        const int idx = baseIdx + bit;
                        if (idx >= ni) { over = true; break; }         // 防 `[n, al)` 尾部补位（不依赖毒值）
                        if (a.ignSame && (int64_t)idx == qi) { continue; }   // 剔自身（零额外向量 op）
                        q0p[cnt] = qi;                                 // o0 行：查询号
                        q1p[cnt] = (int64_t)idx;                       // o1 行：点号 = lane 下标本身
                        ++cnt;
                    }
                }
                for (; cnt < kki; ++cnt) { q0p[cnt] = -1; q1p[cnt] = -1; }   // 尾空槽 (-1,-1)
            }
            SetFlag<HardEvent::S_V>(pb & 1);
        }
    }
    // 收尾：把 S_V 的挂账逐缓冲各清 1 次（用过的缓冲恰好欠 1 次，与上面的 SetFlag 1-to-1）
    WaitFlag<HardEvent::S_V>(0);
    if (nbat >= 2) { WaitFlag<HardEvent::S_V>(1); }
    // 标量 GM 存之后交还：与父包用 `MTE3_V` 收尾同口径（这里已无 MTE3，用 PIPE_ALL 兜底）
    PipeBarrier<PIPE_ALL>();
    return true;
}
