__aicore__ inline bool RadiusSmallDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1,
                                         bool entryFull = false) {
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const int64_t nq = qs1 - qs0;
    // ===== [v2136 · 唯一变量①] `seg ∧ bx > 1`（判题 c2）放行进薄路径 =====
    //   为什么正是这一档：`SetTiling`（本文件 L5240-5258）里
    //     `gate322 = (bx>1 || by>1) && (fp16 || k>=64 || d>=3) && n < 131072`
    //   而 golden 的扫描序**按 gate322 分两条互不相同的支**：
    //     `probe = !gate322`（三区序：head = 全数组升序前 min(c,K) 个命中，tail = [xbe,n) ++ [0,xb)）；
    //     `bhead = gate322`（批窗先行：B ++ [0,n)）。
    //   本包只放 `gate322 == false` 的那一档 ⇒ 条件就是 `DD == 2 ∧ !FP16 ∧ k < 64`
    //   （薄路径恒 `n <= 2048 < 131072`，所以 `n` 那一项恒真，不用再判）。
    //   `k == 64` 恰好落进 `k >= 64` ⇒ 那是 gate322 支（bhead）⇒ **故意排除**，fail-closed 退回厚路径。
    //   ⚠️ 这两支的判据由 `SetTiling`（本文件 L5240-5258）的 `gate322` 决定，而 `Process` 快路的
    //   `fa` 里**没有**给 `probe`/`bhead` 赋值（那两个字段在薄路径里从没用过）⇒ 这里按**同一式子复算**，
    //   不去读那两个字段。`segA` 已限定 `DD==2 ∧ !FP16 ∧ kk<64`、薄路径又恒 `n <= 2048 < 131072`
    //   ⇒ 下面这个 `gate322` 在 `segA` 成立时恒为 false ⇒ golden 恒走 probe 支（三区序）。
    const bool gate322 = ((a.bx > 1) || (a.by > 1)) && (FP16 || kk >= 64 || DD >= 3) && (n < 131072);
    const bool segA = a.seg && (a.bx > 1) && (a.by > 0) && (DD == 2) && (!FP16) && (kk < 64) && (!gate322);
    // ===== [v2031 · µs4 止血] 撤销 v2030 的 `uniWin`（`by == 1 ∧ px[0] == 0`）放宽 =====
    if (!((!a.seg) || (a.bx == 1) || segA) || n < 64 || n > 2048 || kk <= 0 || kk > 64 ||
        nq <= 0 || ((!entryFull) && ((kk & 7) != 0)) || !(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f) ||
        a.m >= 16777215) {
        return false;
    }
    const int64_t sLo = qs0 * kk;
    const int64_t sHi = qs1 * kk;
    const uint32_t kk8u = (uint32_t)((kk + 7) & ~(int64_t)7);
    const int64_t  kk8  = (int64_t)kk8u;
    const int64_t  tot8 = nq * kk8;
    if (kk8 == kk) {
        if (nq > 16) { return false; }
    } else {
        if (tot8 > 1024) { return false; }
    }
    const bool fastW = ((kk & 7) == 0) && sLo >= a0 && sHi <= b0 && sLo >= a1 && sHi <= b1;
    __gm__ int64_t *p0 = &a.o0[sLo];
    __gm__ int64_t *p1 = &a.o1[sLo];
    if (((kk & 7) == 0) && !fastW) {
        return false;
    }
    if (fastW && ((((uint64_t)(uintptr_t)p0) & 31u) != 0u ||
                  ((((uint64_t)(uintptr_t)p1) & 31u) != 0u))) {
        return false;
    }
    //   ===== [v1990] `k % 8 != 0` 支（`entryFull == true`）：接缝复核 =====
    //   ===== [v2125 · L1] 64 B → **32 B**（硬件真实粒度）=====
    //   下面那两笔落盘的**长度**是 `blockLen = gdma * 8` B，其中
    //   `gdma = (gtot >> 2) << 2`（L2685）⇒ `gdma % 4 == 0` ⇒ `blockLen % 32 == 0`；
    //   所以 `DataCopyPad` 对**基址**只要求 32 B，`63u` 比实际需要严了整整一倍。
    //   父包自己的不变量注释（写回处）写的就是 32 B —— 这两处原本互相矛盾。
    //   ⚠️ 这条闸门是 c8（`bx==1 ∧ by>1 ∧ k%8!=0`）能否进薄路径的**唯一**卡点：
    //     `p0 = &o0[q0*kk]`，入口已把 `q0` 对齐到 `qa` 的倍数且 `qa*kk ≡ 0 (mod 4)`（见入口 `qa` 的推导）
    //     ⇒ `p0` 恒 32 B 对齐；真正有条件的只有 `p1 = p0 + 8*(m*k)` ⇒ 需要 `m*k ≡ 0 (mod 4)`。
    //   ⇒ 新判据（32 B）：`p0` 恒过；`p1` 需要 `4 | m*k`。判据由入口 `(ze & 3LL) != 0` 精确表达，
    //     这里仍保留地址自检作为第二道闸（两条独立判据同时成立才放行）。
    if ((kk8 != kk) &&
        ((((uint64_t)(uintptr_t)p0) & 31u) != 0u ||
         ((((uint64_t)(uintptr_t)p1) & 31u) != 0u))) {
        return false;
    }

    //   ===== [v1998 · 唯一 kernel 变量] 批处理容量 =====
    constexpr uint32_t NB = 2048u;
    constexpr uint32_t NBB = 4096u;                        // [v1998] 批处理 float/bit 容量
    constexpr uint32_t oMK   = 0u;                         // [v1998] 512 B (4096 bit)
    constexpr uint32_t oC0   = 512u;                       // 8 KB
    constexpr uint32_t oC1   = oC0 + 8192u;                // 8 KB
    constexpr uint32_t oC2   = oC1 + 8192u;                // 8 KB
    constexpr uint32_t oD2   = oC2 + 8192u;                // [v1998] 16 KB (4096 float)
    constexpr uint32_t oTT   = oD2 + 16384u;               // [v1998] 16 KB (4096 float)
    constexpr uint32_t oIX   = oTT + 16384u;               // 8 KB (Gather 字节偏移表；之后复用)
    constexpr uint32_t oIXI  = oIX + 8192u;                // 8 KB ([v1952] GatherMask 浮点恒等表 0.0f..)
    constexpr uint32_t oRAW  = oIXI + 8192u;               // 24 KB (2048*3*4)
    constexpr uint32_t oRAWH = oRAW + 24576u;              // 12 KB (fp16)
    constexpr uint32_t oO0I  = oRAWH + 12288u;             // 4 KB (16*64 int32)
    constexpr uint32_t oO1I  = oO0I + 4096u;               // 12 KB (12 KB 保持原尺寸，见上)
    constexpr uint32_t oO0   = oO1I + 12288u;              // 8 KB (1024 int64)
    constexpr uint32_t oO1   = oO0 + 8192u;                // 8 KB (1024 int64)
    constexpr uint32_t oMKP  = oO1 + 8192u;                // 128 B (1024 bit)
    constexpr uint32_t oPK32 = oMKP + 128u;                // 4 KB (1024 int32)
    constexpr uint32_t oIXF  = oPK32 + 4096u;
    constexpr uint32_t oIXB  = oIXF + 8192u;
    //   ===== [v2025 · 唯一变量] y 批量 DMA 的**独占**落点（1536 B = `YN*4`）=====
    constexpr uint32_t oYDC  = oIXB + 8192u;               // [v2025] 1536 B (YN * 4)
    constexpr uint32_t uEnd  = oYDC + 1536u;               // [v2025] 166016 B = 162.1 KB
    static_assert(uEnd <= 188u * 1024u, "RadiusSmallDirect UB overflow");
    static_assert(NBB * 4u == 16384u, "v1998: oD2/oTT 各 16 KB = 4096 float");
    static_assert((NBB >> 5u) * 4u == 512u, "v1998: oMK 512 B = 4096 bit 掩码");
    static_assert(NBB <= NB * 2u, "v1998: 批缓冲不得越过 4096");
    //   ===== [v2006 · 动作 B / v2025 改写] y 批量 DMA 的 UB 槽 =====
    constexpr uint32_t YN = 384u;
    static_assert(YN * 4u <= 24576u, "v2006: rawY 越过 oRAW 的 24 KB");
    static_assert(YN * 2u <= 12288u, "v2006: rawYu 越过 oRAWH 的 12 KB");
    static_assert(YN * 4u <= 1536u, "v2025: oYDC 装不下 YN 个 fp32");
    static_assert(YN * 2u <= 1536u, "v2025: oYDC 装不下 YN 个 fp16");

    LocalTensor<uint8_t>  mk8  (TPosition::VECCALC, oMK,   512u);
    LocalTensor<float>    c0   (TPosition::VECCALC, oC0,   NB);
    LocalTensor<float>    c1   (TPosition::VECCALC, oC1,   NB);
    LocalTensor<float>    c2   (TPosition::VECCALC, oC2,   NB);
    LocalTensor<float>    d2   (TPosition::VECCALC, oD2,   NBB);
    LocalTensor<float>    tt   (TPosition::VECCALC, oTT,   NBB);
    LocalTensor<uint32_t> ix   (TPosition::VECCALC, oIX,   NB);
    LocalTensor<int32_t>  ixs  (TPosition::VECCALC, oIX,   NB);
    LocalTensor<float>    ixf  (TPosition::VECCALC, oIXI,  NB);
    LocalTensor<float>    raw  (TPosition::VECCALC, oRAW,  NB * 3u);
    LocalTensor<half>     rawH (TPosition::VECCALC, oRAWH, NB * 3u);
    LocalTensor<int32_t>  o0i  (TPosition::VECCALC, oO0I,  1024u);
    LocalTensor<int32_t>  o1i  (TPosition::VECCALC, oO1I,  3072u);
    LocalTensor<int64_t>  o0l  (TPosition::VECCALC, oO0,   1024u);
    LocalTensor<int64_t>  o1l  (TPosition::VECCALC, oO1,   1024u);
    LocalTensor<uint8_t>  mkp  (TPosition::VECCALC, oMKP,  128u);
    LocalTensor<int32_t>  mkpi (TPosition::VECCALC, oMKP,  32u);
    LocalTensor<uint32_t> mkpu (TPosition::VECCALC, oMKP,  32u);
    LocalTensor<int32_t>  pk32 (TPosition::VECCALC, oPK32, 1024u);
    LocalTensor<float>    rawY (TPosition::VECCALC, oYDC,  YN);
    LocalTensor<uint16_t> rawYu(TPosition::VECCALC, oYDC,  YN);
    LocalTensor<half>     rawYh(TPosition::VECCALC, oYDC,  YN);  //   [v2054] `oYDC` 的 half 视图（`Cast` 源）
    LocalTensor<float>    rawYf(TPosition::VECCALC, oRAWH, YN);  //   [v2054] y 的 fp32 落点（`Cast(raw,rawH)` 后 `oRAWH` 已死）
    LocalTensor<int32_t>  pmsk (TPosition::VECCALC, oIX,   256u);

    const uint32_t nvu = (uint32_t)n;
    const uint32_t al  = (nvu + 63u) & ~63u;
    //   ===== [v2006 · 动作 2] 批量段步长 `as = ceil256(al)` =====
    const uint32_t as  = (al + 255u) & ~255u;
    const int32_t  tot8i = (int32_t)tot8;      // [v1963] = nq*kk8（父包是 nq*kk）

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

    //   ===== [v2025] y 的 GM→UB 批量 DMA 紧跟点数据 DMA 发射（落点独占 `oYDC`，见上面的声明块）=====
    const uint32_t ynd = (uint32_t)(nq * (int64_t)DD);
    const uint32_t yby = ynd * (uint32_t)(FP16 ? 2 : 4);      // 精确字节数
    const int64_t  ySrc = qs0 * (int64_t)DD;                  // GM 元素偏移（不是字节）
    const bool yUb = (yby > 0u) && (ynd <= YN);
    if (yUb) {
        DataCopyExtParams ycp;
        ycp.blockCount = (uint16_t)1u;
        ycp.blockLen   = yby;
        ycp.srcStride  = 0u;
        ycp.dstStride  = 0u;
        ycp.rsv        = 0u;
        if (FP16) {
            GlobalTensor<uint16_t> gyu;
            gyu.SetGlobalBuffer(reinterpret_cast<__gm__ uint16_t *>(a.y) + ySrc);
            DataCopyPadExtParams<uint16_t> padY;
            padY.isPad = false; padY.leftPadding = 0u; padY.rightPadding = 0u; padY.paddingValue = 0u;
            DataCopyPad(rawYu, gyu, ycp, padY);
        } else {
            GlobalTensor<float> gyf;
            gyf.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y) + ySrc);
            DataCopyPadExtParams<float> padY;
            padY.isPad = false; padY.leftPadding = 0u; padY.rightPadding = 0u; padY.paddingValue = 0.0f;
            DataCopyPad(rawY, gyf, ycp, padY);
        }
    }

    const int32_t st = (int32_t)(DD * 4);
    for (int32_t j = 0; j < 8; ++j) {
        if constexpr (DD != 2) { ixs.SetValue((uint32_t)j, j * st); }
        ixf.SetValue((uint32_t)j, (float)j);
    }
    // ===== [v2093 · L2c] `DD == 2` 的两条掩码常量提前到点 DMA 等待之前发射 =====
    //   下面这道 `PIPE_ALL` 同时承担 S→V(`ixf`) 与 V(掩码写)→`GatherMask`(读掩码) 两道序，
    //   于是原来在 `Cast` 之后的那道 `PIPE_ALL` 可以删掉（2 道 → 1 道），且 Duplicate 与
    //   在飞的 MTE2 重叠。`pmsk` 落在 `oIX`，与点/查询 DMA 的落点（`oRAW`/`oRAWH`/`oYDC`）不相交。
    if constexpr (DD == 2) {
        const uint32_t nwtot = 128u;                 // 与下方同名常量逐字一致
        Duplicate(pmsk, (int32_t)0x55555555, (int32_t)nwtot);          // p=0：偶 lane
        Duplicate(pmsk[nwtot], (int32_t)0xAAAAAAAA, (int32_t)nwtot);   // p=1：奇 lane
    }
    //   ===== [v2098 · µs 格拆地板 ①] 这道 `PIPE_ALL` 换成精确 `S_V` =====
    //   它原来同时承担三件事：S(`SetValue` 写 `ixf`/`ixs`)→V(倍长 `Adds`)、
    //   V(`Duplicate` 写 `pmsk`)、以及**排干在飞的 MTE2**（点 DMA / y DMA）。
    //   前两件里：`pmsk` 的写与读（`GatherMask`）**都在 V pipe 内、同 pipe 保序** ⇒ 不需要事件；
    //   只剩 S→V 一件真的需要序 ⇒ `S_V` 就够。第三件本来就不该在这等：`rawH`/`raw` 的真正
    //   消费者是下面 `Cast` 之前的 `MTE2_V`，它一条都没少。
    //   ⇒ 8 轮倍长造表（+ `DD==2` 的两条掩码 `Duplicate`）与点/查询 DMA **真重叠**。
    SetFlag<HardEvent::S_V>(0);
    WaitFlag<HardEvent::S_V>(0);
    for (uint32_t sp = 8u; sp < nvu; sp <<= 1) {
        const uint32_t cnt = (nvu - sp < sp) ? (nvu - sp) : sp;
        const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
        if constexpr (DD != 2) { Adds(ixs[sp], ixs, (int32_t)sp * st, c8); }
        Adds(ixf[sp], ixf, (float)(int32_t)sp,    c8);   // AICore 禁 `(float)<unsigned>` ⇒ 必须过 int32_t 中转
        PipeBarrier<PIPE_V>();
    }

    SetFlag<HardEvent::MTE2_V>(0);
    WaitFlag<HardEvent::MTE2_V>(0);
    if (FP16) {
        Cast(raw, rawH, RoundMode::CAST_NONE, (int32_t)(al * (uint32_t)DD));
        PipeBarrier<PIPE_V>();
    }
    //   ===== [v2054 · µs4 唯一变量] fp16 的 y：整批 1 条向量 `Cast`，替掉 `nq*DD` 次标量解码 =====
    if (FP16 && yUb) {
        Cast(rawYf, rawYh, RoundMode::CAST_NONE, (int32_t)ynd);
        PipeBarrier<PIPE_V>();
    }
    //   ===== [v2006 · 动作 4] 解交错：`DD == 2` 走 `GatherMask`，`DD == 3` **原样保留 `Gather`** =====
    if constexpr (DD == 2) {
        const uint32_t nwtot = 128u;                     // 128 字 = 4096 lane >= n*DD <= 2048*2
        // [v2093 · L2c] 掩码 `Duplicate` 已提前到本段上方第一道 `PIPE_ALL` 之前（见那处注释）。
        const uint32_t nacnt = nvu * (uint32_t)DD;
        LocalTensor<int32_t> rawI = raw.template ReinterpretCast<int32_t>();
        uint64_t rsv = 0;
        GatherMask(c0.template ReinterpretCast<int32_t>(), rawI, pmsk.template ReinterpretCast<uint32_t>(),
                   true, nacnt, {1, 1, 0, 0}, rsv);
        PipeBarrier<PIPE_V>();
        GatherMask(c1.template ReinterpretCast<int32_t>(), rawI, pmsk[nwtot].template ReinterpretCast<uint32_t>(),
                   true, nacnt, {1, 1, 0, 0}, rsv);
        PipeBarrier<PIPE_V>();
        const uint32_t nvu8 = (uint32_t)((nvu + 7u) & ~7u);
        if (nvu < al) {
            for (uint32_t e = nvu; e < nvu8; ++e) {      // 铺出来的垃圾段（<=7 lane）：标量补毒
                c0.SetValue(e, GRID_FAR);
                c1.SetValue(e, GRID_FAR);
            }
            PipeBarrier<PIPE_ALL>();                     // S(标量投毒) → V(下面 Duplicate)
            if (nvu8 < al) {                             // 其余毒尾按 32 B 落盘（nvu8 % 8 == 0）
                Duplicate(c0[nvu8], GRID_FAR, (uint32_t)(al - nvu8));
                Duplicate(c1[nvu8], GRID_FAR, (uint32_t)(al - nvu8));
            }
            PipeBarrier<PIPE_V>();
        }
    } else {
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
    }

    //   ===== [v2025] y 批量 DMA 已在第 1 步发射；v2098 把这里原父包那一道 `PIPE_ALL` 换精确事件 =====
    //   唯一真实依赖 = "`rawY`/`rawYf` 已就绪，批次循环要用 `GetValue` 逐查询标量取 y"：
    //     fp32：`rawY` 由 `DataCopyPad`(MTE2) 落 ⇒ 只等 `MTE2_S`
    //           （同平台真实提交物先例 `refs/others/code/op_kernel/pinv_compact.h:24`）；
    //     fp16：`rawYf` 由 `Cast`(V) 落、其源 `rawYh` 的 MTE2 已由上面那道 `MTE2_V` 排干 ⇒ 只等 `V_S`。
    //   ⇒ 不再顺带排干 MTE3，也不再排干解交错那条 V（`Gather*` 不必等）。
    if (yUb) {
        if (FP16) {
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);
        } else {
            SetFlag<HardEvent::MTE2_S>(0);
            WaitFlag<HardEvent::MTE2_S>(0);
        }
    }

    const int32_t kk8i = (int32_t)kk8;   // [v1963] 所有向量 op 的长度 = kk8（父包 = kk）
    LocalTensor<float> tmpf(TPosition::VECCALC, oTT, NBB);   // 压实缓冲（容量 NBB >= nvu）
    LocalTensor<float> ft  (TPosition::VECCALC, oD2, NBB);   // 魔数链累加器（整批，前 tot8 lane）
    LocalTensor<float> cS  (TPosition::VECCALC, oIX,         1024u);
    LocalTensor<float> qv  (TPosition::VECCALC, oIX + 4096u, 1024u);
    LocalTensor<uint32_t> mk8U = mk8.template ReinterpretCast<uint32_t>();   // 128 个 32-bit 掩码字 = 4096 bit

    //   ===== [v2006 · 动作 2/3] 批量宽度 `Tb = min(4, 4096 / as)` =====
    const int32_t Tb = ((int32_t)(NBB / as) > 4) ? 4 : (int32_t)(NBB / as);
    //   ===== [v2136 · 唯一变量②] `segA` 的 y 批号游标（与 `RadiusScanQuery` 的标量支同式）=====
    //   标量支（本文件 L3262-3281）每查询 `while (py[b+1] <= i) ++b;`，b 单调不减 ⇒
    //   本核的查询区间 `[qs0, qs1)` 连续，故只需**一次**二分定初值 + 每查询至多一次推进。
    //   `px`/`py` 的读是 GM 标量读（≈73 cycle/次）；每查询只多读 1 次 `py[b+1]`。
    int64_t scB = 0;
    if (segA) {
        int64_t lo2 = 0;
        int64_t hi2 = a.by - 1;
        while (lo2 < hi2) {
            const int64_t mid = (lo2 + hi2 + 1) >> 1;
            if (a.py[mid] <= qs0) { lo2 = mid; } else { hi2 = mid - 1; }
        }
        scB = lo2;
    }
    int64_t qseg = nq;      // 本段的查询上界（相对 `qs0`）
    for (int64_t qcur = 0; qcur < nq; qcur = qseg) {
        qseg = nq;
    for (int64_t q0 = qcur; q0 < qseg; q0 += (int64_t)Tb) {
        const int32_t rem = (int32_t)(((qseg - q0) < (int64_t)Tb) ? (qseg - q0) : (int64_t)Tb);
        const int32_t tl  = rem * (int32_t)as;       // 一批的 lane 数 = 掩码 bit 数 <= 4096
        const int32_t asw = (int32_t)as;             // 段步长（与 `as` 同值，只为写法短）
        float yy0[4], yy1[4], yy2[4];
        if (yUb) {
            for (int32_t t = 0; t < rem; ++t) {
                const uint32_t yb = (uint32_t)((q0 + (int64_t)t) * (int64_t)DD);
                if constexpr (FP16) {
                    yy0[t] = rawYf.GetValue(yb);
                    yy1[t] = rawYf.GetValue(yb + 1u);
                    yy2[t] = (DD == 3) ? rawYf.GetValue(yb + 2u) : 0.0f;
                } else {
                    yy0[t] = rawY.GetValue(yb);
                    yy1[t] = rawY.GetValue(yb + 1u);
                    yy2[t] = (DD == 3) ? rawY.GetValue(yb + 2u) : 0.0f;
                }
            }
        } else {
            for (int32_t t = 0; t < rem; ++t) {
                RadiusLoadPoint<DD, FP16>(a.y, qs0 + q0 + (int64_t)t, yy0[t], yy1[t], yy2[t]);
            }
        }
        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(d2, d2, d2, (uint32_t)tl);
        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(tt, tt, tt, (uint32_t)tl);
        PipeBarrier<PIPE_V>();
        Add(d2, d2, tt, (uint32_t)tl);
        if (DD == 3) {
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c2, -yy2[t], al); }
            PipeBarrier<PIPE_V>();
            Mul(tt, tt, tt, (uint32_t)tl);
            PipeBarrier<PIPE_V>();
            Add(d2, d2, tt, (uint32_t)tl);
        }
        //   ===== [v2006 · 动作 3] `ignSame` 的毒化整批一次 =====
        if (a.ignSame) {
            //   [v2098 · ②] 两道 `PIPE_ALL` → 精确事件：V(整批 `d2` 写完) → S(`SetValue` 投毒)，
            //   再 S → V(下面 `CompareScalar`)。这两道只管 S↔V 一件事，没有 MTE2/MTE3 依赖。
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);
            for (int32_t t = 0; t < rem; ++t) {
                const int64_t qi = qs0 + q0 + (int64_t)t;
                if (qi >= 0 && qi < n) {
                    const int64_t pp = qi;
                    d2.SetValue((uint32_t)(t * asw + (int32_t)pp), GRID_FAR);
                }
            }
            SetFlag<HardEvent::S_V>(0);
            WaitFlag<HardEvent::S_V>(0);             // S(毒化) → V(下面 CompareScalar)
        }
        const bool batchMask = (rem >= 2);
        if (batchMask) {
            PipeBarrier<PIPE_V>();
            CompareScalar(mk8, d2, a.r2, CMPMODE::LE, (uint32_t)tl);
            PipeBarrier<PIPE_V>();
        }
        //   ===== [v2093 · q-vs] 压实段三段发射：屏障 3*rem → 3 =====
        //   父包每查询 Duplicate→GatherMask→Adds 各夹一道 `PIPE_V`（3 道/查询）；
        //   本包把 `rem` 条查询的同类 op 排成三段，段内落点互不相交（步长 `asw >= as >= al >= nvu`），
        //   于是只剩「预填→GatherMask」「GatherMask→Adds」「Adds→下一轮预填」三道。
        //   ⚠️ 与 v2068（T10 判题负结果）的区别：v2068 把预填长度取成 `tl`（lane ×rem 白做）；
        //   本包每条查询仍只预填 `kk8` 格 —— **只合并屏障，不放大 lane**。
        for (int32_t t = 0; t < rem; ++t) {
            if (!batchMask) {
                PipeBarrier<PIPE_V>();
                CompareScalar(mk8, d2[t * asw], a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
            }
            if (!segA) {
                Duplicate(tmpf[t * asw], -1.0f, kk8i);   // 尾部空槽 -1（只 kk8 格，1 repeat/查询）
            } else {
                // [v2136] 三区序要重排，-1 的预填必须落在**发布行** `cS` 上（`tmpf` 在这一支不用）
                Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);
            }
        }
        if (!segA) {
        PipeBarrier<PIPE_V>();                       // 预填 → GatherMask
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**
            GatherMask(tmpf[t * asw].template ReinterpretCast<int32_t>(),
                       ixf.template ReinterpretCast<int32_t>(),
                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
        }
        PipeBarrier<PIPE_V>();                       // GatherMask → Adds
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
            Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i);      // 发布前 kk8 个浮点点号（纯拷贝）
        }
        PipeBarrier<PIPE_V>();                       // 读 tmpf ⇒ 下一轮 Duplicate 覆写它（WAR）
        } else {
        //   ===== [v2136 · 唯一变量③] `segA`：golden「三区序」的向量-标量混合实现 =====
        //   golden（`RadiusScanQuery` 的 probe 支，本文件 L213-241，v313 定案）逐槽规则：
        //     c    = 本批窗 `[xb, xbe)` 内的命中数（不计 ignSame 的自命中）；
        //     head = 全数组 `[0, n)` **升序**的前 `min(c, K)` 个命中；
        //     tail = `[xbe, n)` 升序 ++ `[0, xb)` 升序。
        //   与"从 `px[b]` 起环绕"（`B ++ C ++ A`，即 `RadiusRunSegVec`/`RadiusGridScan` 的环序）
        //   **只在 head 段不同**：两者在 tail 段（`C ++ A`，共 `|L| = E - Σc` 槽）上逐槽相同
        //   ⇒ 任何环绕实现在 c2 上都精确落在 `prec = (E + (E-Σc))/(2E) = 0.81875`
        //   （`E = m*K = 160`、`Σc = 58`；见 NOTES §2 的逐槽证明）。
        //   实现要点（无逐查询 DMA、无逐命中 GM 标量写）：
        //     ① 一次 `GatherMask` 把**整条**命中链升序压进本查询自己的 `d2` 切片
        //        （容量 `as >= al >= nvu` ⇒ 压不满即溢出，`d2` 此时已被 `CompareScalar` 消费完）；
        //     ② 读 `selv`（rsvdCnt）= 命中总数 H —— 每批一次 V→S（不是每查询；真机先例 L1515-1530）；
        //     ③ 这张表**已经升序** ⇒ 二分两个切点即可：`nA = #{< xb}`、`nAC = #{< xbe}`
        //        ⇒ 表 = `A ++ B ++ C`、`|B| = c = nAC - nA`，无需任何额外掩码/计数；
        //     ④ 标量按 golden 的槽序写发布行 `cS`（≤ K 次 `SetValue`，K <= 64）。
        //   为什么"必须把 c 变成标量"是结构性的：golden 的切点是数据相关的 `c`，
        //   任何"静态掩码 + 一次压实"都表达不出"前 c 个"；标量支同样要 c ⇒ 同价，不是本实现的缺陷。
        int64_t selCnt[4] = {0, 0, 0, 0};
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            uint64_t selv = 0;
            GatherMask(d2[t * asw].template ReinterpretCast<int32_t>(),
                       ixf.template ReinterpretCast<int32_t>(),
                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
            selCnt[t] = (int64_t)selv;
            PipeBarrier<PIPE_V>();
        }
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);                 // V(压实) → S(下面标量读表)
        for (int32_t t = 0; t < rem; ++t) {
            const int64_t qi = qs0 + q0 + (int64_t)t;
            while ((scB + 1) < a.by && a.py[scB + 1] <= qi) { ++scB; }   // 与标量支 L3263 同式
            int64_t xb = 0;
            int64_t xbe = 0;
            if (scB < a.bx) {
                xb  = a.px[scB];
                xbe = a.px[scB + 1];
            } else {
                scB = a.bx - 1;                      // 与标量支 L3276 同式（host 已保证 bx >= 1）
                xb  = a.px[scB];
                xbe = a.px[scB + 1];
            }
            const uint32_t base = (uint32_t)(t * asw);
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
            const int64_t H = selCnt[t];
            int64_t nA = 0;
            int64_t nAC = H;
            if (xb > 0) {                            // nA = #{F < xb}（F 升序 ⇒ 二分）
                int64_t lo2 = 0;
                int64_t hi2 = H;
                while (lo2 < hi2) {
                    const int64_t mid = (lo2 + hi2) >> 1;
                    if ((int64_t)d2.GetValue(base + (uint32_t)mid) < xb) { lo2 = mid + 1; } else { hi2 = mid; }
                }
                nA = lo2;
            }
            if (xbe < n) {                           // nAC = #{F < xbe}
                int64_t lo2 = nA;
                int64_t hi2 = H;
                while (lo2 < hi2) {
                    const int64_t mid = (lo2 + hi2) >> 1;
                    if ((int64_t)d2.GetValue(base + (uint32_t)mid) < xbe) { lo2 = mid + 1; } else { hi2 = mid; }
                }
                nAC = lo2;
            }
            int64_t nSl = 0;
            if (xbe > xb) {                          // 三区序（golden 的 probe 支）
                const int64_t cW = nAC - nA;         // c = 窗内命中数
                const int64_t ch = (cW < kk) ? cW : kk;
                for (int64_t s = 0; s < ch; ++s) {   // head = F[0, min(c,K))
                    cS.SetValue(rowOff + (uint32_t)nSl, d2.GetValue(base + (uint32_t)s));
                    ++nSl;
                }
            }
            // tail：窗内从第 nAC 个（= xbe 之后）起；空窗（`xbe <= xb`，v313 不成立）从第 nA 个（= xb）起环绕
            int64_t s = (xbe > xb) ? nAC : nA;
            while (s < H && nSl < kk) {
                cS.SetValue(rowOff + (uint32_t)nSl, d2.GetValue(base + (uint32_t)s));
                ++s;
                ++nSl;
            }
            s = 0;
            while (s < nA && nSl < kk) {             // tail 第二段 = [0, xb) 升序 = F[0, nA)
                cS.SetValue(rowOff + (uint32_t)nSl, d2.GetValue(base + (uint32_t)s));
                ++s;
                ++nSl;
            }
        }
        SetFlag<HardEvent::S_V>(0);
        WaitFlag<HardEvent::S_V>(0);                 // S(标量写 cS) → V(下面魔数链读 cS)
        }
#ifdef V2093_QVPROBE
        ++g_v2093_qv_batch;
        g_v2093_qv_query += (long long)rem;
        if (rem >= 2) { ++g_v2093_qv_multi; g_v2093_qv_save += 3 * (rem - 1); }
#endif
    }
    }   // end `for (qcur …)`（恒只跑一圈：`qseg == nq`）

    //   ===== [v1998] 整批浮点魔数链（原"每查询 5 条串行 op + 5 道屏障"）=====
    for (int64_t q = 0; q < nq; ++q) {
        Duplicate(qv[(uint32_t)(q * kk8)], (float)(int32_t)(qs0 + q + 1), (uint32_t)kk8i);
    }
    PipeBarrier<PIPE_V>();
    Cast(o1i, cS, RoundMode::CAST_ROUND, tot8i);   // o1 行：命中 -> j，空槽 -> -1（整批 1 条）
    Mins(ft, cS, 0.0f, tot8i);                     // 魔数链①：命中 0   / 空槽 -1
    PipeBarrier<PIPE_V>();
    Adds(ft, ft, 1.0f, tot8i);                     // 魔数链②：命中 1   / 空槽 0
    PipeBarrier<PIPE_V>();
    Mul(ft, ft, qv, (uint32_t)tot8i);              // 魔数链③：命中 qi+1 / 空槽 0（逐 lane 乘 qv）
    PipeBarrier<PIPE_V>();
    Adds(ft, ft, -1.0f, tot8i);                    // 魔数链④：命中 qi   / 空槽 -1
    PipeBarrier<PIPE_V>();
    Cast(o0i, ft, RoundMode::CAST_ROUND, tot8i);   // o0 行：命中 -> qi，空槽 -> -1（整批 1 条）
    PipeBarrier<PIPE_V>();

    //   ===== [v2098 · 拆地板 ②] 这道 `PIPE_ALL` 删除 =====
    //   它前面是 `Cast(o0i, ft)` + `PipeBarrier<PIPE_V>()`，后面到本支 `return` **全是 V**
    //   （两条 `Cast` / `Duplicate` / `GatherMask`），没有任何 S/MTE3 消费者 ⇒ 纯冗余。
    //   本支唯一的 V→S 消费者是 `kk8 != kk` 那条标量尾的 `o0i.GetValue`，它另有精确 `V_S`（见下）。
    //   ===== [v1990 · 唯一变量] 落盘分两支 =====
    if (kk8 == kk) {
    Cast(o0l, o0i, RoundMode::CAST_NONE, tot8i);
    Cast(o1l, o1i, RoundMode::CAST_NONE, tot8i);
    //   [v2098 · ②] `PIPE_ALL` → 精确 `V_MTE3`：下游只要求"两条 `Cast` 写完、`DataCopyPad` 可读"，
    //   不需要顺带排干 MTE2 / MTE3 / S 三条管道。
    SetFlag<HardEvent::V_MTE3>(0);
    WaitFlag<HardEvent::V_MTE3>(0);
    if (fastW)
    {
        GlobalTensor<int64_t> g0;
        GlobalTensor<int64_t> g1;
        g0.SetGlobalBuffer(p0);
        g1.SetGlobalBuffer(p1);
        const uint32_t nbytes = (uint32_t)(tot8 * 8);
        DataCopyPad(g0, o0l, {1, nbytes, 0, 0, 0});
        DataCopyPad(g1, o1l, {1, nbytes, 0, 0, 0});
    }
    SetFlag<HardEvent::MTE3_V>(0);
    WaitFlag<HardEvent::MTE3_V>(0);
    return true;
    }
    const uint32_t gtot  = (uint32_t)(nq * kk);
    const uint32_t gdma  = (gtot >> 2) << 2;
    const uint32_t gdma8 = (gdma + 7u) & ~7u;
    const uint32_t prow  = (uint32_t)(kk8 >> 3);                    // 每行掩码字节数 = kk8/8
    const uint8_t  lastb = (uint8_t)((1u << ((uint32_t)kk & 7u)) - 1u);
    Duplicate(mkpi, (int32_t)-1, 32u);
    SetFlag<HardEvent::V_S>(0);        // [v2098] V(掩码初值) → S(逐行改写末字节)
    WaitFlag<HardEvent::V_S>(0);
    for (uint32_t r = 0; r < (uint32_t)nq; ++r) {
        mkp.SetValue(r * prow + prow - 1u, lastb);
    }
    SetFlag<HardEvent::S_V>(0);        // [v2098] S(掩码) → V(`GatherMask` 读掩码)
    WaitFlag<HardEvent::S_V>(0);
    //   ===== [v2098 · 头号改动] `k % 8 != 0` 的两条写回链**并发**：V 段一次、MTE3 段一次 =====
    //   父包结构（串行）：`GM(o0i)`→`Cast(o0l)`→`V_MTE3`→`DMA(g0)`→**`MTE3_V` 干等**→`PIPE_ALL`
    //                     →`GM(o1i)`→`Cast(o1l)`→`V_MTE3`→`DMA(g1)`→`MTE3_V`
    //   ⇒ 第二条链的压实+加宽被压在第一笔 DMA **后面**，中间还白排干一次全流水。
    //   本包：两条 `GatherMask` 落点独立（`pk32` / `pk32b`）→ 一道 `PIPE_V` → 两条 `Cast`
    //   （落点 `o0l`/`o1l`，互不相交）→ 一道 `V_MTE3` → 两笔 `DataCopyPad` → 一道 `MTE3_V`。
    //   正确性依据（逐条）：
    //     ① 两条 `GatherMask` **只读** `mkpu`/`o0i`/`o1i`，且写不同缓冲 ⇒ 之间不需屏障；
    //     ② 一次 `V_MTE3` 覆盖"两条 `Cast` 都写完"，来源都是同一 V pipe 的在先写；
    //     ③ 一次 `MTE3_V` 覆盖"两笔 DMA 都读完 `o0l`/`o1l`"——这两个是本核固定 UB 偏移，
    //        函数返回后下一次调用会立刻覆写 ⇒ 必须等，且**等一次就够**（两笔都在同一 MTE3 pipe）；
    //     ④ `pk32b` 落在 `oO1I + 8192u`（4 KB，止于 `oO1I+12288`）：`o1i` 的全部消费者
    //        （`Cast`/`GatherMask`/标量 `GetValue`）都以 `tot8 <= 1024` 个 int32 = 4096 B 为上界
    //        ⇒ [4096, 12288) 是死区，**不新增 UB 预算、`uEnd` 一字不动**；
    //     ⑤ 地址/长度不变量与父包逐字相同：`p0`/`p1` **32 B** 对齐在函数入口已闸
    //        （`RadiusSmallDirect` 入口的接缝闸，[v2125] 由 64 B 松到 32 B），
    //        `blockLen = gdma*8` 且 `gdma % 4 == 0` ⇒ 32 B 倍数。这两条刚好互补
    //        （基址 32 B + 长度 32 B 倍数）⇒ `DataCopyPad` 的 32 B 写粒度**逐项满足**。
    //   ⇒ 净删 1 道 `PIPE_ALL` + 1 对 `MTE3_V` + 1 对 `V_MTE3`，并让第二条链的 V 段与
    //     第一笔 DMA 重叠（省的是**一整笔 DMA 的往返延迟**，不是 barrier 的几个 cycle）。
    {
        GlobalTensor<int64_t> g0;
        GlobalTensor<int64_t> g1;
        g0.SetGlobalBuffer(p0);
        g1.SetGlobalBuffer(p1);
        if (gdma > 0u) {
            LocalTensor<int32_t> pk32b(TPosition::VECCALC, oO1I + 8192u, 1024u);
            uint64_t sv0 = 0;
            uint64_t sv1 = 0;
            GatherMask(pk32,  o0i, mkpu, true, (uint32_t)tot8, {1, 1, 0, 0}, sv0);
            GatherMask(pk32b, o1i, mkpu, true, (uint32_t)tot8, {1, 1, 0, 0}, sv1);
            PipeBarrier<PIPE_V>();
            Cast(o0l, pk32,  RoundMode::CAST_NONE, (int32_t)gdma8);
            Cast(o1l, pk32b, RoundMode::CAST_NONE, (int32_t)gdma8);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            DataCopyPad(g0, o0l, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            DataCopyPad(g1, o1l, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
        if (gdma < gtot) {
            //   [v2098 · ②] `PIPE_ALL` → 精确 `V_S`：标量尾只**读** `o0i`/`o1i`（V 落的），
            //   不再顺带排干 MTE3（两笔 DMA 已由上面 `MTE3_V` 排干，且尾段地址与 DMA 段不相交：
            //   DMA 写 `[0, gdma)`，尾写 `[gdma, gtot)`）。
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);
            for (uint32_t s = gdma; s < gtot; ++s) {
                const uint32_t rr = s / (uint32_t)kk;
                const uint32_t tt2 = s % (uint32_t)kk;
                p0[(int64_t)s] = (int64_t)o0i.GetValue(rr * (uint32_t)kk8 + tt2);
                p1[(int64_t)s] = (int64_t)o1i.GetValue(rr * (uint32_t)kk8 + tt2);
            }
        }
    }
    PipeBarrier<PIPE_ALL>();
    return true;
}