
// ============================================================================
// [v1850 · 本包唯一机制变量] `RadiusC3Direct`：c3 专用「命中槽位直落 + 批量 y 前导」臂
//
// 为什么挑 c3（判题机读数，引自 ops/radius/v1791-small-direct-gm/NOTES.md 与
//   build/cb01/c3rest/NOTES.md，两者都是 [REAL PLATFORM]）：
//   c3 = 71.541 µs = 4018 cycle/查询（40 块、1.803 GHz、1252 条查询），分解：
//     · 命中槽位物化  1779 cycle/查询（44 %，K=64 槽 × 27.8 cycle）
//     · 块扫描        ~980 cycle/查询（4 条向量算术 + CompareScalar + GatherMask，按 bq≈2.065 摊）
//     · 其余          ~1260 cycle/查询（入口税 / 造表 / 逐查询标量前导 / 块解交错 / 落盘）
//   本臂只动第 1 项（整项）与第 3 项里**逐查询**的那一段：
//     · 命中槽位：GatherMask 压进 `sel`(int32) → 8 槽对齐的 `Gather` 批量搬 → 整核 **2 条 Cast** 加宽
//       + 2 次 `DataCopyPad`；逐 (查询,块) 的标量只剩 head/tail 各 ≤7 次（32 B 写粒度决定的残余）。
//     · 前导：一次 32 B 对齐的 `DataCopy` 取回本核全部查询点的 y + 一次 `Cast` + 两条 `Gather` 拆分
//       （基线是每查询 2 次 GM 标量读 ≈ 73 cycle/次）。
//
// 机制血统（不是新发明）：`RadiusSmallDirect`（本文件 L1889，µs 四格真机 8/8 Pass）。
//   完全相同的 `GatherMask → … → Cast(int32→int64) → DataCopyPad(blockCount=1)` 形态
//   （AGENTS.md §0.8 第 1 条：`Cast(int64←int32)` 可用、`Duplicate<int64_t>` 不可用）；
//   本臂只加两件事：
//     (1) 点窗口按 NB=2048 分块（c3 的 n≈16384~20480 装不进 UB）——每块一次 DMA/Cast/双 Gather
//         由该块全部查询摊薄（这正是 §0.2「块外查询内」的强制前提）；
//     (2) 命中行的落点用 `Gather`（官方 `_api_Gather.txt` L239-243 明写 `srcBaseAddr` 只需
//         「元素位宽对齐」⇒ 4 B 偏移合法；本文件 L1992 已有 `Gather(c1, raw, ix, 4u, nvu)` 先例）
//         + head/tail ≤7 次标量补边。
//
// 等价性（逐槽，三条）：
//   ① 扫描序：块升序（nbase += NB）× 查询升序 × `GatherMask` 保序压缩
//      ⇒ 与标量链 `RadiusScanQuery` 的「first-K 按扫描序截断」逐槽同序；
//   ② 空槽：`o0i`/`o1i` 整核预填 -1，命中段 [0,c) 连续写入 ⇒ [c,kk) 恒 -1 ⇒ 输出 (-1,-1)；
//   ③ 自配对剔除：`ignSame && 0 <= qi < n` 时把该点在本块的 lane 投成 GRID_FAR
//      （与 `RadiusSmallDirect` L2014 同值同位置；不在本块时**一次都不写**，也没有分支进内层）。
//
// fail-closed：下列任一条不满足 ⇒ `return false` 且**一个字节都不写**（原路照走）。
//
// ---------- 复审修复记录（2026-11-28，lead 逐行复审 L2060–2366 后提的 4 条，全部实证成立） ----------
//   [修 1 · 致命性能漏项] 早退：原版把 `if (c >= kki) continue` 放在 `GatherMask` **之后**、外层块循环
//       也没有 `remain` 早退 ⇒ 已填满 k=64 的查询仍要把全部 10 个点块的 6 条向量算术(2048 lane)
//       + `CompareScalar` + `GatherMask` 全烧一遍。判题 c3 的 `bq ≈ 2.065` ⇒ 白算 10/2.065 ≈ **4.8 倍**，
//       这一条足以把本臂从"赚"翻成"亏"。现在：块循环条件加 `remain > 0`，`c >= kki` 提到查询循环
//       **最顶部**，填满时 `--remain`（`cntq` 单调 ⇒ 不改 first-K 语义）。
//   [修 2 · 真机必炸] 三处倍长 `Adds` 循环体内补 `PipeBarrier<PIPE_V>()`（RAW：下一轮读的正是本轮
//       刚写的 [sp,2sp)），逐字对齐父包 v1791 L1973。缺它 ⇒ `ix`/`ixi` 读到脏值 ⇒ `Gather` 偏移非法
//       ⇒ ACL 507015 或静默 WA。**这是本地 shim 查不出来的一类**（无排序模型）。
//   [修 3 · 真机必炸] `Gather(qY0/qY1)` 之后、块循环里**标量** `GetValue` 读它 ⇒ V→S 跨管依赖，
//       `PipeBarrier<PIPE_V>` 只保 V 内序 ⇒ 改 `PipeBarrier<PIPE_ALL>()`。
//   [修 4 · 真机 WAR + 优化] `mid` 段在 `head == 0` 时 dst 起点即 `base`、源即 `sel[0..mid)` ⇒ 是纯搬运，
//       用 `Adds(+0)` 替 `Gather`（免 permute 单元与字节偏移表）；`head > 0` 仍走 `Gather`。
//       两条分支都在 `if (mid > 0)` 末尾补 `PipeBarrier<PIPE_V>()`（`sel` 是复用缓冲，下一条查询的
//       `GatherMask` 会重写它 ⇒ WAR）。
// ============================================================================
template <int DD, bool FP16>
__aicore__ inline bool RadiusC3Direct(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    // ---------- 0. 进臂闸 ----------
    if (DD != 2 || !FP16) { return false; }          // call site 也用 if constexpr 裁掉，这行只是双保险
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const int64_t nq = qs1 - qs0;
    // 只认严格单批：`seg = (bx > 1) || (by > 1)`；bx/by 再钉一次，防 host 只置其一
    if (a.seg || a.bx != 1 || a.by != 1) { return false; }
    if (a.n0 != 0 || a.head != 0) { return false; }  // 这两项只有 RadiusRunSegVecF32 会置，此处恒 0
    if (n <= 0 || kk < 8 || kk > 64 || ((kk & 7) != 0)) { return false; }
    if (nq <= 0 || nq > 64) { return false; }
    if (nq * kk > 4096) { return false; }            // 由上一行蕴含，显式再写一条便于审计
    if (!(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f)) { return false; }
    const int64_t sLo = qs0 * kk;
    const int64_t sHi = qs1 * kk;
    if (sLo < a0 || sHi > b0 || sLo < a1 || sHi > b1) { return false; }
    __gm__ int64_t *p0 = &a.o0[sLo];
    __gm__ int64_t *p1 = &a.o1[sLo];
    if ((((uint64_t)(uintptr_t)p0) & 31u) != 0u || (((uint64_t)(uintptr_t)p1) & 31u) != 0u) {
        return false;
    }

    // ---------- 1. 静态 UB 布局（全部 256 B 对齐，末端 127 232 B <= 188 KB）----------
    constexpr uint32_t NB    = 2048u;
    constexpr uint32_t oMK   = 0u;                        // 256 B  (2048 bit 掩码)
    constexpr uint32_t oC0   = 256u;                      // 8 KB
    constexpr uint32_t oC1   = oC0 + 8192u;               // 8 KB
    constexpr uint32_t oD2   = oC1 + 8192u;               // 8 KB
    constexpr uint32_t oTT   = oD2 + 8192u;               // 8 KB
    constexpr uint32_t oIX   = oTT + 8192u;               // 8 KB  Gather 字节偏移表 i*DD*4 (uint32)
    constexpr uint32_t oIXI  = oIX + 8192u;               // 8 KB  GatherMask 恒等表 0..NB-1 (int32)
    constexpr uint32_t oRAW  = oIXI + 8192u;              // 16 KB NB*DD float
    constexpr uint32_t oRAWH = oRAW + 16384u;             // 8 KB  NB*DD half
    constexpr uint32_t oQH   = oRAWH + 8192u;             // 512 B 前导 half 暂存（<=144 half）
    constexpr uint32_t oQF   = oQH + 512u;                // 1 KB  前导 float 暂存（<=144 float）
    constexpr uint32_t oQY0  = oQF + 1024u;               // 512 B qy0（<=64 float）
    constexpr uint32_t oQY1  = oQY0 + 512u;               // 512 B qy1
    constexpr uint32_t oIXQ  = oQY1 + 512u;               // 512 B 查询点字节偏移表 (uint32)
    constexpr uint32_t oIX4  = oIXQ + 512u;               // 512 B 4 B 步长字节偏移表 (uint32)
    constexpr uint32_t oSEL  = oIX4 + 512u;               // 8448 B sel (int32, (NB+64) 容 32 B 超写)
    constexpr uint32_t oO0I  = oSEL + 8448u;              // 16640 B o0i (int32, tot<=4096)
    constexpr uint32_t oO1I  = oO0I + 16640u;             // 24576 B o1i (int32, tot<=4096 + 2048 安全区)
    constexpr uint32_t uEnd  = oO1I + 24576u;
    static_assert(uEnd <= 188u * 1024u, "RadiusC3Direct UB overflow");
    // 落盘加宽区：Cast 的 dst 必须与 src 不相交。这两个 32 KB 窗口各自铺满一段**块循环后已死**的分区，
    //   [oC0,oIX)  = c0,c1,d2,tt（4×8 KB）      -> o0l
    //   [oIX,oRAWH) = ix,ixi,raw（8+8+16 KB）    -> o1l
    constexpr uint32_t oO0L = oC0;                        // 32 KB int64 (<=4096)
    constexpr uint32_t oO1L = oIX;                        // 32 KB int64 (<=4096)
    static_assert(oO0L + 32768u == oIX,   "oO0L 必须恰好铺满 [oC0,oIX)");
    static_assert(oO1L + 32768u == oRAWH, "oO1L 必须恰好铺满 [oIX,oRAWH)");

    LocalTensor<uint8_t>  mk8  (TPosition::VECCALC, oMK,   256u);
    LocalTensor<float>    c0   (TPosition::VECCALC, oC0,   NB);
    LocalTensor<float>    c1   (TPosition::VECCALC, oC1,   NB);
    LocalTensor<float>    d2   (TPosition::VECCALC, oD2,   NB);
    LocalTensor<float>    tt   (TPosition::VECCALC, oTT,   NB);
    LocalTensor<uint32_t> ix   (TPosition::VECCALC, oIX,   NB);
    LocalTensor<int32_t>  ixs  (TPosition::VECCALC, oIX,   NB);
    LocalTensor<int32_t>  ixi  (TPosition::VECCALC, oIXI,  NB);
    LocalTensor<float>    raw  (TPosition::VECCALC, oRAW,  NB * (uint32_t)DD);
    LocalTensor<half>     rawH (TPosition::VECCALC, oRAWH, NB * (uint32_t)DD);
    LocalTensor<half>     qH   (TPosition::VECCALC, oQH,   256u);
    LocalTensor<float>    qF   (TPosition::VECCALC, oQF,   256u);
    LocalTensor<float>    qY0  (TPosition::VECCALC, oQY0,  128u);
    LocalTensor<float>    qY1  (TPosition::VECCALC, oQY1,  128u);
    LocalTensor<uint32_t> ixq  (TPosition::VECCALC, oIXQ,  128u);
    LocalTensor<int32_t>  ixqs (TPosition::VECCALC, oIXQ,  128u);
    LocalTensor<uint32_t> ix4  (TPosition::VECCALC, oIX4,  128u);
    LocalTensor<int32_t>  ix4s (TPosition::VECCALC, oIX4,  128u);
    LocalTensor<int32_t>  sel  (TPosition::VECCALC, oSEL,  NB + 64u);
    LocalTensor<int32_t>  o0i  (TPosition::VECCALC, oO0I,  4096u);
    LocalTensor<int32_t>  o1i  (TPosition::VECCALC, oO1I,  6144u);
    LocalTensor<int64_t>  o0l  (TPosition::VECCALC, oO0L,  4096u);
    LocalTensor<int64_t>  o1l  (TPosition::VECCALC, oO1L,  4096u);

    const uint32_t DD2  = (uint32_t)DD;                  // == 2
    const int32_t  st   = (int32_t)(DD * 4);             // == 8
    const int32_t  kki  = (int32_t)kk;
    const uint32_t nqU  = (uint32_t)nq;
    const int32_t  tot  = (int32_t)(nq * kk);            // <= 4096，且必为 8 的倍数
    const uint32_t ntab = (n < (int64_t)NB) ? (uint32_t)n : NB;
    const uint32_t tab8 = (ntab + 7u) & ~7u;             // <= NB，8 的倍数
    const uint32_t nq8  = (nqU + 7u) & ~7u;              // <= 64
    const uint32_t nbidx8 = 72u;                         // head<=7 + mid<=64 ⇒ 71，取 72（8 的倍数）

    // ---------- 2. 前导：本核全部查询点的 y 一次取回 ----------
    //   GM 偏移必须 32 B 对齐（AGENTS §「DataCopy GM 基址」：非对齐会被向下截断 ⇒ WA 或 507015）。
    //   多核切分 `qs0 = m*bid/bn` **不保证**是 8 的倍数 ⇒ 下取到 8 的倍数 `qb8`，多读 qpad(0..7) 个点。
    //   DD==2 时 8 个查询 = 16 half = 32 B，与 `RadiusSmallDirect` 的 `nfh` 取整口径一致。
    const int64_t  qb8  = qs0 & ~((int64_t)7);
    const uint32_t qpad = (uint32_t)(qs0 - qb8);         // 0..7
    const uint32_t nql  = qpad + nqU;                    // <= 72
    const uint32_t nfh  = ((nql * DD2) + 15u) & ~15u;    // 16 half 的倍数 = 32 B 的倍数，<=144
    {
        GlobalTensor<half> gyh;
        gyh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.y) + qb8 * DD);
        DataCopy(qH, gyh, nfh);
    }

    // ---------- 3. 造表（与上面的 MTE2 并行）+ 整核预填 ----------
    //   四张表全部用「8 个标量种子 + 倍长 Adds<int32_t>」建（v719-tabdouble 判题 8/8 Pass 的形态）；
    //   每张表都成对声明 int32 建设视图 / uint32 使用视图（同址别名，**不许**对 uint32 直接调 Adds：
    //   AGENTS §4 第 7 条那条判题机编译错误的同源坑 —— `Adds` 的 SupportType 不含 unsigned）。
    for (int32_t j = 0; j < 8; ++j) {
        ixs.SetValue((uint32_t)j, j * st);                              // i*DD*4
        ixi.SetValue((uint32_t)j, j);                                   // 恒等
        ixqs.SetValue((uint32_t)j, (int32_t)qpad * st + j * st);        // (qpad+j)*DD*4
        ix4s.SetValue((uint32_t)j, j * 4);                              // 4 B 步长
    }
    PipeBarrier<PIPE_ALL>();
    Duplicate(o0i, (int32_t)-1, (uint32_t)tot);
    Duplicate(o1i, (int32_t)-1, (uint32_t)tot);
    for (uint32_t sp = 8u; sp < ntab; sp <<= 1) {
        const uint32_t cnt = (ntab - sp < sp) ? (ntab - sp) : sp;
        const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
        Adds(ixs[sp],  ixs,  (int32_t)sp * st, c8);
        Adds(ixi[sp],  ixi,  (int32_t)sp,      c8);
        // [修 2 · 真机必炸] 下一轮 `sp*2` 读的正是本轮刚写的 [sp,2sp)，同一 UB 的 RAW
        //   必须逐轮插 `PIPE_V`（逐字照抄父包 v1791 L1973 的写法；漏掉会让 `ix`/`ixi` 读到脏值
        //   ⇒ `Gather` 字节偏移非法 ⇒ ACL 507015 / 或者静默 WA）
        PipeBarrier<PIPE_V>();
    }
    for (uint32_t sp = 8u; sp < nq8; sp <<= 1) {
        const uint32_t cnt = (nq8 - sp < sp) ? (nq8 - sp) : sp;
        const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
        Adds(ixqs[sp], ixqs, (int32_t)sp * st, c8);
        PipeBarrier<PIPE_V>();
    }
    for (uint32_t sp = 8u; sp < nbidx8; sp <<= 1) {
        const uint32_t cnt = (nbidx8 - sp < sp) ? (nbidx8 - sp) : sp;
        const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
        Adds(ix4s[sp], ix4s, (int32_t)sp * 4, c8);
        PipeBarrier<PIPE_V>();
    }

    // 等 y DMA → 解码 → 双 Gather 拆 qy0 / qy1（`Gather` 的 srcBaseAddr 是字节域，4 B 合法：L1992 先例）
    SetFlag<HardEvent::MTE2_V>(0);
    WaitFlag<HardEvent::MTE2_V>(0);
    Cast(qF, qH, RoundMode::CAST_NONE, (int32_t)nfh);
    PipeBarrier<PIPE_V>();
    Gather(qY0, qF, ixq, 0u, nqU);
    Gather(qY1, qF, ixq, 4u, nqU);
    // [修 3 · 真机必炸] `qY0/qY1` 是 V 管写出来的，下面第 4 步是**标量** `GetValue` 读它
    //   ⇒ 这是 V→S 跨管依赖，`PIPE_V` 挡不住（它只管 V 内序）⇒ 必须 `PIPE_ALL`
    //   （同臂 `d2.SetValue(GRID_FAR)` 的投毒处也是这么写的，那两处本来就用的 `PIPE_ALL`）。
    PipeBarrier<PIPE_ALL>();

    // ---------- 4. 块循环：块外（DMA/Cast/双 Gather 一次摊薄）× 查询内 ----------
    int32_t cntq[64];
    for (int32_t j = 0; j < (int32_t)nq; ++j) { cntq[j] = 0; }

    // [修 1 · 致命性能漏项] `remain` = 还没填满 k 的查询数。一旦归零就**整核退出块循环**，
    //   连 x 的 DMA 都不再发。判题 c3 实测 `bq ≈ 2.065` 块（共 10 块）就把 k=64 填满
    //   ⇒ 没有这一行会对已满的查询硬扫全部 10 块，向量算术 + `CompareScalar` + `GatherMask`
    //   白算 10/2.065 ≈ **4.8 倍**。`cntq` 单调 ⇒ 提前退出不改 first-K 语义。
    int32_t remain = (int32_t)nq;
    for (int64_t nbase = 0; nbase < n && remain > 0; nbase += (int64_t)NB) {
        // 「本块 lane → 全局点号」活表 `ixi`：首块就是 0..nvu-1，之后每跨一块整体 +NB。
        //   就地累加（同一块张量既 src 又 dst，与 L2006 `Add(d2,d2,tt,al)` 同形态，HBM 前例已证）
        //   ⇒ 不另开 8 KB 缓冲，也不破坏两块 32 KB 落盘加宽窗口的 `static_assert`。
        //   这是**多块**才需要的一步：`RadiusSmallDirect` 的 n<=2048 恒单块，所以它没有这一行。
        if (nbase > 0) {
            Adds(ixi, ixi, (int32_t)NB, tab8);
            PipeBarrier<PIPE_V>();
        }
        const int64_t  valid = n - nbase;
        const uint32_t nvu   = (uint32_t)((valid < (int64_t)NB) ? valid : (int64_t)NB);
        const uint32_t al    = (nvu + 63u) & ~63u;
        const uint32_t nfh2  = (nvu * DD2 + 15u) & ~15u;
        // GM 偏移 = nbase*DD 个 half；nbase 恒为 NB(2048) 的倍数 ⇒ 8192 B 的倍数 ⇒ 32 B 对齐。
        {
            GlobalTensor<half> gxh;
            gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x) + nbase * DD);
            DataCopy(rawH, gxh, nfh2);
        }
        const uint32_t pf  = (nvu / 64u) * 64u;
        const uint32_t pfl = al - pf;
        if (pfl > 0u) {
            Duplicate(c0[pf], GRID_FAR, pfl);
            Duplicate(c1[pf], GRID_FAR, pfl);
            PipeBarrier<PIPE_V>();
        }
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Cast(raw, rawH, RoundMode::CAST_NONE, (int32_t)(al * DD2));
        PipeBarrier<PIPE_V>();
        // 注意次序：先投毒 [pf,al) 再 Gather，Gather 只覆写 [0,nvu) ⇒ [nvu,al) 保持 GRID_FAR
        //   （与 RadiusSmallDirect L1985-1994 同序；nvu<64 时 pf=0 也照样对）
        Gather(c0, raw, ix, 0u, nvu);
        Gather(c1, raw, ix, 4u, nvu);
        PipeBarrier<PIPE_V>();

        for (int32_t q = 0; q < (int32_t)nq; ++q) {
            // [修 1 · 致命性能漏项] 已填满的查询必须在**最顶部**就跳过：下面 6 条向量算术
            //   (每条 `al` = 2048 lane) + `CompareScalar` + `GatherMask` 全是白烧的钱。
            //   原版把这条 `continue` 放在 `GatherMask` 之后 ⇒ 已满查询仍付满整套向量门控。
            const int32_t c = cntq[q];
            if (c >= kki) { continue; }       // 该查询槽位已满，本块剩余命中按 first-K 丢弃
            const int64_t qi = qs0 + (int64_t)q;
            const float yy0 = qY0.GetValue((uint32_t)q);
            const float yy1 = qY1.GetValue((uint32_t)q);
            Adds(d2, c0, -yy0, al);
            Mul(d2, d2, d2, al);
            Adds(tt, c1, -yy1, al);
            Mul(tt, tt, tt, al);
            Add(d2, d2, tt, al);
            if (a.ignSame && qi >= 0 && qi < n) {
                const int64_t r = qi - nbase;
                if (r >= 0 && r < (int64_t)nvu) {
                    PipeBarrier<PIPE_ALL>();
                    d2.SetValue((uint32_t)r, GRID_FAR);
                    PipeBarrier<PIPE_ALL>();
                }
            }
            CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
            PipeBarrier<PIPE_V>();
            uint64_t selv = 0;
            GatherMask(sel, ixi, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);
            PipeBarrier<PIPE_ALL>();          // sel / selv 的 V→S 同步，且保证上一次 Gather 已退役
            const int32_t room = kki - c;
            const int32_t wr   = ((int64_t)selv < (int64_t)room) ? (int32_t)selv : room;
            if (wr <= 0) { continue; }
            // 落点：dst 起点必须 8 槽（32 B）对齐 ⇒ 先用标量把 head=(8-c%8)%8 个命中补掉，
            //   再把中间的 8 的倍数段交给一次 `Gather`（srcBaseAddr = head*4 字节），最后 tail<=7 个标量。
            const int32_t rowOff = q * kki;
            const int32_t base   = rowOff + c;
            int32_t head = (int32_t)((8 - (c & 7)) & 7);
            if (head > wr) { head = wr; }
            const int32_t mid  = (int32_t)(((int64_t)wr - (int64_t)head) & ~(int64_t)7);
            const int32_t tail = wr - head - mid;
            if (head > 0) {
                for (int32_t j = 0; j < head; ++j) {
                    o1i.SetValue((uint32_t)(base + j), sel.GetValue((uint32_t)j));
                }
            }
            if (mid > 0) {
                if (head == 0) {
                    // [修 4] head==0 ⇒ dst 起点就是 `base`，源就是 `sel` 的前 `mid` 项 ⇒ 这是**纯搬运**，
                    //   用 `Adds(+0)`（普通向量写）替掉 `Gather`（permute 单元 + 字节偏移表）。
                    //   多块场景下**首块恒 head==0**（c=0 ⇒ (8-0)&7=0），后面 c%8 逐块漂移
                    //   ⇒ 这一支是 c3 最高频的那一支。
                    Adds(o1i[(uint32_t)base], sel, (int32_t)0, mid);
                } else {
                    Gather(o1i[(uint32_t)(base + head)], sel, ix4, (uint32_t)(head * 4), (uint32_t)mid);
                }
                // WAR：`sel` 是复用缓冲，下一条查询的 `GatherMask` 会重写它，而上面刚读过
                PipeBarrier<PIPE_V>();
            }
            if (tail > 0) {
                for (int32_t j = 0; j < tail; ++j) {
                    o1i.SetValue((uint32_t)(base + head + mid + j),
                                 sel.GetValue((uint32_t)(head + mid + j)));
                }
            }
            cntq[q] = c + wr;
            // [修 1] 本查询已填满 ⇒ `remain` 减一；归零则外层块循环整核退出
            if (c + wr >= kki) { --remain; }
        }
        PipeBarrier<PIPE_ALL>();              // 块间：rawH 的 V→MTE2 复用 + o1i 写序
    }

    // ---------- 5. 逐查询补 o0i 的命中行（o1i 的 [c,kk) 已由整核 -1 预填覆盖） ----------
    for (int32_t q = 0; q < (int32_t)nq; ++q) {
        const int32_t c = cntq[q];
        if (c <= 0) { continue; }
        const int32_t c8 = (c + 7) & ~7;      // <= kk（kk 是 8 的倍数）
        Duplicate(o0i[q * kki], (int32_t)(qs0 + (int64_t)q), (uint32_t)c8);
    }
    PipeBarrier<PIPE_ALL>();
    for (int32_t q = 0; q < (int32_t)nq; ++q) {
        const int32_t c = cntq[q];
        if (c <= 0) { continue; }
        const int32_t c8 = (c + 7) & ~7;
        for (int32_t j = c; j < c8; ++j) {
            o0i.SetValue((uint32_t)(q * kki + j), (int32_t)-1);
        }
    }
    PipeBarrier<PIPE_ALL>();

    // ---------- 6. 整核 2 条 Cast + 2 次 DataCopyPad 一次落盘 ----------
    Cast(o0l, o0i, RoundMode::CAST_NONE, tot);
    Cast(o1l, o1i, RoundMode::CAST_NONE, tot);
    PipeBarrier<PIPE_ALL>();
    {
        GlobalTensor<int64_t> g0;
        GlobalTensor<int64_t> g1;
        g0.SetGlobalBuffer(p0);
        g1.SetGlobalBuffer(p1);
        const uint32_t nbytes = (uint32_t)(tot * 8);
        DataCopyPad(g0, o0l, {1, nbytes, 0, 0, 0});
        DataCopyPad(g1, o1l, {1, nbytes, 0, 0, 0});
    }
    SetFlag<HardEvent::MTE3_V>(0);
    WaitFlag<HardEvent::MTE3_V>(0);
    return true;
}
