# -*- coding: utf-8 -*-
"""把 `RadiusC6Ub2DGrid` 插进 `ops/radius/v2147-c6-ub2d/op_kernel/radius.cpp`（一次性生成脚本）。
   只改这一份文件；其它 3 个上传文件必须与父包逐字节相同（脚本末尾自检）。"""
import hashlib
import io
import os
import sys

PKG = 'ops/radius/v2147-c6-ub2d'
PAR = 'ops/radius/v2136-c2-thin-unlock'
KF = PKG + '/op_kernel/radius.cpp'

ARM = r'''
// ======== [v2147 · c6 唯一变量] `RadiusC6Ub2DGrid`：UB **行带索引**（0 SyncAll / 0 GM scratch）========
//   父包 `ops/radius/v2136-c2-thin-unlock` 的 c6 现行路 = `RadiusUbDirect`（全点 UB 驻留 + **逐查询全扫**）。
//   本臂的**唯一变量**：查询之前先用「每核一次」的向量化**稳定分带**把点按 y 压成 `gy` 条带
//   （`gy` 由 bbox 自适应，8..64），查询只扫 `iy-1..iy+1` 这三条带（≈ `3/gy` 的点），
//   再对三条带各自的前 `k` 个命中做 3 路归并。
//
//   定理 1（正确性）：若 `bandH > r`，任何命中都满足 `|y_j - y_i| <= r < bandH`，而带边界间距恰为
//     `bandH` ⇒ 区间 `(y_i - r, y_i + r)` 至多跨过 1 个边界 ⇒ 命中点必落在 `iy-1..iy+1`；
//     三条带内 j 各自升序（稳定压实的性质）⇒ 三路归并取前 `k` = 扫描序（j 升序）的 first-K，
//     与 `RadiusUbDirect` 逐槽同解。距离链与它**逐 op 相同**（`Adds/Mul/Add/CompareScalar(LE)`）。
//   定理 2（收益）：`RadiusUbDirect` 每查询要 `ceil(n/512)` 个 512-lane 块（n=8192 ⇒ 16 块 = 32768 lane）；
//     本臂每查询 3 个块、每块 ≈ `n/gy` lane（gy=64 ⇒ 384 lane，约 1/85 的 lane），代价是约 170 cycle/查询的
//     **固定**开销（带定位 + 每查询 1 次 V→S + 3 路归并 + 2k 次标量存回）⇒ 只有 `n >= 3072` 才划算，
//     故闸门把 `n < 3072` 直接挡掉（fail-closed：父臂原样跑，一格都不变慢）。
//
//   闸门全部**在写 GM 之前**返回 ⇒ 任何不匹配的形状既不写错也不变慢；分带后还有一道
//   「最大带 > 3 倍均值 ⇒ 剪枝失效」的健康闸（同样在写 GM 之前）。
template <int DD, bool FP16>
__aicore__ inline bool RadiusC6Ub2DGrid(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                        int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if constexpr (DD != 2 || FP16) { return false; } else {
    //   ===== 与 `RadiusUbDirect` 逐条相同的入口闸（少一条就多一种写错/写崩的可能）=====
    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }
    if (((reinterpret_cast<uint64_t>(a.o0) & 63u) != 0u) ||
        ((reinterpret_cast<uint64_t>(a.o1) & 63u) != 0u)) { return false; }
    if (a.seg || a.bx != 1 || a.by != 1) { return false; }
    if (a.ignSame) { return false; }
    if (!(a.r > 0.0f) || !(a.r2 < 1.0e29f)) { return false; }
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const int64_t mm = a.m;
    if (n < 3072 || n > 8192) { return false; }   // 定理 2：n 小则每查询固定开销压不过全扫
    if (kk <= 0 || kk > 8) { return false; }      // 3 路归并的预算
    if ((kk & 7) == 0) { return false; }          // kk ∈ [1,7] ⇒ 行跨步恒 = kk（无 padding、无压实）
    if (mm <= 0) { return false; }
    (void)qs0; (void)qs1; (void)a1; (void)b1;
    if (a0 == 0 && b0 == 0) { return true; }      // 与父臂同：`Process()` 慢路的接缝调用直接放行

    const int32_t kk32 = (int32_t)kk;
    const int64_t bn_u  = a.bn;
    const int64_t bid_u = a.bid;
    if (bn_u <= 0 || bid_u < 0 || bid_u >= bn_u) { return false; }
    if ((mm / bn_u) * (int64_t)kk <= 7) { return false; }
    // 行首对齐：`qa * kk * 8 B` 必须是 32 B 的倍数（父臂同一式子，逐字照抄）
    const int32_t qa = ((kk32 & 7) == 0) ? 1 : (((kk32 & 3) == 0) ? 2 : (((kk32 & 1) == 0) ? 4 : 8));
    const int64_t raw0 = mm * bid_u / bn_u;
    const int64_t raw1 = mm * (bid_u + 1) / bn_u;
    int64_t q0 = ((raw0 + qa - 1) / qa) * qa;
    int64_t q1 = ((raw1 + qa - 1) / qa) * qa;
    if (q1 > mm) { q1 = mm; }
    if (q1 <= q0) { return true; }
    const int64_t nq = q1 - q0;

    const uint32_t alN  = (uint32_t)(((n + 511) / 512) * 512);   // 512 的倍数，<= 8192
    const int32_t  CAPN = (int32_t)alN + 8;                      // 末尾 8 lane 哨兵槽（GRID_FAR）
    constexpr int32_t CH  = 4096;   // 点 DMA 分块点数
    constexpr int32_t GRP = 16;     // 每组查询数
    constexpr int32_t SQ  = 512;    // 单次查询扫描的 lane 上限
    constexpr int32_t GYM = 64;     // 带数上限

    //   ===== UB 布局（全部 32 B 对齐；账见 NOTES.md §3）=====
    const int32_t uMK   = 0;        // 1024  掩码（分带用 alN 位 / 查询用 64 B）
    const int32_t uC0   = 1024;     // 32800 第 0 通道（x）
    const int32_t uC1   = 33824;    // 32800 第 1 通道（y）
    const int32_t uORD  = 66624;    // 32800 恒等字节偏移表 ordS（4*i；载入期复用为分块偏移表）
    const int32_t uORDD = 99424;    // 32800 压实偏移表 ordD（载入期复用为 raw 交错块）
    const int32_t uHIT  = 132224;   // 6144  3 条带 × 512 的命中**字节偏移**
    const int32_t uHITT = 138368;   // 2048  补扫暂存
    const int32_t uCX   = 140416;   // 2048  通道 0 取值
    const int32_t uCY   = 142464;   // 2048  通道 1 取值
    const int32_t uD2   = 144512;   // 2048  (x-xi)^2
    const int32_t uTT   = 146560;   // 2048  (y-yi)^2
    const int32_t uROWI = 148608;   // 512   rowI（GRP*8 = 128 槽）
    const int32_t uROWJ = 149120;   // 512   rowJ
    const int32_t uPK64 = 149632;   // 1024  int64 暂存（128 槽）
    const int32_t uYI   = 150656;   // 128   y 分块（GRP*2）
    const int32_t uEnd  = 150784;
    static_assert(uEnd <= 188 * 1024, "v2147 UB budget violated");

    LocalTensor<uint8_t> mk  (TPosition::VECCALC, uMK, 1024u);
    LocalTensor<uint32_t> mkU = mk.template ReinterpretCast<uint32_t>();
    LocalTensor<float>   c0  (TPosition::VECCALC, uC0, (uint32_t)CAPN);
    LocalTensor<float>   c1  (TPosition::VECCALC, uC1, (uint32_t)CAPN);
    LocalTensor<int32_t> ordS(TPosition::VECCALC, uORD,  (uint32_t)CAPN);
    LocalTensor<int32_t> ordD(TPosition::VECCALC, uORDD, (uint32_t)CAPN);
    LocalTensor<uint32_t> ordDU = ordD.template ReinterpretCast<uint32_t>();
    LocalTensor<float>   raw (TPosition::VECCALC, uORDD, (uint32_t)(CH * DD));   // 载入期复用 ordD
    LocalTensor<int32_t> ixc (TPosition::VECCALC, uORD,  (uint32_t)CH);          // 载入期复用 ordS
    LocalTensor<uint32_t> ixcU = ixc.template ReinterpretCast<uint32_t>();

    //   ===== ① 交错 x 分块 DMA + 去交错（与 `RadiusUbDirect` L3013-3047 逐字同形）=====
    {
        GlobalTensor<float> gx;
        gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
        for (int32_t j = 0; j < 8; ++j) { ixc.SetValue((uint32_t)j, j * (int32_t)(DD * 4)); }
        PipeBarrier<PIPE_ALL>();
        for (uint32_t sp = 8u; sp < (uint32_t)CH; sp <<= 1) {
            const uint32_t cnt = (((uint32_t)CH - sp) < sp) ? ((uint32_t)CH - sp) : sp;
            const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
            Adds(ixc[sp], ixc, (int32_t)sp * (int32_t)(DD * 4), c8);
            PipeBarrier<PIPE_V>();
        }
        PipeBarrier<PIPE_V>();
        for (int64_t base = 0; base < n; base += CH) {
            const int64_t left = n - base;
            const int64_t cnt  = (left < CH) ? left : CH;
            const uint32_t nf  = (uint32_t)(((cnt * DD) + 7) & ~((int64_t)7));
            DataCopy(raw, gx[(uint32_t)(base * DD)], nf);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            if (base + cnt >= n) {
                const uint32_t pf  = (uint32_t)((n >> 6) << 6);   // 64 lane 对齐（= 256 B）
                const uint32_t pfl = (uint32_t)(alN - pf);
                if (pfl > 0u) {
                    Duplicate(c0[pf], GRID_FAR, pfl);
                    Duplicate(c1[pf], GRID_FAR, pfl);
                    PipeBarrier<PIPE_V>();
                }
            }
            Gather(c0[(uint32_t)base], raw, ixcU, 0u, (uint32_t)cnt);
            Gather(c1[(uint32_t)base], raw, ixcU, 4u, (uint32_t)cnt);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);
            WaitFlag<HardEvent::V_MTE2>(0);
        }
        PipeBarrier<PIPE_ALL>();
        c0.SetValue((uint32_t)alN, GRID_FAR);   // 末尾哨兵槽：所有「补 8 位」的填充 lane 都指向它
        c1.SetValue((uint32_t)alN, GRID_FAR);
        PipeBarrier<PIPE_ALL>();
    }

    //   ===== ② 恒等字节偏移表 ordS[i] = 4*i（倍长 `Adds`，不用 `Muls`/`CreateVecIndex`）=====
    for (int32_t j = 0; j < 8; ++j) { ordS.SetValue((uint32_t)j, j * 4); }
    PipeBarrier<PIPE_ALL>();
    for (uint32_t sp = 8u; sp < (uint32_t)alN; sp <<= 1) {
        const uint32_t cnt = (((uint32_t)alN - sp) < sp) ? ((uint32_t)alN - sp) : sp;
        const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
        Adds(ordS[sp], ordS, (int32_t)sp * 4, c8);
        PipeBarrier<PIPE_V>();
    }
    PipeBarrier<PIPE_V>();

    //   ===== ③ y 的 bbox（33 次 UB 标量读，一次性）→ 带数 `gy` + 阈值表 =====
    float ylo = 0.0f;
    float yhi = 0.0f;
    {
        ylo = c1.GetValue(0u);
        yhi = ylo;
        for (int32_t t = 0; t < 32; ++t) {
            const int64_t idx = (n * (int64_t)t) / 32;
            const float   yv  = c1.GetValue((uint32_t)idx);
            if (yv < ylo) { ylo = yv; }
            if (yv > yhi) { yhi = yv; }
        }
        const float yv9 = c1.GetValue((uint32_t)(n - 1));
        if (yv9 < ylo) { ylo = yv9; }
        if (yv9 > yhi) { yhi = yv9; }
    }
    const float spanY = yhi - ylo;
    if (!(spanY > 0.0f)) { return false; }        // 全部点同一个 y ⇒ 分带无意义（父臂更合适）

    int32_t gy = GYM;
    {
        const float rSafe = a.r * 1.02f;          // 定理 1 的余量：bandH 必须**严格** > r
        const float gs    = spanY / rSafe;
        if (gs < (float)GYM) {
            if (!(gs > 7.0f)) { return false; }   // 点太少/太密（span < 8.16r）⇒ 剪枝没有意义
            gy = (int32_t)gs;
        }
    }
    if (gy < 8 || gy > GYM) { return false; }
    const float bandH = spanY / (float)gy;
    if (!(bandH > a.r * 1.02f)) { return false; }

    float   thrA[GYM];
    int32_t bsA[GYM];
    int32_t bcA[GYM];
    for (int32_t b = 0; b < gy; ++b) { thrA[b] = 0.0f; bsA[b] = 0; bcA[b] = 0; }
    for (int32_t b = 0; b + 1 < gy; ++b) { thrA[b] = ylo + bandH * (float)(b + 1); }

    //   ===== ④ 稳定分带：逐带 `CompareScalar(< thr)` + `GatherMask` 压实到 ordD =====
    //   每个点只被扫一次（分块互斥），尾部补到 8 的 lane 指向 ordS 里 `>= n` 的**哨兵偏移**（= 4*alN），
    //   于是这些填充 lane 在查询期取到的是 `GRID_FAR` ⇒ 永不命中（所以「补 8 位」不影响任何语义）。
    {
        const int32_t SENT = (int32_t)(alN * 4u);
        int32_t p = 0;
        int32_t b = 0;
        for (; b + 1 < gy; ++b) {
            const int32_t cnt = (int32_t)(n - (int64_t)p);
            bsA[b] = p;
            if (cnt <= 0) { bcA[b] = 0; continue; }
            int32_t done = 0;
            int32_t got  = 0;
            while (done < cnt) {
                const int32_t lim  = ((cnt - done) < 4096) ? (cnt - done) : 4096;
                const uint32_t lim8 = (uint32_t)((lim + 7) & ~7);
                CompareScalar(mk, c1[(uint32_t)(p + done)], thrA[b], CMPMODE::LT, lim8);
                PipeBarrier<PIPE_V>();
                uint64_t selv = 0;
                GatherMask(ordD[(uint32_t)(p + got)], ordS[(uint32_t)(p + done)], mkU, true, lim8,
                           {1, 1, 0, 0}, selv);
                PipeBarrier<PIPE_ALL>();
                int32_t nd = (int32_t)selv;
                if (nd < 0) { nd = 0; }
                if (nd > (int32_t)lim8) { nd = (int32_t)lim8; }
                got  += nd;
                done += (int32_t)lim8;
            }
            bcA[b] = got;
            const int32_t pn = (p + got + 7) & ~7;
            for (int32_t t = p + got; t < pn; ++t) { ordD.SetValue((uint32_t)t, SENT); }
            p = pn;
        }
        // 最后一条带 = 剩下的全部（原序），掩码恒真 ⇒ `CompareScalar(c1 <= +3e38)` = 全 1
        bsA[b] = p;
        {
            const int32_t cnt = (int32_t)(n - (int64_t)p);
            bcA[b] = (cnt > 0) ? cnt : 0;
            int32_t done = 0;
            int32_t got  = 0;
            while (done < cnt) {
                const int32_t lim  = ((cnt - done) < 4096) ? (cnt - done) : 4096;
                const uint32_t lim8 = (uint32_t)((lim + 7) & ~7);
                CompareScalar(mk, c1[(uint32_t)(p + done)], 3.0e38f, CMPMODE::LE, lim8);
                PipeBarrier<PIPE_V>();
                uint64_t selv = 0;
                GatherMask(ordD[(uint32_t)(p + got)], ordS[(uint32_t)(p + done)], mkU, true, lim8,
                           {1, 1, 0, 0}, selv);
                PipeBarrier<PIPE_ALL>();
                int32_t nd = (int32_t)selv;
                if (nd < 0) { nd = 0; }
                if (nd > (int32_t)lim8) { nd = (int32_t)lim8; }
                got  += nd;
                done += (int32_t)lim8;
            }
            const int32_t pn = (p + got + 7) & ~7;
            for (int32_t t = p + got; t < pn; ++t) { ordD.SetValue((uint32_t)t, SENT); }
        }
        PipeBarrier<PIPE_ALL>();
    }

    //   ===== ⑤ 健康闸：分布过偏 ⇒ 剪枝失效（仍在写 GM 之前，fail-closed）=====
    {
        int32_t mx = 0;
        for (int32_t b = 0; b < gy; ++b) { if (bcA[b] > mx) { mx = bcA[b]; } }
        if ((int64_t)mx * (int64_t)gy > (int64_t)3 * n) { return false; }
    }

    LocalTensor<int32_t> hitJ (TPosition::VECCALC, uHIT,  (uint32_t)(3 * SQ));
    LocalTensor<int32_t> hitT (TPosition::VECCALC, uHITT, (uint32_t)SQ);
    LocalTensor<float>   cx   (TPosition::VECCALC, uCX, (uint32_t)SQ);
    LocalTensor<float>   cy   (TPosition::VECCALC, uCY, (uint32_t)SQ);
    LocalTensor<float>   d2   (TPosition::VECCALC, uD2, (uint32_t)SQ);
    LocalTensor<float>   tt   (TPosition::VECCALC, uTT, (uint32_t)SQ);
    LocalTensor<int32_t> rowI (TPosition::VECCALC, uROWI, 128u);
    LocalTensor<int32_t> rowJ (TPosition::VECCALC, uROWJ, 128u);
    LocalTensor<int64_t> pk64 (TPosition::VECCALC, uPK64, 128u);
    LocalTensor<float>   yi   (TPosition::VECCALC, uYI,  (uint32_t)(GRP * 2));

    GlobalTensor<float>  gy4;
    GlobalTensor<uint16_t> gyh;
    if (FP16) {
        gyh.SetGlobalBuffer(reinterpret_cast<__gm__ uint16_t *>(a.y));
    } else {
        gy4.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
    }

    for (int64_t gb = 0; gb < nq; gb += GRP) {
        const int64_t qg = q0 + gb;
        const int64_t gn = ((nq - gb) < GRP) ? (nq - gb) : GRP;
        // ---- 本组 y（与 `RadiusUbDirect` 同形：DMA 到 UB 后逐条标量读，避免逐查询 GM 标量读）----
        if (FP16) {
            const uint32_t ny = (uint32_t)(((gn * DD) + 7) & ~((int64_t)7));
            DataCopyPad(yi, gyh[(uint32_t)(qg * DD)], {1, (uint32_t)(gn * DD * 2u), 0, 0},
                        {false, 0, 0, 0});
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            (void)ny;
        } else {
            const uint32_t ny = (uint32_t)(((gn * DD) + 7) & ~((int64_t)7));
            DataCopy(yi, gy4[(uint32_t)(qg * DD)], ny);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
        }
        const uint32_t nrow = (uint32_t)(((gn * (int64_t)kk) + 7) & ~((int64_t)7));
        Duplicate(rowI, (int32_t)-1, nrow);
        Duplicate(rowJ, (int32_t)-1, nrow);
        PipeBarrier<PIPE_ALL>();

        for (int64_t qq = 0; qq < gn; ++qq) {
            const int64_t qi = qg + qq;
            const float yy0 = yi.GetValue((uint32_t)(qq * DD));
            const float yy1 = yi.GetValue((uint32_t)(qq * DD + 1));
            // ---- 带定位：与 ④ 用**同一张** float 阈值表 ⇒ 判定逐位一致 ----
            int32_t lo = 0;
            int32_t hi = gy - 1;
            while (lo < hi) {
                const int32_t mid = (lo + hi) >> 1;
                if (yy1 < thrA[mid]) { hi = mid; } else { lo = mid + 1; }
            }
            const int32_t iy  = lo;
            int32_t blo = iy - 1;
            if (blo < 0) { blo = 0; }
            int32_t bhi = iy + 1;
            if (bhi > gy - 1) { bhi = gy - 1; }
            const int32_t nb = bhi - blo + 1;
            int32_t hcnt[3];
            int32_t scan[3];
            uint64_t selvA[3];
            hcnt[0] = 0; hcnt[1] = 0; hcnt[2] = 0;
            scan[0] = 0; scan[1] = 0; scan[2] = 0;
            selvA[0] = 0; selvA[1] = 0; selvA[2] = 0;
            // ---- 三条带各扫第 1 块：共用**本查询唯一的一次** V→S ----
            for (int32_t s = 0; s < nb; ++s) {
                const int32_t b   = blo + s;
                const int32_t off = bsA[b];
                const int32_t len = bcA[b];
                const int32_t nch = (len < SQ) ? len : SQ;
                const int32_t nchR = (nch + 7) & ~7;
                scan[s] = nch;
                if (nchR > 0) {
                    Gather(cx, c0, ordDU[(uint32_t)off], 0u, (uint32_t)nchR);
                    Gather(cy, c1, ordDU[(uint32_t)off], 0u, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    Adds(d2, cx, -yy0, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    Mul(d2, d2, d2, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    Adds(tt, cy, -yy1, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    Mul(tt, tt, tt, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    Add(d2, d2, tt, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    CompareScalar(mk, d2, a.r2, CMPMODE::LE, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    GatherMask(hitJ[(uint32_t)(s * SQ)], ordD[(uint32_t)off], mkU, true, (uint32_t)nchR,
                               {1, 1, 0, 0}, selvA[s]);
                    PipeBarrier<PIPE_V>();
                }
            }
            PipeBarrier<PIPE_ALL>();
            for (int32_t s = 0; s < nb; ++s) {
                int32_t h = (int32_t)selvA[s];
                if (h < 0) { h = 0; }
                if (h > kk32) { h = kk32; }   // 带内 j 升序 ⇒ 只留前 k 个就够归并
                hcnt[s] = h;
            }
            // ---- 补扫：某条带第 1 块没扫完且命中不足 k（稠密档才会走到）----
            for (int32_t s = 0; s < nb; ++s) {
                const int32_t b   = blo + s;
                const int32_t off = bsA[b];
                const int32_t len = bcA[b];
                int32_t c = scan[s];
                int32_t h = hcnt[s];
                while (c < len && h < kk32) {
                    const int32_t nch  = ((len - c) < SQ) ? (len - c) : SQ;
                    const int32_t nchR = (nch + 7) & ~7;
                    Gather(cx, c0, ordDU[(uint32_t)(off + c)], 0u, (uint32_t)nchR);
                    Gather(cy, c1, ordDU[(uint32_t)(off + c)], 0u, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    Adds(d2, cx, -yy0, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    Mul(d2, d2, d2, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    Adds(tt, cy, -yy1, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    Mul(tt, tt, tt, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    Add(d2, d2, tt, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    CompareScalar(mk, d2, a.r2, CMPMODE::LE, (uint32_t)nchR);
                    PipeBarrier<PIPE_V>();
                    uint64_t selv = 0;
                    GatherMask(hitT, ordD[(uint32_t)(off + c)], mkU, true, (uint32_t)nchR,
                               {1, 1, 0, 0}, selv);
                    PipeBarrier<PIPE_ALL>();
                    int32_t nh = (int32_t)selv;
                    if (nh < 0) { nh = 0; }
                    if (nh > (kk32 - h)) { nh = kk32 - h; }
                    for (int32_t t = 0; t < nh; ++t) {
                        hitJ.SetValue((uint32_t)(s * SQ + h), hitT.GetValue((uint32_t)t));
                        ++h;
                    }
                    hcnt[s] = h;
                    c += nch;
                }
            }
            // ---- 3 路归并（各带前 k 个命中已按 j 升序）⇒ 写回本查询的行 ----
            int32_t hp[3];
            int32_t hv[3];
            hp[0] = 0; hp[1] = 0; hp[2] = 0;
            hv[0] = 0x7FFFFFFF; hv[1] = 0x7FFFFFFF; hv[2] = 0x7FFFFFFF;
            for (int32_t s = 0; s < nb; ++s) {
                if (hcnt[s] > 0) { hv[s] = (int32_t)(hitJ.GetValue((uint32_t)(s * SQ)) >> 2); }
            }
            const uint32_t rof = (uint32_t)(qq * (int64_t)kk);
            for (int32_t t = 0; t < kk32; ++t) {
                int32_t best = -1;
                int32_t bj   = 0x7FFFFFFF;
                for (int32_t s = 0; s < nb; ++s) {
                    if (hv[s] < bj) { bj = hv[s]; best = s; }
                }
                if (best < 0) { break; }
                rowI.SetValue(rof + (uint32_t)t, (int32_t)qi);
                rowJ.SetValue(rof + (uint32_t)t, bj);
                ++hp[best];
                if (hp[best] < hcnt[best]) {
                    hv[best] = (int32_t)(hitJ.GetValue((uint32_t)(best * SQ + hp[best])) >> 2);
                } else {
                    hv[best] = 0x7FFFFFFF;
                }
            }
            PipeBarrier<PIPE_ALL>();
        }

        // ---- 本组落盘（与 `RadiusUbDirect` L3268-3313 的 `kpad == kk32` 支逐字同形）----
        const uint32_t gtot  = (uint32_t)(gn * (int64_t)kk);
        const uint32_t gdma  = (uint32_t)((gtot >> 2) << 2);
        const uint32_t gdma8 = (gdma + 7u) & ~7u;
        if (gdma > 0u) {
            PipeBarrier<PIPE_ALL>();
            Cast(pk64, rowI, RoundMode::CAST_NONE, (int32_t)gdma8);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g0;
                g0.SetGlobalBuffer(a.o0);
                DataCopyPad(g0[(uint32_t)(qg * kk)], pk64, {1, (uint32_t)(gdma * 8u), 0, 0, 0});
            }
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
            PipeBarrier<PIPE_ALL>();
            Cast(pk64, rowJ, RoundMode::CAST_NONE, (int32_t)gdma8);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g1;
                g1.SetGlobalBuffer(a.o1);
                DataCopyPad(g1[(uint32_t)(qg * kk)], pk64, {1, (uint32_t)(gdma * 8u), 0, 0, 0});
            }
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
        if (gdma < gtot) {
            PipeBarrier<PIPE_ALL>();
            for (uint32_t s = gdma; s < gtot; ++s) {
                const int32_t r = (int32_t)(s / (uint32_t)kk32);
                const int32_t t = (int32_t)(s % (uint32_t)kk32);
                const uint32_t ro = (uint32_t)(r * kk32 + t);
                a.o0[(qg * kk) + (int64_t)s] = (int64_t)rowI.GetValue(ro);
                a.o1[(qg * kk) + (int64_t)s] = (int64_t)rowJ.GetValue(ro);
            }
        }
        PipeBarrier<PIPE_ALL>();
    }
    return true;
    }
}
'''

ANCHOR = """    return true;
    }
}
#endif  // RADIUS_HAVE_VEC

template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
"""

NEW = """    return true;
    }
}
""" + ARM + """#endif  // RADIUS_HAVE_VEC

template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
"""

DISPATCH_OLD = """    // ===== [v1982 · M3] c6 专用臂：全点 UB 驻留 + 命名 `bid/bn` 全局等分 =====
    if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2))) {
        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }
"""

DISPATCH_NEW = """    // ===== [v2147 · 唯一变量] c6 先试「UB 行带索引」臂（fail-closed，挡在 `RadiusUbDirect` 之前）=====
    if constexpr (!SMALL_US && !USE_CSR) {
        if (RadiusC6Ub2DGrid<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }
    // ===== [v1982 · M3] c6 专用臂：全点 UB 驻留 + 命名 `bid/bn` 全局等分 =====
    if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2))) {
        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }
"""


def main():
    txt = io.open(KF, 'r', encoding='utf-8', newline='').read()
    if 'RadiusC6Ub2DGrid' in txt:
        print('ALREADY PATCHED')
        return 1
    if txt.count(ANCHOR) != 1:
        print('ANCHOR count =', txt.count(ANCHOR))
        return 2
    txt = txt.replace(ANCHOR, NEW)
    if txt.count(DISPATCH_OLD) != 1:
        print('DISPATCH count =', txt.count(DISPATCH_OLD))
        return 3
    txt = txt.replace(DISPATCH_OLD, DISPATCH_NEW)
    assert '\r' not in txt
    with io.open(KF, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    # 自检：4 个文件、CRLF=0、其余 3 个与父包逐字节相同
    files = ['op_host/radius.cpp', 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
             'op_kernel/tiling_key_radius.h']
    tot = 0
    for f in files:
        p = PKG + '/' + f
        b = open(p, 'rb').read()
        tot += len(b)
        crlf = b.count(b'\r\n')
        m = hashlib.md5(b).hexdigest()
        same = b == open(PAR + '/' + f, 'rb').read()
        print('%-34s %7d  crlf=%d  md5=%s  same_as_parent=%s' % (f, len(b), crlf, m, same))
    print('TOTAL BYTES =', tot, ' (limit 390000)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
