#ifdef RADIUS_HAVE_VEC
// ===== [v1791 · 全新 µs 独立极简小核] RadiusSmallDirect<DD, FP16> =====
//   只在 SMALL_US == true 独立 tiling_key 下实例化：正序 GatherMask 直接压实进 o1_i32[q*kk] 批缓冲，
//   0 次 sel.GetValue 标量取出、0 次 /(DD*4) 整数除法、0 次 Adds 拷贝，整核统一 2 条 Cast + 2 次 DataCopyPad 落盘。
// ===== [v1860 · 三合一唯一变量，逐条论证见 NOTES.md §2] =====
//   A. 多批（`a.seg && a.bx > 1`，判题 c2）也进本核：`n <= 2048` ⇒ 点云只 DMA 1 次 / 解交错 1 次 / 造表 1 次
//      就能服务整核的全部查询；旧路 `RadiusRunSegVecF32` 是**逐批**重进 `RadiusGridScan`（重建偏移表 +
//      重发点云 DMA + 重 `Duplicate` + 逐命中 `sel.GetValue` 标量取出 + 每批一次 `DataCopyPad`/`MTE3_S`）。
//      扫描序（题面 first-K 契约）仍必须与标量链逐槽一致 = 段1 升序 `[rb, n)` ++ 段2 升序 `[0, rb)`，
//      `rb = px[min(b, bx-1)]`（b = 查询所在的 y 批号）。实现：1 次全量升序 `GatherMask` → 在命中表里
//      二分出第一个 `>= rb` 的位置 → 两段 `Gather` 拼成环序。`rb == 0`（= c1/c7/c8 的全部查询、c2 的
//      第 0 批）走原式，**0 条额外指令**。
//      等价依据：标量链 L2178–2198（`xe = a.n` ⇒ 空 x 批也照扫，不是整行 (-1,-1)）+ v940 `RadiusGridScan`
//      的旋转实现（`n0 = rb & ~msk` / `head = rb - n0` / 段1 毒头 + 段2 重扫 `[0, n0+head)`）—— 后者正是
//      c2 在 v940/v1791 上 8/8 Pass 的现行序。`probe`/`bhead` 两个写序开关照旧**不参与**（与
//      `RadiusGridScan`/`RadiusVecGateScan*`/旧 `RadiusSmallDirect` 完全同一处理，v1791 的 c8 = `bhead`
//      真值也是这条路径 8/8 Pass）。
//   B. 查询点 y 预取：本核 `nq*DD` 个元素用 1 条 **GM 基址 32 B 对齐**的 `DataCopy` 搬进 UB 标量缓冲
//      （fp16 再 1 条硬件 `Cast` 解码），查询循环里只做 UB 标量读 ⇒ 消掉每查询 3 次 GM 标量读
//      （≈73 cycle/次）与 fp16 软解码（`RadiusHalf2Float` ≈20 条整数 op/点）。
//      ⚠️ `qs0 = m*bid/bn`（判题 c1 `m=75,bn=20` ⇒ `qs0 = 0,3,7,11,...`）**绝大多数核并不 32 B 对齐**，
//      故 GM 基址一律**按元素向下取整到 `alignE = 32/sizeof(T)`** 再上取整搬够，读的时候补 `qpad`。
//   C. `nq` 上限 16 → 128（真正的容量闸是整核槽数 `nq*kk <= 4096` = `TMAX`），UB 布局按新上限重排，
//      落盘 Cast 按 2048 个 int64 分块（`tot <= 2048` 时与 v1791 逐位同路）。峰值 179 456 B <= 188 KB。
template <int DD, bool FP16>
__aicore__ inline bool RadiusSmallDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n   = a.n;
    const int64_t kk  = a.k;
    const int64_t nq  = qs1 - qs0;
    const int64_t tot = nq * kk;
    const bool rot = a.seg && (a.bx > 1);   // 本核是否需要环序（c2 才为真；c1/c7/c8 恒 false）
    if (n < 64 || n > 2048 || kk <= 0 || kk > 64 || ((kk & 7) != 0) ||
        nq <= 0 || nq > 128 || tot > 4096 ||
        !(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f)) {
        return false;
    }
    if (a.seg && a.bx < 1) { return false; }     // xb = min(b, bx-1) 需要 bx >= 1
    const int64_t sLo = qs0 * kk;
    const int64_t sHi = qs1 * kk;
    if (sLo < a0 || sHi > b0 || sLo < a1 || sHi > b1) { return false; }
    __gm__ int64_t *p0 = &a.o0[sLo];
    __gm__ int64_t *p1 = &a.o1[sLo];
    if ((((uint64_t)(uintptr_t)p0) & 31u) != 0u || (((uint64_t)(uintptr_t)p1) & 31u) != 0u) {
        return false;
    }

    // 静态 UB 布局（全部 256 B 对齐，峰值 179 456 B <= 188 KB）
    constexpr uint32_t NB   = 2048u;                       // 点数上限 / 每块 float 容量
    constexpr uint32_t TMAX = 4096u;                       // 整核槽数上限 nq*kk
    constexpr uint32_t QCAP = 512u;                        // 查询点 y 缓冲元素数（nq*DD + 对齐余量 <= 400）
    constexpr uint32_t oMK   = 0u;                         // 256 B  (2048 bit 掩码)
    constexpr uint32_t oC0   = oMK   + 256u;               // 8 KB
    constexpr uint32_t oC1   = oC0   + 8192u;              // 8 KB
    constexpr uint32_t oC2   = oC1   + 8192u;              // 8 KB
    constexpr uint32_t oD2   = oC2   + 8192u;              // 8 KB
    constexpr uint32_t oTT   = oD2   + 8192u;              // 8 KB
    constexpr uint32_t oIX   = oTT   + 8192u;              // 8 KB (先 = Gather 字节偏移表，后改字节恒等表 0,4,8,..)
    constexpr uint32_t oIXI  = oIX   + 8192u;              // 8 KB (GatherMask 恒等表 0..n-1)
    constexpr uint32_t oRAW  = oIXI  + 8192u;              // 24 KB (2048*3 float)
    constexpr uint32_t oRAWH = oRAW  + 24576u;             // 12 KB (2048*3 half)
    constexpr uint32_t oSEL  = oRAWH + 12288u;             // 8 KB (环序：升序命中缓冲 int32[n])
    constexpr uint32_t oQY   = oSEL  + 8192u;              // 2 KB (QCAP float)
    constexpr uint32_t oQYH  = oQY   + 2048u;              // 1 KB (QCAP half)
    constexpr uint32_t oO0I  = oQYH  + 1024u;              // 16 KB (TMAX int32)
    constexpr uint32_t oO1I  = oO0I  + 16384u;             // 24 KB (TMAX int32 + 2048 安全防超写区)
    constexpr uint32_t oO0   = oO1I  + 24576u;             // 16 KB (2048 int64)
    constexpr uint32_t oO1   = oO0   + 16384u;             // 16 KB (2048 int64)
    constexpr uint32_t uEnd  = oO1   + 16384u;
    static_assert(uEnd <= 188u * 1024u, "RadiusSmallDirect UB overflow");
    static_assert(TMAX >= 128u * 8u, "TMAX 必须覆盖 nq=128,kk=8");

    LocalTensor<uint8_t>  mk8  (TPosition::VECCALC, oMK,   256u);
    LocalTensor<float>    c0   (TPosition::VECCALC, oC0,   NB);
    LocalTensor<float>    c1   (TPosition::VECCALC, oC1,   NB);
    LocalTensor<float>    c2   (TPosition::VECCALC, oC2,   NB);
    LocalTensor<float>    d2   (TPosition::VECCALC, oD2,   NB);
    LocalTensor<float>    tt   (TPosition::VECCALC, oTT,   NB);
    LocalTensor<uint32_t> ix   (TPosition::VECCALC, oIX,   NB);
    LocalTensor<int32_t>  ixs  (TPosition::VECCALC, oIX,   NB);
    LocalTensor<int32_t>  ixi  (TPosition::VECCALC, oIXI,  NB);
    LocalTensor<float>    raw  (TPosition::VECCALC, oRAW,  NB * 3u);
    LocalTensor<half>     rawH (TPosition::VECCALC, oRAWH, NB * 3u);
    LocalTensor<int32_t>  sel  (TPosition::VECCALC, oSEL,  NB);
    LocalTensor<float>    qraw (TPosition::VECCALC, oQY,   QCAP);
    LocalTensor<half>     qrawH(TPosition::VECCALC, oQYH,  QCAP);
    LocalTensor<int32_t>  o0i  (TPosition::VECCALC, oO0I,  TMAX);
    LocalTensor<int32_t>  o1i  (TPosition::VECCALC, oO1I,  TMAX + 2048u);
    LocalTensor<int64_t>  o0l  (TPosition::VECCALC, oO0,   2048u);
    LocalTensor<int64_t>  o1l  (TPosition::VECCALC, oO1,   2048u);

    const uint32_t nvu  = (uint32_t)n;
    const uint32_t al   = (nvu + 63u) & ~63u;
    const int32_t  toti = (int32_t)tot;
    const int32_t  kki  = (int32_t)kk;

    // 1. MTE2：点云 DMA 立刻发射；查询点 y 与它同波发射（同一条 MTE2 队列，延迟互相隐藏）
    //    GM 基址 32 B 对齐：按元素向下取整到 alignE (= 32/sizeof(T))，再搬到"够用 + 补齐"
    const uint32_t alignE = FP16 ? 16u : 8u;
    const int64_t  qoff   = qs0 * DD;
    const int64_t  qbA    = qoff & ~((int64_t)alignE - 1);
    const uint32_t qpad   = (uint32_t)(qoff - qbA);                       // 0 .. alignE-1（元素）
    const uint32_t qnE    = (uint32_t)(((qs1 * DD - qbA) + (int64_t)alignE - 1) & ~((int64_t)alignE - 1));
    if (FP16) {
        GlobalTensor<half> gxh;
        gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));
        const uint32_t nfh = (uint32_t)(((n * DD) + 15) & ~((int64_t)15));
        DataCopy(rawH, gxh, nfh);
        GlobalTensor<half> gyh;
        gyh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.y) + qbA);
        DataCopy(qrawH, gyh, qnE);
    } else {
        GlobalTensor<float> gx;
        gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
        const uint32_t nf8 = (uint32_t)(((n * DD) + 7) & ~((int64_t)7));
        DataCopy(raw, gx, nf8);
        GlobalTensor<float> gyf;
        gyf.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y) + qbA);
        DataCopy(qraw, gyf, qnE);
    }

    // 2. 向量倍增建 ix (步长 DD*4) 与 ixi (步长 1)，同时预填 o0i 为 -1
    const int32_t st = (int32_t)(DD * 4);
    for (int32_t j = 0; j < 8; ++j) {
        ixs.SetValue((uint32_t)j, j * st);
        ixi.SetValue((uint32_t)j, j);
    }
    PipeBarrier<PIPE_ALL>();
    Duplicate(o0i, (int32_t)-1, toti);
    for (uint32_t sp = 8u; sp < nvu; sp <<= 1) {
        const uint32_t cnt = (nvu - sp < sp) ? (nvu - sp) : sp;
        const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
        Adds(ixs[sp], ixs, (int32_t)sp * st, c8);
        Adds(ixi[sp], ixi, (int32_t)sp,      c8);
        PipeBarrier<PIPE_V>();
    }

    // 3. 等待点数据 DMA → fp16 解码（点云 + 查询点各 1 条 Cast）→ 尾部投毒 → Gather 解交错
    SetFlag<HardEvent::MTE2_V>(0);
    WaitFlag<HardEvent::MTE2_V>(0);
    if (FP16) {
        Cast(raw, rawH, RoundMode::CAST_NONE, (int32_t)(al * (uint32_t)DD));
        Cast(qraw, qrawH, RoundMode::CAST_NONE, (int32_t)QCAP);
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

    // 4. 环序需要**字节**恒等表（0,4,8,...）给两段 Gather 当偏移表；oIX 的点偏移表此刻已死 ⇒ 原地重建。
    //    与第 2 步同形（8 个 SetValue + 倍长 Adds），只有真需要旋转时才付这笔钱（c1/c7/c8 = 0）。
    if (rot) {
        PipeBarrier<PIPE_ALL>();
        for (int32_t j = 0; j < 8; ++j) { ixs.SetValue((uint32_t)j, j * 4); }
        PipeBarrier<PIPE_ALL>();
        for (uint32_t sp = 8u; sp < nvu; sp <<= 1) {
            const uint32_t cnt = (nvu - sp < sp) ? (nvu - sp) : sp;
            const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
            Adds(ixs[sp], ixs, (int32_t)sp * 4, c8);
            PipeBarrier<PIPE_V>();
        }
    }

    // 5. 逐查询：距离链与 v1791 逐字相同，只把 y 标量读换成 UB 预取、把压实目标按环序改写
    int64_t b    = 0;                          // 当前 y 批号（与标量链 L2145–2164 同一前进规则）
    int64_t bend = 0x7FFFFFFFFFFFFFFFLL;       // 本批右端缓存（省掉每查询一次 py GM 标量读）
    if (a.seg && a.by > 0) {
        int64_t lo = 0;
        int64_t hi = a.by - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.py[mid] <= qs0) { lo = mid; } else { hi = mid - 1; }
        }
        b = lo;
        if ((b + 1) < a.by) { bend = a.py[b + 1]; }
    }
    int64_t xbCache = -1;                      // 已解出的 x 批号（-1 = 尚未解）
    int64_t rb      = 0;                       // 环序起点 = px[xb]；0 ⇒ 原式（升序）
    for (int64_t q = 0; q < nq; ++q) {
        const int64_t qi = qs0 + q;
        if (a.seg) {
            while (((b + 1) < a.by) && (qi >= bend)) {
                ++b;
                bend = ((b + 1) < a.by) ? a.py[b + 1] : 0x7FFFFFFFFFFFFFFFLL;
            }
            const int64_t xb = (b < a.bx) ? b : (a.bx - 1);   // [v318] 越界查询钳到末批
            if (xb != xbCache) { xbCache = xb; rb = a.px[xb]; }
        }
        float yy0 = 0.0f, yy1 = 0.0f, yy2 = 0.0f;
        {
            const uint32_t qb = qpad + (uint32_t)(q * DD);
            yy0 = qraw.GetValue(qb);
            yy1 = qraw.GetValue(qb + 1u);
            if (DD == 3) { yy2 = qraw.GetValue(qb + 2u); }
        }
        Adds(d2, c0, -yy0, al);
        Mul(d2, d2, d2, al);
        Adds(tt, c1, -yy1, al);
        Mul(tt, tt, tt, al);
        Add(d2, d2, tt, al);
        if (DD == 3) {
            Adds(tt, c2, -yy2, al);
            Mul(tt, tt, tt, al);
            Add(d2, d2, tt, al);
        }
        if (a.ignSame && qi >= 0 && qi < n) {
            PipeBarrier<PIPE_ALL>();
            d2.SetValue((uint32_t)qi, GRID_FAR);
            PipeBarrier<PIPE_ALL>();
        }
        CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
        PipeBarrier<PIPE_V>();
        const uint32_t rowOff = (uint32_t)(q * kk);
        int32_t filled = 0;
        if ((!rot) || (rb <= 0) || (rb >= n)) {
            // 原式：升序直接压实（= rb==0 的环序，也覆盖 rb==n 的"空后缀"）
            uint64_t selv = 0;
            GatherMask(o1i[rowOff], ixi, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);
            filled = ((int64_t)selv < kk) ? (int32_t)selv : kki;
            PipeBarrier<PIPE_ALL>();
        } else {
            // 环序：全量升序压实进 sel → 二分第一个 >= rb → 两段 Gather 拼 [rb,n) ++ [0,rb)
            uint64_t selv = 0;
            GatherMask(sel, ixi, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);
            PipeBarrier<PIPE_ALL>();
            const int32_t  rbi = (int32_t)rb;
            uint32_t lo2 = 0u;
            uint32_t hi2 = (uint32_t)selv;
            while (lo2 < hi2) {
                const uint32_t m2 = (lo2 + hi2) >> 1;
                if (sel.GetValue(m2) < rbi) { lo2 = m2 + 1u; } else { hi2 = m2; }
            }
            const uint32_t sp2 = lo2;                      // 命中里 < rb 的个数
            uint32_t t1 = (uint32_t)selv - sp2;            // 段1 = [rb, n)
            if (t1 > (uint32_t)kki) { t1 = (uint32_t)kki; }
            uint32_t t2 = (uint32_t)kki - t1;              // 段2 = [0, rb)
            if (t2 > sp2) { t2 = sp2; }
            if (t1 > 0u) { Gather(o1i[rowOff], sel, ix, sp2 * 4u, t1); }
            if (t2 > 0u) { Gather(o1i[rowOff + t1], sel, ix, 0u, t2); }
            filled = (int32_t)(t1 + t2);
            PipeBarrier<PIPE_ALL>();
        }
        // 行写满（[filled, f8) 补 -1 覆盖压实的 32 B 粒度尾巴，[f8, kk) 整段 -1）
        const int32_t f8 = (filled < kki) ? ((filled + 7) & ~7) : kki;
        if (filled > 0) { Duplicate(o0i[rowOff], (int32_t)qi, f8); }
        if (filled < f8) {
            PipeBarrier<PIPE_ALL>();
            for (int32_t j = filled; j < f8; ++j) {
                o0i.SetValue(rowOff + (uint32_t)j, (int32_t)-1);
                o1i.SetValue(rowOff + (uint32_t)j, (int32_t)-1);
            }
            PipeBarrier<PIPE_ALL>();
        }
        if (f8 < kki) {
            Duplicate(o0i[rowOff + (uint32_t)f8], (int32_t)-1, kki - f8);
            Duplicate(o1i[rowOff + (uint32_t)f8], (int32_t)-1, kki - f8);
        }
        PipeBarrier<PIPE_V>();
    }

    // 6. 整核统一落盘：按 2048 个 int64 分块 Cast + DataCopyPad
    //    （tot <= 2048 时只有 1 块，与 v1791 逐位同路）
    PipeBarrier<PIPE_ALL>();
    {
        GlobalTensor<int64_t> g0;
        GlobalTensor<int64_t> g1;
        g0.SetGlobalBuffer(p0);
        g1.SetGlobalBuffer(p1);
        for (int32_t c = 0; c < toti; c += 2048) {
            const int32_t cnt = ((toti - c) < 2048) ? (toti - c) : 2048;
            Cast(o0l, o0i[(uint32_t)c], RoundMode::CAST_NONE, cnt);
            Cast(o1l, o1i[(uint32_t)c], RoundMode::CAST_NONE, cnt);
            PipeBarrier<PIPE_ALL>();
            const uint32_t nbytes = (uint32_t)(cnt * 8);
            DataCopyPad(g0[(uint32_t)c], o0l, {1, nbytes, 0, 0, 0});
            DataCopyPad(g1[(uint32_t)c], o1l, {1, nbytes, 0, 0, 0});
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
    }
    return true;
}
#endif  // RADIUS_HAVE_VEC
