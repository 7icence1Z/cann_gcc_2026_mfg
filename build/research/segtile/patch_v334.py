# -*- coding: utf-8 -*-
"""把 [v334] seg 二维分块向量路径插进 ops/radius/v334-segtile/op_kernel/radius.cpp。

只动这一处（+ 一处 dispatch），其余 7 个上传文件与 v328 逐字节相同。
用法： python -B build/research/segtile/patch_v334.py
"""
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v334-segtile', 'op_kernel', 'radius.cpp')

FUNC = r'''
// ===== [v334] seg（多批）二维分块扫描：x 块驻留 UB，一块服务 VEC_QB 条查询，复核读 UB 平面 =====
//
// 为什么是这条轴：c5（fp16 / d=3 / 多批 / 252x）在 v328 上**根本没进向量路**（三条门控都要求
//   `!seg`）⇒ 它跑的是逐查询标量扫描，实测 51.7 ms。而它的每点单价与 c4 同构（向量路 72.4 ms
//   ≈ 3 ms 搬 x + 13 ms 向量/门 + 余下全是逐点 GM 复核）⇒ 两项都能靠"块驻留 + 查询复用 +
//   复核读 UB"消掉：① 一块 x 只搬一次、供 VEC_QB 条查询用 ⇒ GM 读流量 ÷ VEC_QB；
//   ② 门内精确复核读 UB（本块已在 UB 里）⇒ 单点从"GM 标量读"降到 UB 读。
//
// 与 `RadiusScanQuery` 的**点序等价性**（NOTES §2 有逐条证明）：
//   seg 且 !probe 且 bhead ⇒ 标量路径的扫描序 = 段0 `[xb,xbe)` 升序 ++ 段1 `[0,n)` 升序
//   （`pass` 循环 L275-325：`cnt` 跨段共用、满 k 即停；段1 与段0 重叠时**同一段 x 会被同一条
//    查询扫两遍**，这是语义的一部分，本函数逐点复现、不去重）。
//   本函数把它拆成 ph=0 / ph=1 两个相位，每相位内**块升序 + 块内点升序**，每条查询在每个相位
//   只扫"自己那段窗 ∩ 本块"，相位之间用 cnt/full 传递 ⇒ 一条查询看到的 j 序列与标量路径
//   **逐点相同**（含重复扫、含满 k 的停点）。
// 门内复核读 UB 的**位等价性**：fp16 读 `rawU`（本块 fp16 原始拷贝的 uint16 视图）+ 原
//   `RadiusHalf2Float`；fp32 读 `rawF`（本块原样拷贝）⇒ 与 `RadiusDist2` 的输入位型逐位相同，
//   表达式树逐句相同 ⇒ 同一份舍入。
template <int DD, bool FP16>
__aicore__ inline float RadiusDist2Ub(const LocalTensor<uint16_t> &hu, const LocalTensor<float> &fu,
                                     uint32_t off, float y0, float y1, float y2) {
    float a0 = (FP16 ? RadiusHalf2Float(hu.GetValue(off)) : fu.GetValue(off)) - y0;
    float a1 = (FP16 ? RadiusHalf2Float(hu.GetValue(off + 1u)) : fu.GetValue(off + 1u)) - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) {
        float a2 = (FP16 ? RadiusHalf2Float(hu.GetValue(off + 2u)) : fu.GetValue(off + 2u)) - y2;
        d2 = d2 + a2 * a2;
    }
    return d2;
}

template <int DD, bool FP16>
__aicore__ inline void RadiusVecGateScanSeg(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                            int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n     = a.n;
    const int64_t kk    = a.k;
    if (n <= 0 || kk <= 0) { return; }
    const float   r2s     = FP16 ? (a.r2 * 1.02f + 1e-4f) : (a.r2 * 1.01f + 1e-30f);
    const bool    canScan = (a.r > 0.0f) || (a.r2 > 0.0f);
    const int     castN   = (int)(VEC_CH * DD);

    // ---- UB 静态布局（与两份 !seg 向量函数同一套；每段 32 B 对齐）----
    //   DD=3/fp16 合计 59392 B、DD=2/fp16 53248 B、DD=3/fp32 53248 B（逐项见 NOTES §3）
    uint32_t cur = 0u;
    const uint32_t oRawH = cur; if (FP16) { cur += (uint32_t)(VEC_CH * DD * 2); }
    const uint32_t oRawF = cur; cur += (uint32_t)(VEC_CH * DD * 4);
    const uint32_t oIdx  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC0   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC1   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC2   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oD2   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oTT   = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oGG   = cur; cur += (uint32_t)(VEC_QB * VEC_GSL * 4);

    LocalTensor<half>     rawH(TPosition::VECCALC, oRawH, (uint32_t)(VEC_CH * DD));
    LocalTensor<uint16_t> rawU(TPosition::VECCALC, oRawH, (uint32_t)(VEC_CH * DD));
    LocalTensor<float>    rawF(TPosition::VECCALC, oRawF, (uint32_t)(VEC_CH * DD));
    LocalTensor<uint32_t> idx (TPosition::VECCALC, oIdx,  (uint32_t)VEC_CH);
    LocalTensor<float>    c0  (TPosition::VECCALC, oC0,   (uint32_t)VEC_CH);
    LocalTensor<float>    c1  (TPosition::VECCALC, oC1,   (uint32_t)VEC_CH);
    LocalTensor<float>    c2  (TPosition::VECCALC, oC2,   (uint32_t)VEC_CH);
    LocalTensor<float>    d2  (TPosition::VECCALC, oD2,   (uint32_t)VEC_CH);
    LocalTensor<float>    tt  (TPosition::VECCALC, oTT,   (uint32_t)VEC_CH);
    LocalTensor<float>    gg  (TPosition::VECCALC, oGG,   (uint32_t)(VEC_QB * VEC_GSL));

    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));          // 字节域步长（索引的是 fp32 平面 rawF）
    }
    PipeBarrier<PIPE_ALL>();

    __gm__ half *xgph = reinterpret_cast<__gm__ half *>(a.x);
    GlobalTensor<half> gxh;
    gxh.SetGlobalBuffer(xgph);
    __gm__ float *xgpf = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gxf;
    gxf.SetGlobalBuffer(xgpf);

    for (int64_t bq = qs0; bq < qs1; bq += VEC_QB) {
        const int64_t nq = ((qs1 - bq) < VEC_QB) ? (qs1 - bq) : VEC_QB;
        int64_t cnt[VEC_QB];
        int64_t xbq[VEC_QB];
        int64_t xbeq[VEC_QB];
        float   y0[VEC_QB], y1[VEC_QB], y2[VEC_QB];
        bool    full[VEC_QB];
        int64_t remain = 0;

        // ---- 每条查询的复合窗 setup：批查找/越界钳位与 RadiusRunRange L902-956 **逐句同构** ----
        int64_t b = 0;
        if (a.by > 0) {
            int64_t lo = 0;
            int64_t hi = a.by - 1;
            while (lo < hi) {
                const int64_t mid = (lo + hi + 1) >> 1;
                if (a.py[mid] <= bq) {
                    lo = mid;
                } else {
                    hi = mid - 1;
                }
            }
            b = lo;
        }
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t i = bq + q;
            while ((b + 1) < a.by && a.py[b + 1] <= i) { ++b; }
            int64_t xb = 0;
            int64_t xbe = 0;
            if (b < a.bx) {
                xb = a.px[b];
                xbe = a.px[b + 1];
            } else {
                b = a.bx - 1;                       // [v318] 越界查询钳到末批（与标量路径同一条规则）
                xb = a.px[b];
                xbe = a.px[b + 1];
            }
            // 契约（题面 L267/L268：0 <= px[b] <= px[b+1] = n）内下面四行是**恒等变换**；
            //   违约输入时只为设备安全（标量路径在那种输入上会越界读 GM）。
            if (xb < 0) { xb = 0; }
            if (xb > n) { xb = n; }
            if (xbe < xb) { xbe = xb; }
            if (xbe > n) { xbe = n; }
            xbq[q] = xb;
            xbeq[q] = xbe;
            if (FP16) {
                __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
                y0[q] = RadiusHalf2Float(yh[0]);
                y1[q] = RadiusHalf2Float(yh[1]);
                y2[q] = (DD == 3) ? RadiusHalf2Float(yh[2]) : 0.0f;
            } else {
                __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
                y0[q] = yf[0];
                y1[q] = yf[1];
                y2[q] = (DD == 3) ? yf[2] : 0.0f;
            }
            cnt[q] = 0;
            full[q] = !canScan;                     // r <= 0 ⇒ 该查询整段留空
            if (!full[q]) { ++remain; }
        }

        // ---- 两个相位：ph=0 = 本批窗 [xb,xbe) 的并集；ph=1 = 全数组 [0,n) ----
        for (int64_t ph = 0; ph < 2 && remain > 0; ++ph) {
            int64_t blo = 0;
            int64_t bhi = n;
            if (ph == 0) {
                blo = n;
                bhi = 0;
                for (int64_t q = 0; q < nq; ++q) {
                    if (full[q] || xbeq[q] <= xbq[q]) { continue; }
                    if (xbq[q] < blo) { blo = xbq[q]; }
                    if (xbeq[q] > bhi) { bhi = xbeq[q]; }
                }
                if (blo >= bhi) { continue; }       // 本组没有任何本批窗 ⇒ 整个相位是空的
                blo = (blo / VEC_CH) * VEC_CH;      // 吸附到块首（不改变任何查询看到的点序）
            }
            for (int64_t base = blo; base < bhi && remain > 0; base += VEC_CH) {
                const int64_t valid = ((n - base) < VEC_CH) ? (n - base) : VEC_CH;
                if (valid <= 0) { break; }
                // 每条查询在本相位、本块内的切片 [wlo, whi)：只影响"扫哪些点"，不影响点序
                int64_t wlo[VEC_QB];
                int64_t whi[VEC_QB];
                bool    any = false;
                for (int64_t q = 0; q < nq; ++q) {
                    wlo[q] = 0;
                    whi[q] = 0;
                    if (full[q]) { continue; }
                    const int64_t ws = (ph == 0) ? xbq[q] : 0;
                    const int64_t we = (ph == 0) ? xbeq[q] : n;
                    const int64_t lo = (ws > base) ? ws : base;
                    const int64_t hi = (we < (base + valid)) ? we : (base + valid);
                    if (lo < hi) {
                        wlo[q] = lo;
                        whi[q] = hi;
                        any = true;
                    }
                }
                if (!any) { continue; }             // 这块没有任何查询落窗 ⇒ 连搬都不搬

                const uint32_t nf = (uint32_t)(valid * DD);
                if (FP16) {
                    const uint32_t nf16 = (nf + 15u) & ~15u;   // fp16 32 B 粒度 = 16 个 half
                    DataCopy(rawH, gxh[(uint32_t)(base * DD)], nf16);
                } else {
                    const uint32_t nf8 = (nf + 7u) & ~7u;      // fp32 32 B 粒度 = 8 个 float
                    DataCopy(rawF, gxf[(uint32_t)(base * DD)], nf8);
                }
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                if (FP16) {
                    Cast(rawF, rawH, RoundMode::CAST_NONE, castN);   // 整块解码（服务本块所有查询）
                    PipeBarrier<PIPE_V>();
                }
                Duplicate(c0, VEC_FAR, (uint32_t)VEC_CH);
                Duplicate(c1, VEC_FAR, (uint32_t)VEC_CH);
                if (DD == 3) { Duplicate(c2, VEC_FAR, (uint32_t)VEC_CH); }
                PipeBarrier<PIPE_V>();
                const uint32_t nG = ((uint32_t)valid + 7u) & ~7u;    // Gather 分组粒度 8
                Gather(c0, rawF, idx, 0u, nG);
                Gather(c1, rawF, idx, 4u, nG);
                if (DD == 3) { Gather(c2, rawF, idx, 8u, nG); }
                PipeBarrier<PIPE_V>();

                // ---- 向量臂：本块 × 本块落窗的每条查询，两组 gate 假设都落盘 ----
                SetFlag<HardEvent::S_V>(0);          // 上一块的标量 gate 读结束 → 本块向量写
                WaitFlag<HardEvent::S_V>(0);
                for (int64_t q = 0; q < nq; ++q) {
                    if (wlo[q] >= whi[q]) { continue; }
                    Adds(d2, c0, -y0[q], (uint32_t)VEC_CH);
                    Mul(d2, d2, d2, (uint32_t)VEC_CH);
                    Adds(tt, c1, -y1[q], (uint32_t)VEC_CH);
                    Mul(tt, tt, tt, (uint32_t)VEC_CH);
                    Add(d2, d2, tt, (uint32_t)VEC_CH);
                    if (DD == 3) {
                        Adds(tt, c2, -y2[q], (uint32_t)VEC_CH);
                        Mul(tt, tt, tt, (uint32_t)VEC_CH);
                        Add(d2, d2, tt, (uint32_t)VEC_CH);
                    }
                    PipeBarrier<PIPE_V>();
                    Muls(tt, d2, -1.0f, (uint32_t)VEC_CH);       // 指示 clamp(r2s - d2, 0, 1)
                    Adds(tt, tt, r2s, (uint32_t)VEC_CH);
                    Maxs(tt, tt, 0.0f, (uint32_t)VEC_CH);
                    Mins(tt, tt, 1.0f, (uint32_t)VEC_CH);
                    PipeBarrier<PIPE_V>();
                    const int64_t gb = q * VEC_GSL;
                    WholeReduceMax(gg[gb], tt, uint64_t(64), (uint8_t)VEC_REP, 1, 1, 8);   // A 组
                    uint64_t m64[2] = { ~0ull, 0ull };
                    WholeReduceMax(gg[gb + 128], tt, m64, (int32_t)VEC_REP, 1, 1, 8);      // B 组
                }
                SetFlag<HardEvent::V_S>(0);
                WaitFlag<HardEvent::V_S>(0);

                // ---- 标量臂：只对"开门的 64 点块 ∩ 本查询窗"逐点精确复核，复核读 UB ----
                for (int64_t q = 0; q < nq; ++q) {
                    if (full[q] || wlo[q] >= whi[q]) { continue; }
                    const int64_t gb = q * VEC_GSL;
                    const int64_t relLo = wlo[q] - base;
                    const int64_t relHi = whi[q] - base;
                    for (int64_t rb = 0; rb < VEC_REP; ++rb) {
                        const int64_t r0 = rb * 64;
                        if (r0 >= relHi) { break; }
                        if ((r0 + 64) <= relLo) { continue; }    // 整个 64 点块都在窗左 ⇒ 不扫
                        const float g00 = gg.GetValue((uint32_t)(gb + rb * 2));
                        const float g08 = gg.GetValue((uint32_t)(gb + rb * 8));
                        const float g10 = gg.GetValue((uint32_t)(gb + 128 + rb * 2));
                        const float g18 = gg.GetValue((uint32_t)(gb + 128 + rb * 8));
                        if (g00 <= 0.0f && g08 <= 0.0f && g10 <= 0.0f && g18 <= 0.0f) { continue; }
                        const int64_t s0 = (relLo > r0) ? relLo : r0;
                        const int64_t s1 = (relHi < (r0 + 64)) ? relHi : (r0 + 64);
                        for (int64_t e = s0; e < s1; ++e) {
                            const int64_t g = base + e;
                            if (a.ignSame && g == (bq + q)) { continue; }     // 全局自身配对剔除
                            const uint32_t off = (uint32_t)(e * DD);
                            if (!(RadiusDist2Ub<DD, FP16>(rawU, rawF, off, y0[q], y1[q], y2[q]) <= a.r2)) {
                                continue;
                            }
                            RadiusPut(a.o0, a.o1, (bq + q) * kk + cnt[q], (bq + q), g, a0, b0, a1, b1);
                            ++cnt[q];
                            if (cnt[q] == kk) {
                                full[q] = true;
                                --remain;
                                break;
                            }
                        }
                        if (full[q]) { break; }
                    }
                }
                // 本块的 rawH/rawF 已被**标量臂**读过（S 流水）⇒ 下一块的 DataCopy（MTE2）之前必须
                //   全流水排空：`PipeBarrier<PIPE_ALL>`。v328 的 `V_MTE2` 只排向量读，管不住标量读。
                PipeBarrier<PIPE_ALL>();
            }
        }

        // 未填满的槽位写 (-1,-1)：与标量路径 `radius_done` 之后的循环逐槽等价
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t slot = (bq + q) * kk;
            for (int64_t c = cnt[q]; c < kk; ++c) {
                RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
            }
        }
    }
}
'''

DISPATCH_ANCHOR = '''    if (FP16 && !a.seg && a.n >= 256) {
        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
'''

DISPATCH_NEW = DISPATCH_ANCHOR + '''    // [v334] seg（多批）且门内写序 = `B ++ A`（= 第 132 炮门控命中的那 6 格：用例 2-7）
    //   四条前提全部可证：① `!a.probe && a.bhead` ⇒ 标量路径走的正是 `pass0=[xb,xbe)`、
    //   `pass1=[0,n)` 这两支（`radius.cpp:235` 的三区探针 `v313` 此时恒假）；
    //   ② 每相位内块升序 + 块内点升序 + 只扫窗内切片 ⇒ 点序不变（NOTES §2）；
    //   ③ 门是超集、复核用原判据 `d2 <= r2`（读 UB 平面，与 RadiusDist2 逐句同构）；
    //   ④ 写侧一字未动：同一 slot/cnt/ignSame/32 B 归属。
    //   其余格（单批 fp32/fp16、probe 三区、`bhead=false` 环绕）走的还是各自原路径，一个字节不动。
    if (a.seg && !a.probe && a.bhead && a.n >= 256 && a.bx >= 1 && a.by >= 1 && a.k > 0) {
        RadiusVecGateScanSeg<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
'''

ENDFIX = '''
#endif  // RADIUS_HAVE_VEC

// 一个核负责的查询区间'''


def main():
    with io.open(KERNEL, 'r', encoding='utf-8', newline='') as f:
        src = f.read()
    if '\r' in src:
        print('FAIL 源文件里已有 CR')
        return 1
    old_md5 = hashlib.md5(src.encode('utf-8')).hexdigest().upper()

    if 'RadiusVecGateScanSeg' in src:
        print('SKIP 已经打过补丁（md5 %s）' % old_md5)
        return 0

    # 1) 函数体：插在 CORE 段里那个 `#endif  // RADIUS_HAVE_VEC` 之前
    if src.count(ENDFIX) != 1:
        print('FAIL 锚点 ENDFIX 命中 %d 次' % src.count(ENDFIX))
        return 1
    src = src.replace(ENDFIX, FUNC + ENDFIX, 1)

    # 2) dispatch
    if src.count(DISPATCH_ANCHOR) != 1:
        print('FAIL 锚点 DISPATCH 命中 %d 次' % src.count(DISPATCH_ANCHOR))
        return 1
    src = src.replace(DISPATCH_ANCHOR, DISPATCH_NEW, 1)

    if '\r' in src:
        print('FAIL 补丁引入了 CR')
        return 1
    with io.open(KERNEL, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    new_md5 = hashlib.md5(src.encode('utf-8')).hexdigest().upper()
    print('OK  %s' % KERNEL)
    print('    md5 %s -> %s   %d B' % (old_md5, new_md5, len(src.encode('utf-8'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
