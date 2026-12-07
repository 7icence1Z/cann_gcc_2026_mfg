# -*- coding: utf-8 -*-
# [v2440-c3thin] 把 c3 专用瘦机身插进包内 op_kernel/radius.cpp（一次性脚本，不是常设门禁）
import io, os, sys, hashlib
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
PAK = r'ops/radius/v2440-c3thin'
F = os.path.join(PAK, 'op_kernel', 'radius.cpp')

ARM = r'''// ===== [v2440 · 本包唯一变量] c3 瘦机身：查询**四路交错发射** + 行驻 UB + 每核一次批量落盘 =====
//   唯一变量：c3（fp16 ∧ D=2 ∧ k==64 ∧ !seg）从 `RadiusGridScan<2,true>` 的**逐查询串行依赖链**
//   改成同一个 x 点块内**四条查询的链彼此独立**（5 条算术 + 掩码各自互不依赖）⇒ 向量流水可叠。
//   行缓冲 / 追加序（按 j 升序、扫描序截断前 K）/ 单次 `DataCopyPad` 落盘，都**沿用**父包 burst 机制，
//   不是本炮变量（父包 `sk.burst` 在 c3 判题拓扑下已为真：ubEnd=82 368、wEnd=147 904 ≤ 188 KB）。
//   本臂自己算一遍 UB 布局并把 `WSLOT` 从 4096 收到 `nq*k` 真实需要量 ⇒ 与父包**并存**、可回退。
enum { C3NB = 2048, C3NQC = 40, C3II = 4 };
#ifdef V2440_C3THIN_PROBE
static long long g_c3thin_launch = 0;
static long long g_c3thin_q      = 0;
static long long g_c3thin_blk    = 0;
static long long g_c3thin_hit    = 0;
static long long g_c3thin_ok[64] = {0};
static long long g_c3thin_nq[64] = {0};
#endif

template <int DD, bool FP16>
__aicore__ __attribute__((noinline)) bool RadiusThinC3(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                                       int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if constexpr (!(DD == 2 && FP16)) {
        return false;   // D=3 / f32 一格不碰
    } else {
        const int64_t n  = a.n;
        const int64_t kk = a.k;
        const int64_t nq = qs1 - qs0;
        // ---- 同 shape 门（全在**任何 UB 写之前**返回）----
        if (a.seg || a.bx != 1 || a.by != 1) { return false; }
        if (a.head != 0 || a.n0 != 0) { return false; }
        if (kk != 64) { return false; }
        if (n < 1024 || n > 65536) { return false; }
        if (nq < 1 || nq > (int64_t)C3NQC) { return false; }
        if (!(a.r > 0.0f) || !(a.r2 > 0.0f) || !(a.r2 <= 3.4028234e38f)) { return false; }
        const int64_t sbase = qs0 * kk;
        const int64_t nslot = nq * kk;
        if (!(a0 <= sbase && b0 >= sbase + nslot && a1 <= sbase && b1 >= sbase + nslot)) { return false; }
        if (((sbase * 8) & 31) != 0 || ((nslot * 8) & 31) != 0) { return false; }
        if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0) { return false; }
        if ((reinterpret_cast<uint64_t>(a.y) & 31u) != 0) { return false; }
        if ((reinterpret_cast<uint64_t>(a.o0) & 31u) != 0) { return false; }
        if ((reinterpret_cast<uint64_t>(a.o1) & 31u) != 0) { return false; }

        // ---- UB 布局（本炮自己的账，NB=2048 / NQC=40 / II=4）----
        const uint32_t NBu = (uint32_t)C3NB;
        const uint32_t nwtot = (uint32_t)((int64_t)DD * (int64_t)C3NB / 32);   // 128 字/张
        uint32_t cur = 0u;
        const uint32_t oMK  = cur; cur += (uint32_t)C3II * 288u;          // 每路一张 2048 bit 掩码(+32 B)
        const uint32_t oPM  = cur; cur += 2u * nwtot * 4u;                // 解交错用户掩码 pmsk
        const uint32_t oRAW = cur; cur += NBu * (uint32_t)DD * 4u;        // fp32 交错点块
        const uint32_t oRAWH= cur; cur += NBu * (uint32_t)DD * 2u;        // fp16 落点
        const uint32_t oC0  = cur; cur += NBu * 4u;
        const uint32_t oC1  = cur; cur += NBu * 4u;
        const uint32_t oTAB = cur; cur += NBu * 4u;                       // 下标表 tab[i]=i
        const uint32_t oHIT = cur; cur += NBu * 4u;                       // 压实后的命中下标
        const uint32_t oD2  = cur; cur += (uint32_t)C3II * NBu * 4u;      // 每路独立 ⇒ 可叠
        const uint32_t oTT  = cur; cur += (uint32_t)C3II * NBu * 4u;
        const uint32_t oW0  = cur; cur += (uint32_t)C3NQC * 512u;         // 行 0（int64，行跨步 512 B）
        const uint32_t oW1  = cur; cur += (uint32_t)C3NQC * 512u;         // 行 1
        const uint32_t uEnd = cur;
        if (uEnd > (188u * 1024u)) { return false; }   // 判题拓扑实测 uEnd = 166 016 B

        LocalTensor<int32_t> pmsk(TPosition::VECCALC, oPM,  (uint32_t)(2u * nwtot));
        LocalTensor<float>   raw (TPosition::VECCALC, oRAW, NBu * (uint32_t)DD);
        LocalTensor<half>    rawH(TPosition::VECCALC, oRAWH, NBu * (uint32_t)DD);
        LocalTensor<float>   c0  (TPosition::VECCALC, oC0,  NBu);
        LocalTensor<float>   c1  (TPosition::VECCALC, oC1,  NBu);
        LocalTensor<int32_t> tab (TPosition::VECCALC, oTAB, NBu);
        LocalTensor<int32_t> hit (TPosition::VECCALC, oHIT, NBu);

        GlobalTensor<half> gxh;
        gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));

        // ---- 下标表 tab[i] = i（倍长 `Adds<int32>`，与父包 L936-949 同源；v719 判题 8/8 证过活的）----
        {
            const uint32_t seed = (NBu < 8u) ? NBu : 8u;
            for (uint32_t j = 0u; j < seed; ++j) { tab.SetValue(j, (int32_t)j); }
            PipeBarrier<PIPE_ALL>();
            for (uint32_t sp = 8u; sp < NBu; sp <<= 1) {
                uint32_t c8 = NBu - sp;
                if (c8 > sp) { c8 = sp; }
                const uint32_t c8a = (c8 + 7u) & ~7u;
                Adds(tab[sp], tab, (int32_t)sp, (int32_t)c8a);
                PipeBarrier<PIPE_V>();
            }
            PipeBarrier<PIPE_ALL>();
            RadiusBuildDeintMask<DD>(pmsk, nwtot);
        }

        // ---- 查询坐标：每核一次 GM 标量读（父包是每（块,查询）读一次），进寄存器数组 ----
        float qxA[C3NQC];
        float qyA[C3NQC];
        int32_t cntA[C3NQC];
        for (int64_t q = 0; q < nq; ++q) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (qs0 + q) * DD;
            qxA[q] = RadiusHalf2Float(yh[0]);
            qyA[q] = RadiusHalf2Float(yh[1]);
            cntA[q] = 0;
        }
        // ---- 空槽预填 -1（int32 双字 = int64 -1）；行跨步 512 B = 16×32 B ⇒ 32 B 写粒度合法 ----
        for (int64_t q = 0; q < nq; ++q) {
            LocalTensor<int32_t> r0i(TPosition::VECCALC, (uint32_t)(oW0 + (uint32_t)(q * 512)),
                                     (uint32_t)(2 * (int32_t)kk));
            LocalTensor<int32_t> r1i(TPosition::VECCALC, (uint32_t)(oW1 + (uint32_t)(q * 512)),
                                     (uint32_t)(2 * (int32_t)kk));
            Duplicate(r0i, (int32_t)-1, (uint32_t)(2 * (int32_t)kk));
            Duplicate(r1i, (int32_t)-1, (uint32_t)(2 * (int32_t)kk));
        }
        PipeBarrier<PIPE_V>();

        int64_t remain = nq;
        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += (int64_t)C3NB) {
            const int64_t valid = ((n - nbase) < (int64_t)C3NB) ? (n - nbase) : (int64_t)C3NB;
            const uint32_t nvu  = (uint32_t)valid;
            const uint32_t al   = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar 要 64 对齐
            const uint32_t nfh  = (uint32_t)(((valid * DD) + 15) & ~((int64_t)15));
            DataCopy(rawH, gxh[(uint32_t)(nbase * DD)], nfh);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Cast(raw, rawH, RoundMode::CAST_NONE, (int)(al * DD));
            {
                const uint32_t nacnt = (uint32_t)(nvu * (uint32_t)DD);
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
                    for (uint32_t e = nvu; e < nvu8; ++e) {
                        c0.SetValue(e, GRID_FAR);
                        c1.SetValue(e, GRID_FAR);
                    }
                    PipeBarrier<PIPE_ALL>();
                    if (nvu8 < al) {
                        Duplicate(c0[nvu8], GRID_FAR, (uint32_t)(al - nvu8));
                        Duplicate(c1[nvu8], GRID_FAR, (uint32_t)(al - nvu8));
                    }
                    PipeBarrier<PIPE_V>();
                }
            }
#ifdef V2440_C3THIN_PROBE
            ++g_c3thin_blk;
#endif
            // ================= 本炮唯一变量：同一块内**四条查询的链交错发射** =================
            for (int64_t g = 0; g < nq && remain > 0; g += (int64_t)C3II) {
                const int32_t gw = (int32_t)(((nq - g) < (int64_t)C3II) ? (nq - g) : (int64_t)C3II);
                for (int32_t u = 0; u < gw; ++u) {
                    LocalTensor<float> d2u(TPosition::VECCALC, (uint32_t)(oD2 + (uint32_t)u * (NBu * 4u)), NBu);
                    Adds(d2u, c0, -qxA[g + u], al);
                }
                for (int32_t u = 0; u < gw; ++u) {
                    LocalTensor<float> d2u(TPosition::VECCALC, (uint32_t)(oD2 + (uint32_t)u * (NBu * 4u)), NBu);
                    Mul(d2u, d2u, d2u, al);
                }
                for (int32_t u = 0; u < gw; ++u) {
                    LocalTensor<float> ttu(TPosition::VECCALC, (uint32_t)(oTT + (uint32_t)u * (NBu * 4u)), NBu);
                    Adds(ttu, c1, -qyA[g + u], al);
                }
                for (int32_t u = 0; u < gw; ++u) {
                    LocalTensor<float> ttu(TPosition::VECCALC, (uint32_t)(oTT + (uint32_t)u * (NBu * 4u)), NBu);
                    Mul(ttu, ttu, ttu, al);
                }
                for (int32_t u = 0; u < gw; ++u) {
                    LocalTensor<float> d2u(TPosition::VECCALC, (uint32_t)(oD2 + (uint32_t)u * (NBu * 4u)), NBu);
                    LocalTensor<float> ttu(TPosition::VECCALC, (uint32_t)(oTT + (uint32_t)u * (NBu * 4u)), NBu);
                    Add(d2u, d2u, ttu, al);
                }
                for (int32_t u = 0; u < gw; ++u) {
                    LocalTensor<float>   d2u(TPosition::VECCALC, (uint32_t)(oD2 + (uint32_t)u * (NBu * 4u)), NBu);
                    LocalTensor<uint8_t> mku(TPosition::VECCALC, (uint32_t)(oMK + (uint32_t)u * 288u), 288u);
                    CompareScalar(mku, d2u, a.r2, CMPMODE::LE, al);
                }
                PipeBarrier<PIPE_V>();
#ifdef V2440_C3THIN_PROBE
                g_c3thin_q += gw;
#endif
                for (int32_t u = 0; u < gw; ++u) {
                    const int32_t q = (int32_t)g + u;
                    if (cntA[q] >= (int32_t)kk) { continue; }   // 已满：本查询不再参与
                    LocalTensor<uint8_t> mku(TPosition::VECCALC, (uint32_t)(oMK + (uint32_t)u * 288u), 288u);
                    PipeBarrier<PIPE_V>();
                    uint64_t selv = 0;
                    GatherMask(hit, tab, mku.template ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);
                    PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 → 标量读 hit/selv
                    int32_t nh = (int32_t)selv;
                    if (nh > (int32_t)NBu) { nh = (int32_t)NBu; }
                    const int64_t qi = qs0 + (int64_t)q;
                    LocalTensor<int64_t> r0(TPosition::VECCALC, (uint32_t)(oW0 + (uint32_t)((int64_t)q * 512)),
                                            (uint32_t)kk);
                    LocalTensor<int64_t> r1(TPosition::VECCALC, (uint32_t)(oW1 + (uint32_t)((int64_t)q * 512)),
                                            (uint32_t)kk);
                    int32_t c = cntA[q];
                    for (int32_t r = 0; r < nh && c < (int32_t)kk; ++r) {
                        const int64_t gq = nbase + (int64_t)hit.GetValue((uint32_t)r);
                        if (a.ignSame && gq == qi) { continue; }   // 与父包同位同义：挖掉对角线
                        r0.SetValue((uint32_t)c, qi);
                        r1.SetValue((uint32_t)c, gq);
                        ++c;
                    }
#ifdef V2440_C3THIN_PROBE
                    g_c3thin_hit += (long long)(c - cntA[q]);
#endif
                    cntA[q] = c;
                    if (c >= (int32_t)kk) { --remain; }
                }
                PipeBarrier<PIPE_V>();
            }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(1);      // V 读完点块 → 下一块 DMA 可覆盖 rawH
            WaitFlag<HardEvent::V_MTE2>(1);
        }

        // ---- 一次批量落盘：两平面各一发，长度 = nslot（判题拓扑 576 槽 = 4 608 B）----
        SetFlag<HardEvent::S_MTE3>(0);
        WaitFlag<HardEvent::S_MTE3>(0);
        GlobalTensor<int64_t> gw0;
        GlobalTensor<int64_t> gw1;
        gw0.SetGlobalBuffer(a.o0);
        gw1.SetGlobalBuffer(a.o1);
        DataCopyExtParams cp;
        cp.blockCount = (uint16_t)1u;
        cp.blockLen   = (uint32_t)(nslot * 8);
        cp.srcStride  = 0u;
        cp.dstStride  = 0u;
        cp.rsv        = 0u;
        LocalTensor<int64_t> v0(TPosition::VECCALC, oW0, (uint32_t)nslot);
        LocalTensor<int64_t> v1(TPosition::VECCALC, oW1, (uint32_t)nslot);
        DataCopyPad(gw0[sbase], v0, cp);
        DataCopyPad(gw1[sbase], v1, cp);
        SetFlag<HardEvent::MTE3_S>(0);
        WaitFlag<HardEvent::MTE3_S>(0);
#ifdef V2440_C3THIN_PROBE
        ++g_c3thin_launch;
        if (a.bid >= 0 && a.bid < 64) {
            g_c3thin_ok[a.bid] = 1;
            g_c3thin_nq[a.bid] = (long long)nq;
        }
#endif
        return true;
    }
}

'''

WIRE_OLD = '''            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'''
WIRE_NEW = '''            if constexpr (DD == 2) {   // [v2440] c3 专用臂：D==3 / f32 一律不编进来（逐字节同一路径）
                if (RadiusThinC3<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
            }
''' + WIRE_OLD

ANCHOR = '''#endif  // RADIUS_HAVE_VEC

template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>
__aicore__ inline void RadiusRunRange('''


def main():
    d = io.open(F, 'rb').read()
    txt = d.decode('utf-8')
    if 'RadiusThinC3' in txt:
        raise SystemExit('已经插过了，先恢复再跑')
    assert txt.count(ANCHOR) == 1, txt.count(ANCHOR)
    assert txt.count(WIRE_OLD) == 1, txt.count(WIRE_OLD)
    txt = txt.replace(WIRE_OLD, WIRE_NEW)
    txt = txt.replace(ANCHOR, ARM + ANCHOR)
    b = txt.encode('utf-8')
    assert b'\r\n' not in b
    with io.open(F, 'wb') as f:
        f.write(b)
    print('写入 %s  %d B  md5 %s' % (F, len(b), hashlib.md5(b).hexdigest().upper()))
    print('  ARM  %d B / 每行均 %.1f' % (len(ARM.encode('utf-8')), len(ARM.encode('utf-8')) / ARM.count('\n')))


main()
