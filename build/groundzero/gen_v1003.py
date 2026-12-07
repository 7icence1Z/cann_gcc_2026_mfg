# -*- coding: utf-8 -*-
"""Generate ops/radius/v1003-mix: new arm (single-batch) + v940 old arms (fallback)."""
import io, os, shutil

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v940-c2vec')
V1002 = os.path.join(ROOT, 'ops', 'radius', 'v1002-zero')
DST = os.path.join(ROOT, 'ops', 'radius', 'v1003-mix')

KERNEL = r'''// =====================================================================
// [v1003-mix]  radius —— 新臂（一遍精确）⊕ v940 老臂（原样），按批次形状派发
//
//   ⚠️ 血统说明（必须诚实）：本文件的**除新臂以外的一切**（`RadiusCoreArgs`、半精度解码、
//   `RadiusDist2`、`RadiusScanQuery`、`RadiusGridScan`、`RadiusCell*`、分段/接缝逻辑、
//   内核入口）都是 `ops/radius/v940-c2vec/op_kernel/radius.cpp` 的**逐字原件**，由
//   `build/groundzero/gen_v1003.py` 机械拷贝 + 两处定点插入生成，不是手抄、不是改写。
//   唯一新增的东西 = 插入的一块 `#ifdef RADIUS_HAVE_VEC` 段落（`RZ_*` / `RzLsbPos` /
//   `RadiusZeroTry`）以及 `RadiusRunRange` 开头的一行派发钩子。
//   新臂本身的血统 = `ops/radius/v1002-zero`（从零写的，非派生）。
//
//   派发（唯一变量）：
//     · 单批（bx==1 && by==1）且新臂自检通过 → **新臂**（一遍精确：无候选层、无复核、
//       无 GatherMask、无每查询 V→S、整行模板化落盘）
//     · 其余（多批 c2/c8、忽略同号、r=0、k 不合整行对齐、k>128、写守卫不满、perCore 太小）
//       → **v940 老臂，一个字节不动**（c2/c8 因此与在榜 8/8 内核逐字节同输出）
//
//   [UNVERIFIED] 本文件无任何真机读数；性能陈述见 build/groundzero/REPORT.md §9。
// =====================================================================
'''

ARM = r'''
// =====================================================================
// [v1003 新增] 新臂：一遍精确 + 位图位扫描 + 整行模板化落盘
//   UB 静态布局（字节，32 B 对齐；合计 131 584 B < 192 512 B）
// =====================================================================
constexpr int64_t  RZ_CH   = 2048;
constexpr int64_t  RZ_QB   = 16;
constexpr int64_t  RZ_KMAX = 128;
constexpr uint32_t RZ_RAW  = 0;
constexpr uint32_t RZ_C0   = 24576;
constexpr uint32_t RZ_C1   = 32768;
constexpr uint32_t RZ_C2   = 40960;
constexpr uint32_t RZ_D2   = 49152;
constexpr uint32_t RZ_TT   = 57344;
constexpr uint32_t RZ_CF   = 65536;
constexpr uint32_t RZ_IDX  = 90112;
constexpr uint32_t RZ_MK   = 98304;
constexpr uint32_t RZ_ROWI = 98816;
constexpr uint32_t RZ_ROWJ = 115200;

__aicore__ inline uint32_t RzLsbPos(uint32_t w) {
    uint32_t b = 0u;
    if ((w & 0x0000FFFFu) == 0u) { b += 16u; w >>= 16; }
    if ((w & 0x000000FFu) == 0u) { b += 8u;  w >>= 8;  }
    if ((w & 0x0000000Fu) == 0u) { b += 4u;  w >>= 4;  }
    if ((w & 0x00000003u) == 0u) { b += 2u;  w >>= 2;  }
    if ((w & 0x00000001u) == 0u) { b += 1u; }
    return b;
}

// 新臂准入 + 执行。返回 true = 已完整写完本核的槽；false = 一行都没写，调用方落回老臂。
template <int DD, bool FP16>
__aicore__ inline bool RadiusZeroTry(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                     int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (!(a.bx == 1 && a.by == 1)) { return false; }   // 多批（c2 bx>1 / c8 by>1）走老臂
    if (a.bhead) { return false; }
    if (a.ignSame) { return false; }                   // j==i 自剔除不赌，走老臂
    if (!(a.r2 > 0.0f)) { return false; }              // r<=0 整段留空，走老臂
    const int64_t n = a.n;
    const int64_t k = a.k;
    const int64_t m = a.m;
    const int64_t E = m * k;
    if (!(k > 0 && k <= RZ_KMAX)) { return false; }
    if ((k & 3) != 0) { return false; }                // 整行 DMA 需 k*8 % 32 == 0
    if (!(n >= 4096)) { return false; }                // 表长 ∝ min(n,2048)：小 n 交老臂
    if ((qs1 - qs0) * n < 16384) { return false; }     // 每核工作量太小，表摊不薄
    if (!(a0 <= 0 && a1 <= 0 && b0 >= E && b1 >= E)) { return false; }  // 写守卫不满不许整行写
    if (!(qs0 >= 0 && qs1 <= m && qs0 < qs1)) { return false; }

    LocalTensor<float> raw (TPosition::VECCALC, RZ_RAW,  (uint32_t)(RZ_CH * DD));
    LocalTensor<float> cf  (TPosition::VECCALC, RZ_CF,   (uint32_t)(RZ_CH * DD));
    LocalTensor<float> c0  (TPosition::VECCALC, RZ_C0,   (uint32_t)RZ_CH);
    LocalTensor<float> c1  (TPosition::VECCALC, RZ_C1,   (uint32_t)RZ_CH);
    LocalTensor<float> c2  (TPosition::VECCALC, RZ_C2,   (uint32_t)RZ_CH);
    LocalTensor<float> d2  (TPosition::VECCALC, RZ_D2,   (uint32_t)RZ_CH);
    LocalTensor<float> tt  (TPosition::VECCALC, RZ_TT,   (uint32_t)RZ_CH);
    LocalTensor<uint8_t> mk(TPosition::VECCALC, RZ_MK,   (uint32_t)(RZ_CH / 8));
    LocalTensor<int64_t> ri(TPosition::VECCALC, RZ_ROWI, (uint32_t)(RZ_QB * RZ_KMAX));
    LocalTensor<int64_t> rj(TPosition::VECCALC, RZ_ROWJ, (uint32_t)(RZ_QB * RZ_KMAX));
    LocalTensor<int32_t> ri32 = ri.ReinterpretCast<int32_t>();
    LocalTensor<int32_t> rj32 = rj.ReinterpretCast<int32_t>();
    LocalTensor<uint32_t> mkw = mk.ReinterpretCast<uint32_t>();

    LocalTensor<uint32_t> idx(TPosition::VECCALC, RZ_IDX, (uint32_t)RZ_CH);
    const uint32_t chN = (uint32_t)((n < RZ_CH) ? n : RZ_CH);
    for (uint32_t e = 0; e < chN; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));       // 字节域（与老臂同一约定）
    }
    PipeBarrier<PIPE_ALL>();

    GlobalTensor<float> gxf;
    GlobalTensor<half>  gxh;
    gxf.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
    gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));

    const int64_t nTile = (n + RZ_CH - 1) / RZ_CH;

    for (int64_t qb = qs0; qb < qs1; qb += RZ_QB) {
        const int64_t nq = ((qs1 - qb) < RZ_QB) ? (qs1 - qb) : RZ_QB;
        int64_t cnt[RZ_QB];
        int64_t done = 0;
        Duplicate(ri32, (int32_t)-1, (uint32_t)(RZ_QB * 2 * k));
        PipeBarrier<PIPE_V>();
        Duplicate(rj32, (int32_t)-1, (uint32_t)(RZ_QB * 2 * k));
        PipeBarrier<PIPE_V>();
        for (int64_t q = 0; q < nq; ++q) { cnt[q] = 0; }

        for (int64_t it = 0; it < nTile && done < nq; ++it) {
            const int64_t base  = it * RZ_CH;
            const int64_t valid = ((n - base) < RZ_CH) ? (n - base) : RZ_CH;
            const uint32_t nf   = (uint32_t)(valid * DD);
            const uint32_t nf8  = (nf + 7u) & ~7u;
            const uint32_t al   = (uint32_t)(((valid + 63) / 64) * 64);
            if (FP16) {
                LocalTensor<half> rawh(TPosition::VECCALC, RZ_RAW, (uint32_t)(RZ_CH * DD));
                DataCopy(rawh, gxh[(uint32_t)(base * DD)], nf8);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                Duplicate(cf, 3.0e38f, (uint32_t)(RZ_CH * DD));
                PipeBarrier<PIPE_V>();
                Cast(cf, rawh, RoundMode::CAST_NONE, (int32_t)nf8);
                PipeBarrier<PIPE_V>();
            } else {
                DataCopy(raw, gxf[(uint32_t)(base * DD)], nf8);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
            }
            // 尾道兜底：Gather 只覆盖 [0,valid) 个通道，其余通道预填远点 ⇒ d^2 = +inf ⇒ 位恒 0
            Duplicate(c0, 3.0e38f, (uint32_t)RZ_CH);
            Duplicate(c1, 3.0e38f, (uint32_t)RZ_CH);
            if (DD == 3) { Duplicate(c2, 3.0e38f, (uint32_t)RZ_CH); }
            PipeBarrier<PIPE_V>();
            if (FP16) {
                Gather(c0, cf, idx, 0u, (uint32_t)valid);
                Gather(c1, cf, idx, 4u, (uint32_t)valid);
                if (DD == 3) { Gather(c2, cf, idx, 8u, (uint32_t)valid); }
            } else {
                Gather(c0, raw, idx, 0u, (uint32_t)valid);
                Gather(c1, raw, idx, 4u, (uint32_t)valid);
                if (DD == 3) { Gather(c2, raw, idx, 8u, (uint32_t)valid); }
            }
            PipeBarrier<PIPE_V>();

            for (int64_t q = 0; q < nq; ++q) {
                if (cnt[q] >= k) { continue; }
                const int64_t qi = qb + q;
                float y0 = 0.0f, y1 = 0.0f, y2 = 0.0f;
                if (FP16) {
                    __gm__ uint16_t *yp = reinterpret_cast<__gm__ uint16_t *>(a.y) + qi * DD;
                    y0 = RadiusHalf2Float(yp[0]);
                    y1 = RadiusHalf2Float(yp[1]);
                    if (DD == 3) { y2 = RadiusHalf2Float(yp[2]); }
                } else {
                    __gm__ float *yp = reinterpret_cast<__gm__ float *>(a.y) + qi * DD;
                    y0 = yp[0];
                    y1 = yp[1];
                    if (DD == 3) { y2 = yp[2]; }
                }
                // d2 = (a0^2 + a1^2) [+ a2^2]：加序与 RadiusDist2 逐位相同
                Adds(d2, c0, -y0, (uint32_t)al);
                Mul(d2, d2, d2, (uint32_t)al);
                Adds(tt, c1, -y1, (uint32_t)al);
                Mul(tt, tt, tt, (uint32_t)al);
                Add(d2, d2, tt, (uint32_t)al);
                if (DD == 3) {
                    Adds(tt, c2, -y2, (uint32_t)al);
                    Mul(tt, tt, tt, (uint32_t)al);
                    Add(d2, d2, tt, (uint32_t)al);
                }
                PipeBarrier<PIPE_V>();
                CompareScalar(mk, d2, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
                const uint32_t nw = al >> 5;
                for (uint32_t w = 0; w < nw; ++w) {
                    uint32_t word = mkw.GetValue(w);
                    while (word != 0u) {
                        const uint32_t b = RzLsbPos(word);
                        word &= ~(1u << b);
                        const uint32_t lane = w * 32u + b;
                        if (lane >= (uint32_t)valid) { continue; }
                        const int64_t j = base + (int64_t)lane;
                        ri.SetValue((uint32_t)(q * k + cnt[q]), qi);
                        rj.SetValue((uint32_t)(q * k + cnt[q]), j);
                        ++cnt[q];
                        if (cnt[q] >= k) { break; }
                    }
                    if (cnt[q] >= k) { break; }
                }
                if (cnt[q] >= k) { ++done; }
            }
        }
        // 整行落盘（空槽已在 UB 里是 -1；槽起点 32 B 对齐由 k%4==0 保证）
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t slot = (qb + q) * k;
            GlobalTensor<int64_t> h0, h1;
            h0.SetGlobalBuffer(a.o0 + slot);
            h1.SetGlobalBuffer(a.o1 + slot);
            LocalTensor<int64_t> v0 = ri[(uint32_t)(q * k)];
            LocalTensor<int64_t> v1 = rj[(uint32_t)(q * k)];
            DataCopy(h0, v0, (uint32_t)k);
            DataCopy(h1, v1, (uint32_t)k);
        }
        PipeBarrier<PIPE_ALL>();
    }
    return true;
}
'''

HOOK = r'''#ifdef RADIUS_HAVE_VEC
    // [v1003 本包唯一新增] 单批 + 新臂自检通过 ⇒ 一遍精确；否则原样落下走 v940 老臂。
    if (RadiusZeroTry<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
#endif
'''

ANCHOR_SIG = '''template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
'''


def main():
    src = io.open(os.path.join(SRC, 'op_kernel', 'radius.cpp'), encoding='utf-8').read()
    assert src.count(ANCHOR_SIG) == 1, src.count(ANCHOR_SIG)

    # 1) 头部 banner 替换（v940 的 banner 是本包血统的一部分，保留说明即可）
    out = KERNEL + src
    # 2) 在 RadiusRunRange 之前插入新臂
    out = out.replace(ANCHOR_SIG, ARM + '\n' + ANCHOR_SIG, 1)
    # 3) 在函数体开头插入派发钩子
    out = out.replace(ANCHOR_SIG + '    ', ANCHOR_SIG + HOOK + '    ', 1)

    d = os.path.join(DST, 'op_kernel')
    if not os.path.isdir(d):
        os.makedirs(d)
    io.open(os.path.join(d, 'radius.cpp'), 'w', encoding='utf-8', newline='\n').write(out)

    # 4) 三个骨架文件逐字拷贝（题面允许保留的编译骨架 / ABI）
    for rel in ['op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
        s = os.path.join(SRC, rel.replace('/', os.sep))
        t = os.path.join(DST, rel.replace('/', os.sep))
        if not os.path.isdir(os.path.dirname(t)):
            os.makedirs(os.path.dirname(t))
        shutil.copyfile(s, t)

    for rel in ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
                'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
        p = os.path.join(DST, rel.replace('/', os.sep))
        b = io.open(p, 'rb').read()
        print('%-32s %7d B  crlf=%d' % (rel, len(b), b.count(b'\r\n')))


main()
