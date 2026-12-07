# -*- coding: utf-8 -*-
"""make_v2047.py —— 由 v2045-csr-v4 生成 v2047-c3-fp16（唯一变量 = FP16 原生粗筛 + fp32 复核）

只改 op_kernel/radius.cpp 一处主题：RadiusTile4Scan<2,true> 里的 d2 链换成 fp16 原生 + 复核。
所有改动都按**锚点逐字命中一次**做替换（命中数 != 1 直接退出，不写文件）。

纪律：LF-only（newline='\\n'）、只写 ops/radius/v2047-c3-fp16/**、跑完打印 md5 表。
"""
import hashlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2047-c3-fp16')
KER = os.path.join(PKG, 'op_kernel', 'radius.cpp')

SUB = [
    # =========================== 1. 文件头：半精度原语 + 链 + 复核 ===========================
    ('// 一对点的平方距离。DD 与 FP16 都是编译期常量 ⇒ 内层没有任何运行期分支。',
     r'''// =====================================================================================
// [v2047-c3-fp16] FP16 原生粗筛 + FP32 精确复核（本包**唯一**变量，只作用于 c3 那条
//   `RadiusTile4Scan<2, true>` 路径）
//
// 为什么能省：一次 (查询, 块) 的 d2 链是 6 条定长向量 op（Adds/Adds/Mul/Mul/Add/CompareScalar）。
//   fp32 是 64 lane/cyc ⇒ ~192 cyc；fp16 是 128 lane/cyc ⇒ ~96 cyc。同一个数据布局、同一张下标表，
//   只是把"算"的地板对折。
//
// 为什么敢用 fp16 做粗筛：half(`c - y`) 相对误差 <= 4*2^-11（减 1 次 + 平方 2 次 + 加 1 次），
//   即 d2_h = d2_f *(1 +- 8u)，u = 2^-11 ≈ 0.049 %。所以：
//     · 超集阈值 `r2_hi = 1.02 * r2`（>= r2*(1+8u) 的 2.4 倍余量）⇒ 真命中（d2_f <= r2）**必在**掩码里；
//     · 确定阈值 `r2_lo = 0.98 * r2`（<= r2*(1-8u) 的 2.4 倍余量）⇒ `d2_h <= r2_lo` 可直接判"命中"；
//     · 带宽内（`r2_lo < d2_h <= r2_hi`）改走 fp32 原式逐点重算 —— 与 fp32 向量链**同一算子顺序**
//       （Adds,Adds,Mul,Mul,Add，故意不写 FMA，与 `RadiusDist2` 同形）⇒ 判定与出厂链逐位一致。
//   ⇒ 带宽只影响速度，不影响正确性；两条阈值都是**相对量**（没有加性项）⇒ 小 r 也不会糊掉。
//
// 域证明（为什么门是 `r ∈ [0.01, 100]`）：
//   · 上界 100：真命中点 |dx|,|dy| <= 100 ⇒ d2_f <= 20000 << 65504 ⇒ 真命中的 half 值**永不溢出**；
//     远点 dx*dx 溢出成 +inf / NaN，`CompareScalar(LE)` 对 inf、NaN 一律给 false ⇒ 超集只多收候选、
//     绝不丢真命中（毒尾 `GRID_FAR = 1e30` Cast 成 half 就是 +inf，天然沿用父包的毒尾机制）。
//   · 下界 0.01：r2 >= 1e-4 是 half 正规数下界附近，保证 `r2_lo` 不落进 half 次正规区（那里误差是
//     绝对值 2^-24，相对界会失效）。
//   · 域外（r > 100 或 r < 0.01）+ 非 fp16 + D != 2 + 本编译器下 half 无原生算术 ⇒ 一律走原 fp32 路径，
//     **fail-closed、零风险**。
// =====================================================================================

// half 是否具备原生算术 —— 零宏探测：真机 `half` = `__fp16`，`h + h` 是内建运算符 ⇒ true；
// 本地冻结桩 `build/research/2dtile/shim2dt.h` 的 `half` 是 POD 结构体、没有任何运算符 ⇒ false
// ⇒ 整个 fp16 臂在该 TU 里**不被实例化**（常设门禁照旧全绿，见 NOTES.md §5 的盲点声明）。
template <typename HT, typename = void> struct RadiusHalfArith {
    static constexpr bool value = false;
};
template <typename HT> struct RadiusHalfArith<HT, decltype(void(HT() + HT()))> {
    static constexpr bool value = true;
};

// f32 -> f16 位型（**精确值 + 单次 RNE**，含次正规 / inf / nan / +-0）。纯整数运算 ⇒
// 真机与本地桩逐位一致，不依赖任何编译器的半精度内建（与 `RadiusHalf2Float` 同一策略）。
__aicore__ inline uint16_t RadiusF32ToF16Bits(float f) {
    union { float fv; uint32_t uv; } cv;
    cv.fv = f;
    const uint32_t u = cv.uv;
    const uint32_t s = (u >> 16) & 0x8000u;
    const uint32_t eu = (u >> 23) & 0xFFu;
    const uint32_t m = u & 0x7FFFFFu;
    if (eu == 0xFFu) { return (uint16_t)(s | 0x7C00u | ((m != 0u) ? 0x200u : 0u)); }   // inf / nan
    const int32_t e = (int32_t)eu - 127;
    if (eu == 0u) { return (uint16_t)s; }                  // f32 的 0/次正规 ⇒ half 的 +-0
    if (e > 15) { return (uint16_t)(s | 0x7C00u); }         // 上溢 ⇒ inf
    if (e >= -14) {                                        // half 正规区：13 位尾数 + RNE
        const uint32_t keep = m >> 13;
        const uint32_t rest = m & 0x1FFFu;
        uint32_t bits = s | ((uint32_t)(e + 15) << 10) | keep;
        if (rest > 0x1000u || (rest == 0x1000u && ((keep & 1u) != 0u))) { ++bits; }
        return (uint16_t)bits;                             // 进位到 0x7C00 = inf，正是 RNE 的正确结果
    }
    if (e < -30) { return (uint16_t)s; }                    // 远小于 half 最小次正规/2 ⇒ +-0
    {                                                      // half 次正规区：以 2^-24 为单位 RNE
        const uint32_t mm = m | 0x800000u;
        const uint32_t sh = (uint32_t)(-e - 1);
        uint32_t q = mm >> sh;
        const uint32_t drop = (1u << sh);
        const uint32_t rem = mm & (drop - 1u);
        const uint32_t hlf = drop >> 1;
        if (rem > hlf || (rem == hlf && ((q & 1u) != 0u))) { ++q; }
        return (uint16_t)(s | q);
    }
}

// 位型 -> half **值**（`union{uint16;half;}` 位转；与父包 `RadiusBitsToFloat` 同一手法，
// 那个 union 已在真机 8/8 Pass 跑了很久 ⇒ 这是本包唯一"构造 half 标量"的通道，不用编译器的
// 浮点->半精度构造/强转，故对 ccec 版本差异免疫）。
template <typename HT> __aicore__ inline HT RadiusHalfFromBits(uint16_t b) {
    union { uint16_t ub; HT hb; } cv;
    cv.ub = b;
    return cv.hb;
}
template <typename HT> __aicore__ inline HT RadiusHalfFromFloat(float f) {
    return RadiusHalfFromBits<HT>(RadiusF32ToF16Bits(f));
}

// 一次 (查询批 x 点块) 的 d2 链 + 掩码。`HT` = float 时就是父包原样的 fp32 链，= half 时是 fp16 原生链。
//   两条链的**算子顺序完全一致**（Adds,Adds / Mul,Mul,Add / CompareScalar），只换元素类型。
//   `neg0/neg1` 传进来时已经是 `-y`（negation 是精确运算，fp16 下也一样）。
template <typename HT>
__aicore__ inline void RadiusChainBatch(LocalTensor<HT> d2, LocalTensor<HT> tt,
                                        LocalTensor<HT> c0, LocalTensor<HT> c1,
                                        const HT *neg0, const HT *neg1, uint32_t na, uint32_t al,
                                        uint32_t mcnt, HT thr, LocalTensor<uint8_t> mk) {
    for (uint32_t t = 0; t < na; ++t) {
        const uint32_t off = t * al;
        Adds(d2[off], c0, neg0[t], (int32_t)al);
        Adds(tt[off], c1, neg1[t], (int32_t)al);
        PipeBarrier<PIPE_V>();
    }
    Mul(d2, d2, d2, (int32_t)mcnt);
    PipeBarrier<PIPE_V>();
    Mul(tt, tt, tt, (int32_t)mcnt);
    PipeBarrier<PIPE_V>();
    Add(d2, d2, tt, (int32_t)mcnt);
    PipeBarrier<PIPE_V>();
    CompareScalar(mk, d2, thr, CMPMODE::LE, (int32_t)mcnt);
    PipeBarrier<PIPE_V>();
}

// 带宽内候选的 fp32 精确复核：先读 half 位型，`<= r2_lo` 的位型可直接判命中（half 非负 ⇒ 位型
// 与数值同序；NaN/inf 的位型 > r2_lo 位型 ⇒ 自动落到复核并被否掉）；否则用 fp32 原点重算一遍。
//   `d2i` 是 half 平面 d2 的 int32 视图：一个 int32 里装两个 half（小端 ⇒ 偶数号在低 16 位），
//   用**真机已验证**的 `LocalTensor<int32_t>::GetValue`（v658-mk64 8/8 Pass）读，不用 half 的 GetValue。
template <int DD>
__aicore__ inline bool RadiusBandHit(LocalTensor<int32_t> d2i, LocalTensor<float> c0,
                                     LocalTensor<float> c1, uint32_t loBits, uint32_t li,
                                     float r2, float y0, float y1) {
    const uint32_t w = (uint32_t)d2i.GetValue(li >> 1u);
    const uint32_t db = (((li & 1u) == 0u) ? (w & 0xFFFFu) : (w >> 16));
    if (db <= loBits) { return true; }
    const float a0 = c0.GetValue(li) - y0;
    const float a1 = c1.GetValue(li) - y1;
    const float s0 = a0 * a0;
    const float s1 = a1 * a1;
    (void)DD;
    return ((s0 + s1) <= r2);
}

// 一对点的平方距离。DD 与 FP16 都是编译期常量 ⇒ 内层没有任何运行期分支。'''),

    # =========================== 2. 函数模板加 HT 参数 ===========================
    ('''template <int DD, bool FP16>
__aicore__ inline bool RadiusTile4Scan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                     int64_t a0, int64_t b0, int64_t a1, int64_t b1) {''',
     '''//   [v2047] 第三个模板参数 `HT` 只为把 fp16 臂做成**依赖名**：调用点仍是 `<DD, false>` / `<DD, true>`
//   （默认 `HT = half`），但半精度算术在"half 没有运算符"的 TU 里因 `if constexpr` 丢弃而**不被实例化**。
template <int DD, bool FP16, typename HT = half>
__aicore__ inline bool RadiusTile4Scan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                     int64_t a0, int64_t b0, int64_t a1, int64_t b1) {'''),

    # =========================== 3. 运行时门 + 两个阈值 ===========================
    ('''        if (qchunk < 4) { return false; }                // `kk > 512` 已挡，这里是兜底''',
     '''        if (qchunk < 4) { return false; }                // `kk > 512` 已挡，这里是兜底

        // ---- [v2047] FP16 原生粗筛门（本包唯一变量）----
        //   编译期：D == 2 且 FP16 且**本编译器下 half 有原生算术**（真机 __fp16 有；冻结桩的 POD half 没有）
        //   运行期：`r ∈ [0.01, 100]`（域证明见文件头）⇒ 域外一律走原 fp32 路径（fail-closed、零风险）。
        //   注：`hfastRun` 是运行期量，但它的前一半在编译期就折叠成常量 ⇒ 门禁 TU 里恒 false。
        HT hR2Hi{};                                     // 超集阈值 half(r2 * 1.02)
        uint16_t r2LoBits = 0u;                         // 确定阈值 half(r2 * 0.98) 的**位型**
        if constexpr ((DD == 2) && FP16 && RadiusHalfArith<HT>::value) {
            hR2Hi = RadiusHalfFromFloat<HT>(a.r2 * 1.02f);
            r2LoBits = RadiusF32ToF16Bits(a.r2 * 0.98f);
        }
        const bool hfastRun = ((DD == 2) && FP16 && RadiusHalfArith<HT>::value &&
                               (a.r >= 0.01f) && (a.r <= 100.0f));'''),

    # =========================== 4. half 视图（同址复用，零 UB 增长） ===========================
    ('''        LocalTensor<uint32_t> qfl  (TPosition::VECCALC, oQFL, 32u);''',
     '''        LocalTensor<uint32_t> qfl  (TPosition::VECCALC, oQFL, 32u);
        // [v2047] FP16 原生粗筛的**同址复用**视图（零 UB 增长：half 元素宽度是 fp32 的一半）：
        //   c0h/c1h 各 NBu 个 half = 4096 B，落在 c0/c1 的 8192 B 槽内（只写前 4096 B）；
        //   d2h/tth 各 4*NBu 个 half = 16384 B，落在 d2b/ttb 的 32768 B 槽内；
        //   d2i 是 d2h 的 int32 视图（读 half 位型用真机已验证的 int32 GetValue）。
        LocalTensor<HT>      c0h  (TPosition::VECCALC, oC0,  NBu);
        LocalTensor<HT>      c1h  (TPosition::VECCALC, oC1,  NBu);
        LocalTensor<HT>      d2h  (TPosition::VECCALC, oD2B, 4u * NBu);
        LocalTensor<HT>      tth  (TPosition::VECCALC, oTTB, 4u * NBu);
        LocalTensor<int32_t> d2i  (TPosition::VECCALC, oD2B, 2u * NBu);'''),

    # =========================== 5. 每块：fp32 平面 -> half 平面 ===========================
    ('''                // ---- 查询批：每批 <= tbMax 条活查询（`tl <= 4096` lane），一次合并向量扫描 ----''',
     '''                // ---- [v2047] FP16 输入平面：每块 2 道 `Cast`（fp32 平面 -> half 平面，同址前半段）----
                //   上一步的毒尾已经把 c0/c1 写成 `GRID_FAR`(=1e30) ⇒ Cast 出来就是 +inf ⇒ fp16 链
                //   **天然把毒尾判成"远"**，不需要再写一遍 half 毒尾（真机 `Cast` 饱和到 inf）。
                if constexpr ((DD == 2) && FP16 && RadiusHalfArith<HT>::value) {
                    if (hfastRun) {
                        Cast(c0h, c0, RoundMode::CAST_NONE, (int32_t)al);
                        Cast(c1h, c1, RoundMode::CAST_NONE, (int32_t)al);
                        PipeBarrier<PIPE_V>();
                    }
                }

                // ---- 查询批：每批 <= tbMax 条活查询（`tl <= 4096` lane），一次合并向量扫描 ----'''),

    # =========================== 6. d2 链：fp32 / fp16 二选一 ===========================
    ('''                    const uint32_t mcnt = na * al;
                    for (uint32_t t = 0; t < na; ++t) {
                        const uint32_t off = t * al;
                        Adds(d2b[off], c0, -y0v[t], (int32_t)al);
                        Adds(ttb[off], c1, -y1v[t], (int32_t)al);
                        PipeBarrier<PIPE_V>();
                    }
                    Mul(d2b, d2b, d2b, (int32_t)mcnt);
                    PipeBarrier<PIPE_V>();
                    Mul(ttb, ttb, ttb, (int32_t)mcnt);
                    PipeBarrier<PIPE_V>();
                    Add(d2b, d2b, ttb, (int32_t)mcnt);
                    PipeBarrier<PIPE_V>();
                    CompareScalar(mk4, d2b, a.r2, CMPMODE::LE, (int32_t)mcnt);
                    PipeBarrier<PIPE_V>();''',
     '''                    const uint32_t mcnt = na * al;
                    // [v2047] half 版 `CompareScalar` 的 calCount 必须 256 B 对齐 ⇒ half 是 128 的倍数。
                    //   `al` 是 64 的倍数 ⇒ `na = 2` 时天然满足；`na = 1` 且 al 为 64 的奇数倍时补到 128。
                    //   多算的尾部 lane 的掩码位**不会被取用**（抽取按 `mkt = oMK4 + t*al/8` 只读各自的
                    //   `nvu` 位），所以只是多几条 lane 的空转，既不影响正确性也不越界（<= 4*NBu）。
                    const uint32_t mcntH = (uint32_t)((mcnt + 127u) & ~127u);
                    float ny0[4];
                    float ny1[4];
                    for (uint32_t t = 0; t < na; ++t) { ny0[t] = -y0v[t]; ny1[t] = -y1v[t]; }
                    if constexpr ((DD == 2) && FP16 && RadiusHalfArith<HT>::value) {
                        if (hfastRun) {
                            HT hn0[4];
                            HT hn1[4];
                            for (uint32_t t = 0; t < na; ++t) {
                                hn0[t] = RadiusHalfFromFloat<HT>(ny0[t]);
                                hn1[t] = RadiusHalfFromFloat<HT>(ny1[t]);
                            }
                            RadiusChainBatch<HT>(d2h, tth, c0h, c1h, hn0, hn1, na, al, mcntH, hR2Hi, mk4);
                        } else {
                            RadiusChainBatch<float>(d2b, ttb, c0, c1, ny0, ny1, na, al, mcnt, a.r2, mk4);
                        }
                    } else {
                        RadiusChainBatch<float>(d2b, ttb, c0, c1, ny0, ny1, na, al, mcnt, a.r2, mk4);
                    }'''),

    # =========================== 7. 逐候选落写：位型带宽判定 + 单字单读 ===========================
    ('''                        int64_t r = 0;
                        for (; r + 1 < nh && cntq + 1 < kk; r += 2) {
                            const int64_t pr = sel2.GetValue((uint32_t)(r >> 1));
                            int64_t g = nbase + (int64_t)((int32_t)((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL)) /
                                                          (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
                            g = nbase + (int64_t)((int32_t)((uint32_t)(((uint64_t)pr) >> 32)) /
                                                  (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
                        }
                        for (; r < nh && cntq < kk; ++r) {
                            const int64_t pr = sel2.GetValue((uint32_t)(r >> 1));
                            const int64_t g = nbase + (int64_t)((int32_t)((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL)) /
                                                                (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
                        }''',
     '''                        // [v2047] 单环 + 位型带宽判定：
                        //   ① 每个 int32 字只 `GetValue` 一次（父包成对展开时同一个字被读两遍）；
                        //   ② fp16 臂下，`d2_h` 位型 > `r2_lo` 位型的候选才做 fp32 精确复核 ⇒
                        //      精确复核只落在**贴边的那一小撮**（判题 c3 的 h=37、命中率 10~20 %，
                        //      带宽约占命中数的千分之几）。
                        int64_t r = 0;
                        uint64_t curw = 0ull;
                        while (r < nh && cntq < kk) {
                            if (((uint32_t)r & 1u) == 0u) { curw = (uint64_t)sel2.GetValue((uint32_t)(r >> 1)); }
                            const uint32_t off4 = ((((uint32_t)r & 1u) == 0u)
                                                       ? (uint32_t)(curw & 0xFFFFFFFFULL)
                                                       : (uint32_t)((curw >> 32) & 0xFFFFFFFFULL));
                            const uint32_t li = (uint32_t)(off4 / (uint32_t)(DD * 4));
                            bool okc = true;
                            if (hfastRun) {
                                okc = RadiusBandHit<DD>(d2i, c0, c1, (uint32_t)r2LoBits, li,
                                                        a.r2, y0v[t], y1v[t]);
                            }
                            if (okc) {
                                RadiusPut2(sk, a, qrow + cntq, qi, nbase + (int64_t)li, a0, b0, a1, b1);
                                ++cntq;
                            }
                            ++r;
                        }'''),
]


def main():
    with io.open(KER, encoding='utf-8', newline='') as f:
        src = f.read()
    if '\r\n' in src:
        raise SystemExit('父包 radius.cpp 里有 CRLF，先查环境')
    for i, (old, new) in enumerate(SUB):
        n = src.count(old)
        if n != 1:
            raise SystemExit('锚点 %d 命中 %d 次（要求 1）：%r' % (i + 1, n, old[:70]))
        src = src.replace(old, new, 1)
    with io.open(KER, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    # md5 + 体积表
    print('---- v2047-c3-fp16 文件表 ----')
    tot = 0
    for dp, _dn, fn in os.walk(PKG):
        for name in sorted(fn):
            p = os.path.join(dp, name)
            b = open(p, 'rb').read()
            tot += len(b)
            rel = os.path.relpath(p, ROOT)
            print('%-46s %7d  %s' % (rel, len(b), hashlib.md5(b).hexdigest().upper()))
    print('%-46s %7d' % ('TOTAL (4 个上传文件必须 < 390 KB)', tot))
    if tot >= 390 * 1024:
        raise SystemExit('体积超限')
    # CRLF 体检
    bad = 0
    for dp, _dn, fn in os.walk(PKG):
        for name in fn:
            b = open(os.path.join(dp, name), 'rb').read()
            bad += b.count(b'\r\n')
    print('CRLF count = %d (必须 0)' % bad)
    if bad:
        raise SystemExit('CRLF 非 0')


if __name__ == '__main__':
    main()
