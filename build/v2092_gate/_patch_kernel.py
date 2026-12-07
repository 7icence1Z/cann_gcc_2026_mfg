# -*- coding: utf-8 -*-
# 把 `ops/radius/v2092-f2-c6-q32p128/op_kernel/radius.cpp` 里的 `RadiusUbDirect` 整块替换成
# v2092 的多档短前缀版本。**只**动这一段（从 `// ======== [v1982 · 模块 M3]` 到紧随其后的
# `#endif  // RADIUS_HAVE_VEC`），host/tiling 三个文件一个字节都不碰。
# 输出强制 LF（A6 要求 CRLF == 0）。
import io
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2092-f2-c6-q32p128')
KER = os.path.join(PKG, 'op_kernel', 'radius.cpp')

START = '// ======== [v1982 · 模块 M3] UB 直扫臂 `RadiusUbDirect`'
ENDLN = '#endif  // RADIUS_HAVE_VEC'

NEW = r'''// ======== [v2092 · F2] 多档短前缀批量预扫（T1/T2/T3）+ **零重扫**慢路 + V/MTE3 双缓冲重叠 ========
//   血统：`ops/radius/v2072-t11-combo`（父包）。本包**只**替换 `RadiusUbDirect<2,false>` 的函数体；
//   `op_host/radius.cpp` / `op_kernel/radius_tiling.h` / `op_kernel/tiling_key_radius.h` 与父包逐字节相同。
//
//   唯一变量（结构）：父包是「一档 512 前缀批量预扫 + 逐查询慢路（**永远从 0 重扫**）」，
//   本包换成三档**两两不交**的批量预扫 + 从已覆盖上界续扫的慢路：
//     T1: 16 查询 × [0,256)     = 4096 lane（每条查询的掩码 256 bit = 32 B，32 B 对齐）
//     T2:  8 查询 × [256,768)   = 4096 lane（掩码  8 × 64 B）
//     T3:  4 查询 × [768,1792)  = 4096 lane（掩码  4 × 128 B）
//     慢路：**从 1792 起**按 4×512 块续扫（唯一走慢路的查询，其已压进 `rowJ` 的命中一条不丢、
//           一个点也不重扫）
//   ⇒ 单查询实际取点 = `[0,256) ∪ [256,768) ∪ [768,1792) ∪ [1792,…)` = **[0, 扫到哪) 的单段前缀**，
//     「零重扫」= 三档窗口两两不交 ∧ 慢路基址 == 前几档并集的上界。门禁第 ⑨ 条用 numpy 逐例复算
//     `eval 总 lane` 做正反两头夹逼（多算一个点 / 少算一个点都会不等）。
//
//   为什么不是 `TB=32 × B=128`（包名里的 q32p128）：`CompareScalar` 的掩码切片必须 32 B 对齐 ⇒
//   128 bit/查询 = 16 B，奇数 `t` 的切片落在 16 B 边界上（真机 WA 面，AGENTS §4 第 1 条）。
//   改成 256 bit/查询 = 32 B 严格对齐；代价是每批最多 16 条查询（4096 lane 上限），
//   T2/T3 再按 8/4 递降以减小「批次宽度浪费」（每批最多浪费 7/3 条查询的槽位）。
//
//   为什么必须有 T2/T3（T16 = `v2088-t16-combo` 的判题事实）：只把 B1 缩到 256 而不补第二档，
//   命中数 `k` 落在 `[256,512)` 的查询全部掉进慢路，而旧慢路第一步永远从 0 重扫 ⇒ 判题 **+74 µs**。
//   本包把 `[256,1792)` 也批量算掉，慢路才第一次真正"从已覆盖处续扫"（预期：c6 218.5 → ~120 µs）。
//
//   第二处改动（与上者同源、不可拆）：写回双缓冲。`pk64` 两块 = `uPK64`(A) + 载入后空闲的 `uIXC`(B)，
//   `DataCopyPad(o0)` 的 MTE3 与 `Cast(rowJ)` 的 V **重叠**；`MTE3_V` 用 id 0/1 各管一块，
//   延到组末（标量尾之后）再等。先例：`v1360-c6w` L1215-1242 用 0..3 四条 `MTE3_V` flag。
template <int DD, bool FP16>
__aicore__ inline bool RadiusUbDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (DD != 2) { return false; }
    if (FP16) { return false; }
    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }
    if (((reinterpret_cast<uint64_t>(a.o0) & 63u) != 0u) ||
        ((reinterpret_cast<uint64_t>(a.o1) & 63u) != 0u)) { return false; }
    if (a.seg || a.bx != 1 || a.by != 1) { return false; }
    if (a.ignSame) { return false; }
    if (!(a.r > 0.0f) || !(a.r2 < 1.0e29f)) { return false; }
    const int64_t n  = a.n;
    const int64_t kk = a.k;
    const int64_t mm = a.m;
    if (n < 512 || n > 8192) { return false; }   // c6 判题机分箱 n < 8192（v534-nruler）
    if (kk <= 0 || kk > 32) { return false; }
    if (mm <= 0) { return false; }
    (void)qs0; (void)qs1; (void)a1; (void)b1;
    //   ===== [v1978 · M4 致命修 1/3] `Process()` 慢路的**接缝调用**直接放行 =====
    if (a0 == 0 && b0 == 0) { return true; }
    if ((kk & 7) == 0) { return false; }

    const int32_t kk32 = (int32_t)kk;
    const int32_t kpad = ((kk32 + 7) >> 3) << 3;   // 行跨步：整 32 B
    const int32_t qa = ((kk32 & 7) == 0) ? 1 : (((kk32 & 3) == 0) ? 2 : (((kk32 & 1) == 0) ? 4 : 8));
    //   ===== [v1978 · M4 致命修 2/3] 分区依据 `qs0/qs1` → `bid/bn` **全局等分** =====
    const int64_t bn_u  = a.bn;
    const int64_t bid_u = a.bid;
    if (bn_u <= 0 || bid_u < 0 || bid_u >= bn_u) { return false; }
    if ((mm / bn_u) * (int64_t)kk <= 7) { return false; }
    const int64_t raw0 = mm * bid_u / bn_u;
    const int64_t raw1 = mm * (bid_u + 1) / bn_u;
    int64_t q0 = ((raw0 + qa - 1) / qa) * qa;
    int64_t q1 = ((raw1 + qa - 1) / qa) * qa;
    if (q1 > mm) { q1 = mm; }
    if (q1 <= q0) { return true; }
    const int64_t nq = q1 - q0;

    const uint32_t alN = (uint32_t)(((n + 511) / 512) * 512);   // 512 的倍数，<= 8192
    //   ===== [v1994 / v2000 / v2092] T1/T2/T3 的窗口上界 1792：n 不够就整段补 `GRID_FAR` =====
    //   `c0/c1` 的物理槽是 8192 float（32768 B），`alP ≤ 8192` 恒成立 ⇒ **零新增 UB**。
    if (alN < 512u) { return false; }
    const uint32_t alP = (alN < 1792u) ? 1792u : alN;

    const int32_t uMK   = 0;        // 1024   命中掩码（alN 位；T1/T2/T3 复用它前 512 B）
    const int32_t uIXI  = 1024;     // 32896  恒等表（alN+32 冗余，倍长末轮向上取整留隙）
    const int32_t uC0   = 33920;    // 32768  x0（物理 8192 float ⇒ 装得下 alP = 1792）
    const int32_t uC1   = 66688;    // 32768  x1
    const int32_t uRAW  = 99456;    // 32768  载入期 = raw 分块（4096 点）；**载入后 = d2b[4096]+ttb[4096]**
    const int32_t uIXC  = 132224;   // 16384  载入期 = 分块字节偏移表；**载入后 = pk64B（v2092 双缓冲 B）**
    const int32_t uT0   = 148608;   // 16384  **载入后 = tmp8[4096]（8×512 / 4×1024 / 16×256 int32）**
    const int32_t uT1   = 156800;   // 8192   tmp1（慢路 j 行压实）= tmp8 的后 1/2
    const int32_t uD2   = 164992;   // 2048   d2（512 lane）
    const int32_t uTT   = 167040;   // 2048   tt（512 lane）
    const int32_t uROWA = 169088;   // 2048   rowI
    const int32_t uROWB = 171136;   // 2048   空闲
    const int32_t uROWJ = 179712;   // 4096   rowJ = GRP*kpad + 512 槽 padding
    const int32_t uMKB  = 173184;   // 128    静态重排掩码（GRP*kpad 位）
    const int32_t uPK32 = 173312;   // 2048   压缩后 int32 暂存
    const int32_t uPK64 = 175360;   // 4096   压缩后 int64 暂存（A）
    const int32_t uYI   = 179456;   // 256    y 分块
    const int32_t uEnd  = 183808;   // 179712 + (GRP*kpad+512)*4 = 183808 < 188 KB
    static_assert(uEnd <= 188 * 1024, "v1970 UB budget violated");

    constexpr int32_t CH  = 4096;   // 点 DMA 分块点数
    constexpr int32_t GRP = 16;     // 每组查询数

    //   ===== [v2052 · 唯一变量] 常量行号模板 `tmpl` 的 UB 槽 =====
    const int32_t uTMPL = uEnd;                    // 183808（32 B 对齐）
    const int32_t uEndT = uTMPL + GRP * 32 * 4;    // 185856（kpad 最坏 32）
    static_assert(uEndT <= 188 * 1024, "v2052 tmpl UB budget violated");

    LocalTensor<uint8_t> mk  (TPosition::VECCALC, uMK,  (uint32_t)(alN >> 3));
    LocalTensor<int32_t> ixi (TPosition::VECCALC, uIXI, (uint32_t)alP);   // [v2092] 长度按 alP
    //   声明（槽 32896 B 装得下 alP ≤ 8192）；**[0,alN) 之外是垃圾**，但 T2/T3 在 n 小的例子里
    //   读到的那些 lane 全是 `GRID_FAR` ⇒ 掩码恒 0 ⇒ 垃圾下标一个都不会被 gather（见 NOTES §4）。
    LocalTensor<float>   c0  (TPosition::VECCALC, uC0,  (uint32_t)alP);
    LocalTensor<float>   c1  (TPosition::VECCALC, uC1,  (uint32_t)alP);
    LocalTensor<float>   raw (TPosition::VECCALC, uRAW, (uint32_t)(CH * DD));
    LocalTensor<int32_t> ixc (TPosition::VECCALC, uIXC, (uint32_t)CH);
    LocalTensor<uint32_t> ixcU = ixc.template ReinterpretCast<uint32_t>();           // Gather 的偏移表视图
    LocalTensor<int32_t> cqi (TPosition::VECCALC, uRAW, (uint32_t)alN);   // 复用 raw
    LocalTensor<uint32_t> mkw = mk.template ReinterpretCast<uint32_t>();            // 掩码字视图

    for (int32_t j = 0; j < 8; ++j) { ixi.SetValue((uint32_t)j, j); }
    PipeBarrier<PIPE_ALL>();
    for (uint32_t sp = 8u; sp < (uint32_t)alN; sp <<= 1) {
        const uint32_t cnt = (((uint32_t)alN - sp) < sp) ? ((uint32_t)alN - sp) : sp;
        const int32_t  c8  = (int32_t)((cnt + 7u) & ~7u);
        Adds(ixi[sp], ixi, (int32_t)sp, c8);
        PipeBarrier<PIPE_V>();
    }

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
                const uint32_t pfl = (uint32_t)(alP - pf);        // [v2092] 铺到 alP 而不只是 alN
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
    }

    //   ===== [v1982 · 修 3/4] 清位循环按**字节归属**精确清；`Duplicate` 改整 128 B 满铺 =====
    LocalTensor<uint8_t> mkp (TPosition::VECCALC, uMKB, 128u);
    if (kpad != kk32) {
        Duplicate(mkp.template ReinterpretCast<int32_t>(), (int32_t)-1, 32u);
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

    LocalTensor<int32_t> rowI(TPosition::VECCALC, uROWA, (uint32_t)(GRP * kpad));
    LocalTensor<int32_t> rowJ(TPosition::VECCALC, uROWJ, (uint32_t)(GRP * kpad + 512));
    LocalTensor<int32_t> pk32(TPosition::VECCALC, uPK32, (uint32_t)(GRP * kpad));
    LocalTensor<int64_t> pk64A(TPosition::VECCALC, uPK64, (uint32_t)(GRP * kpad));
    LocalTensor<int64_t> pk64B(TPosition::VECCALC, uIXC, (uint32_t)(GRP * kpad));   // [v2092] 双缓冲 B
    LocalTensor<float>   d2  (TPosition::VECCALC, uD2, 512);
    LocalTensor<float>   tt  (TPosition::VECCALC, uTT, 512);
    LocalTensor<int32_t> tmp0(TPosition::VECCALC, uT0, 2048);
    LocalTensor<int32_t> tmp1(TPosition::VECCALC, uT1, 2048);
    LocalTensor<float>   yi  (TPosition::VECCALC, uYI, (uint32_t)(GRP * DD));
    //   ===== [v2052 · 唯一变量] 常量行号模板 `tmpl` =====
    LocalTensor<int32_t> tmpl(TPosition::VECCALC, uTMPL, (uint32_t)(GRP * kpad));

    LocalTensor<float>   d2b (TPosition::VECCALC, uRAW,         4096);
    LocalTensor<float>   ttb (TPosition::VECCALC, uRAW + 16384, 4096);
    LocalTensor<int32_t> tmp8(TPosition::VECCALC, uT0,          4096);
    LocalTensor<uint8_t>  mkb8(TPosition::VECCALC, uMK, 512u);
    LocalTensor<uint32_t> mkbu = mkb8.template ReinterpretCast<uint32_t>();

    //   ===== [v2052 · 唯一变量] 常量行号模板的**每核一次**初始化 =====
    for (int32_t r = 0; r < GRP; ++r) {
        Duplicate(tmpl[(uint32_t)(r * kpad)], r, (uint32_t)kpad);
    }
    PipeBarrier<PIPE_V>();

    for (int64_t gb = 0; gb < nq; gb += GRP) {
        const int64_t qg = q0 + gb;
        const int64_t gn = ((nq - gb) < GRP) ? (nq - gb) : GRP;
        {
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
                    float y0 = 0.0f, y1 = 0.0f, y2 = 0.0f;
                    RadiusLoadPoint<2, false>(a.y, qg + t, y0, y1, y2);
                    yi.SetValue((uint32_t)(t * DD), y0);
                    yi.SetValue((uint32_t)(t * DD + 1), y1);
                }
                PipeBarrier<PIPE_ALL>();
            }
        }
        //   ===== [v2052 · 唯一变量] 本组 `gn` 条查询的 `rowI` 一次填满（i = 全局查询号）=====
        Adds(rowI, tmpl, (int32_t)qg, (uint32_t)(gn * kpad));
        PipeBarrier<PIPE_V>();
        const uint32_t allMask = (uint32_t)((1u << (uint32_t)gn) - 1u);
        uint32_t doneMask = 0u;
        int32_t  hAcc[GRP];
        for (int32_t t = 0; t < GRP; ++t) { hAcc[t] = 0; }

        // ---------------- T1：16 条查询 × [0,256) = 4096 lane ----------------
        {
            const uint32_t nm1 = (uint32_t)gn;
            float y0v[GRP], y1v[GRP];
            for (uint32_t u = 0; u < nm1; ++u) {
                y0v[u] = yi.GetValue((uint32_t)(u * (uint32_t)DD));
                y1v[u] = yi.GetValue((uint32_t)(u * (uint32_t)DD + 1u));
            }
            for (uint32_t u = 0; u < nm1; ++u) { Adds(d2b[u * 256u], c0, -y0v[u], 256u); }
            PipeBarrier<PIPE_V>();
            Mul(d2b, d2b, d2b, nm1 * 256u);
            PipeBarrier<PIPE_V>();
            for (uint32_t u = 0; u < nm1; ++u) { Adds(ttb[u * 256u], c1, -y1v[u], 256u); }
            PipeBarrier<PIPE_V>();
            Mul(ttb, ttb, ttb, nm1 * 256u);
            PipeBarrier<PIPE_V>();
            Add(d2b, d2b, ttb, nm1 * 256u);
            PipeBarrier<PIPE_V>();
            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, nm1 * 256u);
            PipeBarrier<PIPE_V>();
            uint64_t selvV[GRP];
            for (uint32_t u = 0; u < nm1; ++u) { selvV[u] = 0; }
            //   `GatherMask` **直接落盘 `rowJ`**：写 [rof, rof+selv)，最多溢出到第 15 行后 256 槽
            //   （`rowJ` 有 512 槽 padding）⇒ 被后续各行自己的 gather 覆盖，末行也不会越界。
            for (uint32_t u = 0; u < nm1; ++u) {
                GatherMask(rowJ[(uint32_t)(u * (uint32_t)kpad)], ixi,
                           mkbu[u * 8u], true, 256u, {1, 1, 0, 0}, selvV[u]);
            }
            PipeBarrier<PIPE_ALL>();
            for (uint32_t u = 0; u < nm1; ++u) {
                const int32_t sv = (int32_t)selvV[u];
                if (sv >= kk32) { doneMask |= (1u << u); hAcc[u] = kk32; }
                else { hAcc[u] = sv; }
            }
            // [v2092-T1]
        }

        // ---------------- T2：8 条查询 × [256,768) = 4096 lane ----------------
        if ((doneMask & allMask) != allMask) {
            for (int64_t sb2 = 0; sb2 < gn; sb2 += 8) {
                if ((doneMask & allMask) == allMask) { break; }
                int32_t ml2[8];
                uint32_t nm2 = 0u;
                for (int64_t t = sb2; t < sb2 + 8 && t < gn; ++t) {
                    if (((doneMask >> (uint32_t)t) & 1u) == 0u) {
                        ml2[nm2] = (int32_t)t; ++nm2;
                    }
                }
                if (nm2 == 0u) { continue; }
                // [v2092-T2]
                float y0v[8], y1v[8];
                for (uint32_t u = 0; u < nm2; ++u) {
                    const uint32_t oy = (uint32_t)(ml2[u] * (int32_t)DD);
                    y0v[u] = yi.GetValue(oy);
                    y1v[u] = yi.GetValue(oy + 1u);
                }
                for (uint32_t u = 0; u < nm2; ++u) { Adds(d2b[u * 512u], c0[256], -y0v[u], 512u); }
                PipeBarrier<PIPE_V>();
                Mul(d2b, d2b, d2b, nm2 * 512u);
                PipeBarrier<PIPE_V>();
                for (uint32_t u = 0; u < nm2; ++u) { Adds(ttb[u * 512u], c1[256], -y1v[u], 512u); }
                PipeBarrier<PIPE_V>();
                Mul(ttb, ttb, ttb, nm2 * 512u);
                PipeBarrier<PIPE_V>();
                Add(d2b, d2b, ttb, nm2 * 512u);
                PipeBarrier<PIPE_V>();
                CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, nm2 * 512u);
                PipeBarrier<PIPE_V>();
                uint64_t selv2[8];
                for (uint32_t u = 0; u < nm2; ++u) { selv2[u] = 0; }
                for (uint32_t u = 0; u < nm2; ++u) {
                    GatherMask(tmp8[u * 512u], ixi[256],
                               mkbu[u * 16u], true, 512u, {1, 1, 0, 0}, selv2[u]);
                }
                PipeBarrier<PIPE_ALL>();
                //   **续扫**：把本档命中**接着** `rowJ` 已经攒下的 h 个命中往后放（不重扫、不丢）
                for (uint32_t u = 0; u < nm2; ++u) {
                    const int32_t tq = ml2[u];
                    int32_t h = hAcc[tq];
                    const uint32_t rof = (uint32_t)(tq * kpad);
                    int32_t need = (int32_t)selv2[u];
                    if (need > (kk32 - h)) { need = kk32 - h; }
                    for (int32_t t = 0; t < need; ++t) {
                        rowJ.SetValue(rof + (uint32_t)h + (uint32_t)t,
                                      tmp8.GetValue((uint32_t)(u * 512u) + (uint32_t)t));
                    }
                    h += need;
                    hAcc[tq] = h;
                    if (h >= kk32) {
                        doneMask |= (1u << (uint32_t)tq);
                        // [v2092-T2HIT]
                    }
                }
            }
        }

        // ---------------- T3：4 条查询 × [768,1792) = 4096 lane ----------------
        if (n > 768) {
            for (int64_t sb3 = 0; sb3 < gn; sb3 += 4) {
                if ((doneMask & allMask) == allMask) { break; }
                int32_t ml3[4];
                uint32_t nm3 = 0u;
                for (int64_t t = sb3; t < sb3 + 4 && t < gn; ++t) {
                    if (((doneMask >> (uint32_t)t) & 1u) == 0u) {
                        ml3[nm3] = (int32_t)t; ++nm3;
                    }
                }
                if (nm3 == 0u) { continue; }
                // [v2092-T3]
                float y0v[4], y1v[4];
                for (uint32_t u = 0; u < nm3; ++u) {
                    const uint32_t oy = (uint32_t)(ml3[u] * (int32_t)DD);
                    y0v[u] = yi.GetValue(oy);
                    y1v[u] = yi.GetValue(oy + 1u);
                }
                for (uint32_t u = 0; u < nm3; ++u) { Adds(d2b[u * 1024u], c0[768], -y0v[u], 1024u); }
                PipeBarrier<PIPE_V>();
                Mul(d2b, d2b, d2b, nm3 * 1024u);
                PipeBarrier<PIPE_V>();
                for (uint32_t u = 0; u < nm3; ++u) { Adds(ttb[u * 1024u], c1[768], -y1v[u], 1024u); }
                PipeBarrier<PIPE_V>();
                Mul(ttb, ttb, ttb, nm3 * 1024u);
                PipeBarrier<PIPE_V>();
                Add(d2b, d2b, ttb, nm3 * 1024u);
                PipeBarrier<PIPE_V>();
                CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, nm3 * 1024u);
                PipeBarrier<PIPE_V>();
                uint64_t selv3[4];
                for (uint32_t u = 0; u < nm3; ++u) { selv3[u] = 0; }
                for (uint32_t u = 0; u < nm3; ++u) {
                    GatherMask(tmp8[u * 1024u], ixi[768],
                               mkbu[u * 32u], true, 1024u, {1, 1, 0, 0}, selv3[u]);
                }
                PipeBarrier<PIPE_ALL>();
                for (uint32_t u = 0; u < nm3; ++u) {
                    const int32_t tq = ml3[u];
                    int32_t h = hAcc[tq];
                    const uint32_t rof = (uint32_t)(tq * kpad);
                    int32_t need = (int32_t)selv3[u];
                    if (need > (kk32 - h)) { need = kk32 - h; }
                    for (int32_t t = 0; t < need; ++t) {
                        rowJ.SetValue(rof + (uint32_t)h + (uint32_t)t,
                                      tmp8.GetValue((uint32_t)(u * 1024u) + (uint32_t)t));
                    }
                    h += need;
                    hAcc[tq] = h;
                    if (h >= kk32) {
                        doneMask |= (1u << (uint32_t)tq);
                        // [v2092-T3HIT]
                    }
                }
            }
        }

        // ---------------- 慢路：**从 1792 起**续扫（前三档已覆盖 [0,1792)，不重扫）----------------
        for (int32_t qq = 0; qq < (int32_t)gn; ++qq) {
            int32_t h = hAcc[qq];
            if (h >= kk32) { continue; }
            if (n <= 1792) { continue; }
            const int64_t qi = qg + (int64_t)qq;
            const float yy0 = yi.GetValue((uint32_t)(qq * (int32_t)DD));
            const float yy1 = yi.GetValue((uint32_t)(qq * (int32_t)DD + 1));
            const uint32_t rof = (uint32_t)(qq * kpad);
            // [v2092-SLOW]
            for (int64_t cb = 1792; cb < n && h < kk32; cb += 2048) {
                const int64_t clef = n - cb;
                const int32_t chunk = (int32_t)((clef < 2048) ? clef : 2048);
                const int32_t nb = (chunk + 511) >> 9;
                for (int32_t b = 0; b < nb; ++b) {
                    const int32_t base = (int32_t)cb + b * 512;
                    int32_t blen = chunk - b * 512;
                    if (blen > 512) { blen = 512; }
                    const uint32_t uof  = (uint32_t)base;
                    const uint32_t mbyte = uof >> 3;          // base 是 512 的倍数 ⇒ 32 B 对齐
                    Adds(d2, c0[uof], -yy0, (uint32_t)blen);
                    PipeBarrier<PIPE_V>();
                    Mul(d2, d2, d2, (uint32_t)blen);
                    PipeBarrier<PIPE_V>();
                    Adds(tt, c1[uof], -yy1, (uint32_t)blen);
                    PipeBarrier<PIPE_V>();
                    Mul(tt, tt, tt, (uint32_t)blen);
                    PipeBarrier<PIPE_V>();
                    Add(d2, d2, tt, (uint32_t)blen);
                    PipeBarrier<PIPE_V>();
                    CompareScalar(mk[mbyte], d2, a.r2, CMPMODE::LE, (uint32_t)blen);
                    PipeBarrier<PIPE_V>();   // WAR：下一轮 `Adds(d2)` 必须等本次 `CompareScalar` 读完 d2
                    // [v2092-SLOWCHUNK]
                    const uint32_t mword = mbyte >> 2;   // 掩码**字**偏移 = 字节偏移/4（64 B 对齐）
                    Duplicate(tmp1, (int32_t)-1, (uint32_t)kpad);
                    PipeBarrier<PIPE_V>();
                    uint64_t selv = 0;
                    GatherMask(tmp1, ixi[uof], mkw[mword], true,
                               (uint32_t)blen, {1, 1, 0, 0}, selv);
                    PipeBarrier<PIPE_ALL>();
                    int32_t need = (int32_t)selv;
                    if (need > (kk32 - h)) { need = kk32 - h; }
                    for (int32_t t = 0; t < need; ++t) {
                        rowJ.SetValue(rof + (uint32_t)h + (uint32_t)t, tmp1.GetValue((uint32_t)t));
                    }
                    h += need;
                }
            }
            hAcc[qq] = h;
        }

        // ---------------- 空槽 `(-1,-1)`（只补 [h,kk)，`rowI` 的 i 在组首已填）----------------
        for (int32_t qq = 0; qq < (int32_t)gn; ++qq) {
            const uint32_t rof = (uint32_t)(qq * kpad);
            for (int32_t t = hAcc[qq]; t < kk32; ++t) {
                rowI.SetValue(rof + (uint32_t)t, (int32_t)-1);
                rowJ.SetValue(rof + (uint32_t)t, (int32_t)-1);
                // [v2092-SHORT]
            }
        }
        PipeBarrier<PIPE_ALL>();

        // ---------------- 写回：pk64 双缓冲，`DataCopyPad(o0)` 的 MTE3 与 `Cast(rowJ)` 的 V 重叠 ----
        const uint32_t gtot  = (uint32_t)(gn * kk);
        const uint32_t gdma  = (uint32_t)((gtot >> 2) << 2);   // 16 B = 2 个 int64（32 B 写粒度的最小安全单位）
        const uint32_t gdma8 = (gdma + 7u) & ~7u;
        if (gdma > 0u) {
            if (kpad == kk32) {
                Cast(pk64A, rowI, RoundMode::CAST_NONE, (int32_t)gdma8);     // 死分支（kk&7 != 0）
            } else {
                uint64_t svpA = 0;
                GatherMask(pk32, rowI, mkp.template ReinterpretCast<uint32_t>(), true,
                           (uint32_t)(gn * kpad), {1, 1, 0, 0}, svpA);
                PipeBarrier<PIPE_V>();
                Cast(pk64A, pk32, RoundMode::CAST_NONE, (int32_t)gdma8);
            }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g0;
                g0.SetGlobalBuffer(a.o0);
                DataCopyPad(g0[(uint32_t)(qg * kk)], pk64A, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            }
            SetFlag<HardEvent::MTE3_V>(0);   // A 的 MTE3 读完成（延后到组末再等 ⇒ 下面 Cast 与之重叠）
            if (kpad == kk32) {
                Cast(pk64B, rowJ, RoundMode::CAST_NONE, (int32_t)gdma8);     // 死分支
            } else {
                uint64_t svpB = 0;
                GatherMask(pk32, rowJ, mkp.template ReinterpretCast<uint32_t>(), true,
                           (uint32_t)(gn * kpad), {1, 1, 0, 0}, svpB);
                PipeBarrier<PIPE_V>();
                Cast(pk64B, pk32, RoundMode::CAST_NONE, (int32_t)gdma8);
            }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            {
                GlobalTensor<int64_t> g1;
                g1.SetGlobalBuffer(a.o1);
                DataCopyPad(g1[(uint32_t)(qg * kk)], pk64B, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            }
            SetFlag<HardEvent::MTE3_V>(1);
        }
        //   `gtot % 4` 的尾巴（最多 3 个 int64 = 24 B < 32 B 写粒度）走标量；**不加 PIPE_ALL**，
        //   于是标量尾与上面两块 `pk64` 的 MTE3 写回重叠（父包在这里有一道 `PIPE_ALL`）。
        if (gdma < gtot) {
            for (int32_t qq = 0; qq < (int32_t)gn; ++qq) {
                for (int32_t t = kk32 - 1; t >= 0; --t) {
                    const uint32_t idx = (uint32_t)(qq * kpad + t);
                    if ((int32_t)(idx + 1u) <= (int32_t)gdma) { continue; }
                    const int64_t iv = (int64_t)rowI.GetValue(idx);
                    const int64_t jv = (int64_t)rowJ.GetValue(idx);
                    const uint32_t gl = (uint32_t)((qq * kk32 + t) + (int32_t)(qg * kk));
                    a.o0[gl] = iv;
                    a.o1[gl] = jv;
                }
            }
        }
        if (gdma > 0u) {
            WaitFlag<HardEvent::MTE3_V>(0);   // 两块 pk64 都空出来，下一组才能覆写
            WaitFlag<HardEvent::MTE3_V>(1);
        }
        PipeBarrier<PIPE_ALL>();
    }
    return true;
}
'''


def main():
    raw = io.open(KER, 'rb').read()
    md5_before = hashlib.md5(raw).hexdigest()
    s = raw.decode('utf-8')
    i = s.find(START)
    if i < 0:
        raise SystemExit('找不到 START 锚点')
    j = s.find(ENDLN, i)
    if j < 0:
        raise SystemExit('找不到 END 锚点')
    j += len(ENDLN)
    old = s[i:j]
    if old.count('\n') < 200:
        raise SystemExit('旧段只有 %d 行，锚点可疑' % old.count('\n'))
    if old.count(START) != 1 or old.count(ENDLN) != 1:
        raise SystemExit('旧段内锚点不唯一')
    body = NEW.rstrip('\n')
    # 红线自检：本段不许出现 unsigned<->float 强转
    for bad in ('(float)(uint32_t', '(float)(uint64_t', '(float)(uint16_t', '(float)(uint8_t',
                '(float)(unsigned', '(float)((uint32_t', '(int)(unsigned'):
        if bad in body:
            raise SystemExit('红线：出现 %s' % bad)
    for a in ('// [v2092-T1]', '// [v2092-T2]', '// [v2092-T2HIT]', '// [v2092-T3]',
              '// [v2092-T3HIT]', '// [v2092-SLOW]', '// [v2092-SLOWCHUNK]', '// [v2092-SHORT]'):
        if body.count(a) != 1:
            raise SystemExit('插桩锚点 %r 命中 %d 次' % (a, body.count(a)))
    out = s[:i] + body + '\n' + ENDLN + s[j:]
    # 只保留 LF
    out = out.replace('\r\n', '\n').replace('\r', '\n')
    b = out.encode('utf-8')
    if b'\r\n' in b:
        raise SystemExit('CRLF 清理失败')
    io.open(KER, 'wb').write(b)
    print('OLD %d B / %d lines  md5 %s' % (len(old.encode('utf-8')), old.count('\n'), hashlib.md5(old.encode('utf-8')).hexdigest()[:12]))
    print('NEW %d B / %d lines' % (len(body.encode('utf-8')), body.count('\n') + 1))
    print('FILE %d -> %d B   md5 %s -> %s' % (len(raw), len(b), md5_before[:12],
                                              hashlib.md5(b).hexdigest()[:12]))
    print('CRLF=%d  CR=%d' % (b.count(b'\r\n'), b.count(b'\r')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
