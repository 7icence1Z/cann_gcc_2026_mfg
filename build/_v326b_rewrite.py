# -*- coding: utf-8 -*-
# [v326b] 设备侧两处修正（都在 RADIUS_HAVE_VEC 段内）：
#  A) WholeReduceMax 用 pinv_pipeline.h:344 的**逐字同构**形态：`uint64_t(64)` 标量计数 mask + repeats
#     （我原来写 mask[2] 位型 = 另一种语义，可能只在 lane6 上算 ⇒ 门几乎不开）。
#  B) 跨流水排空从「每条查询一次」改成「每块一次」：32 条查询的 gate 全落进 32 个槽，一次 V_S 后统一标量读。
#     c4 的排空次数从 7600×128=97 万降到 128×40 核 ——— 这是本发最大的耗时可疑项。
import io, sys
sys.stdout.reconfigure(encoding='utf-8')

P = r'ops\radius\v326b-vecgate2\op_kernel\radius.cpp'
txt = io.open(P, 'rb').read().decode('utf-8')
assert '\r' not in txt

NEW = r'''#ifdef RADIUS_HAVE_VEC
using namespace AscendC;

constexpr int64_t VEC_CH  = 1024;              // 每块点数（64 的整数倍；与 v133 真机验证过的块宽一致）
constexpr int64_t VEC_REP = VEC_CH / 64;       // 每块 64 点 gate 个数
constexpr int64_t VEC_QB  = 32;                // 一批查询（共享一次解交错 + 一次跨流水排空）
constexpr int64_t VEC_GS  = VEC_REP * 2 + 8;   // 每条查询独占的 gate 结果槽（float 个数）

template <int DD>
__aicore__ inline void RadiusVecGateScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n = a.n;
    const int64_t kk = a.k;
    const float   r2s = a.r2 * 1.01f + 1e-30f;   // 预筛宽容阈（真命中的超集）
    const bool    canScan = (a.r > 0.0f) || (a.r2 > 0.0f);

    // ---- UB 静态布局（32 B 对齐；DD=3 时合计 ~41 KB，远低于 192 KB）----
    uint32_t cur = 0u;
    const uint32_t oRaw = cur; cur += (uint32_t)(VEC_CH * DD * 4);
    const uint32_t oIdx = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC0  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC1  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC2  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oD2  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oTT  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oGG  = cur; cur += (uint32_t)(VEC_QB * VEC_GS * 4);

    LocalTensor<float>    raw(TPosition::VECCALC, oRaw, (uint32_t)(VEC_CH * DD));
    LocalTensor<uint32_t> idx(TPosition::VECCALC, oIdx, (uint32_t)VEC_CH);
    LocalTensor<float>    c0 (TPosition::VECCALC, oC0,  (uint32_t)VEC_CH);
    LocalTensor<float>    c1 (TPosition::VECCALC, oC1,  (uint32_t)VEC_CH);
    LocalTensor<float>    c2 (TPosition::VECCALC, oC2,  (uint32_t)VEC_CH);
    LocalTensor<float>    d2 (TPosition::VECCALC, oD2,  (uint32_t)VEC_CH);
    LocalTensor<float>    tt (TPosition::VECCALC, oTT,  (uint32_t)VEC_CH);
    LocalTensor<float>    gg (TPosition::VECCALC, oGG,  (uint32_t)(VEC_QB * VEC_GS));

    // 块内字节偏移表：`Gather` 的 `srcOffset` 与 `srcBaseAddr` **都是字节域**
    //   refs/others/code/op_kernel/linalg_pinv.cpp:63 `indices.SetValue(i, i * pitch * sizeof(float))`
    //   refs/others/code/op_kernel/linalg_pinv.cpp:67 `Gather(norms, matrix, indices, column * sizeof(float), n)`
    //   refs/others/code/op_kernel/pinv_pipeline.h:339  `Muls(offsets, offsets, static_cast<int32_t>(pitch*4), size)`
    // 造表用向量而不是 1024 次标量 SetValue：pinv_pipeline.h:339 是同一张表的同一种造法
    //   （`CreateVecIndex` 的入参是 `indices.ReinterpretCast<int32_t>()`，`indices` 就是 LocalTensor<uint32_t>`）。
    {
        LocalTensor<int32_t> off32 = idx.ReinterpretCast<int32_t>();
        CreateVecIndex(off32, int32_t(0), (int32_t)VEC_CH);
        PipeBarrier<PIPE_V>();
        Muls(off32, off32, (int32_t)(DD * 4), (int32_t)VEC_CH);
        PipeBarrier<PIPE_V>();
    }
    Duplicate(c0, 0.0f, (uint32_t)VEC_CH);   // 平面清零：尾块超出 valid 的通道保持有限值
    Duplicate(c1, 0.0f, (uint32_t)VEC_CH);
    if (DD == 3) { Duplicate(c2, 0.0f, (uint32_t)VEC_CH); }
    PipeBarrier<PIPE_ALL>();

    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);                 // 单参数形态：refs/ascendc-example-celu 实证

    for (int64_t bq = qs0; bq < qs1; bq += VEC_QB) {
        const int64_t nq = ((qs1 - bq) < VEC_QB) ? (qs1 - bq) : VEC_QB;
        int64_t cnt[VEC_QB];
        float   y0[VEC_QB], y1[VEC_QB], y2[VEC_QB];
        bool    full[VEC_QB];
        int64_t remain = 0;
        for (int64_t q = 0; q < nq; ++q) {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (bq + q) * DD;
            y0[q] = yf[0];
            y1[q] = yf[1];
            y2[q] = (DD == 3) ? yf[2] : 0.0f;
            cnt[q] = 0;
            full[q] = !canScan;                 // r <= 0 ⇒ 该查询整段留空
            if (!full[q]) { ++remain; }
        }
        for (int64_t base = 0; base < n && remain > 0; base += VEC_CH) {
            const int64_t  valid = ((n - base) < VEC_CH) ? (n - base) : VEC_CH;
            const uint32_t nf  = (uint32_t)(valid * DD);
            // DataCopy 的 calCount 静默向下取整到 32 B（8 个 fp32）⇒ 尾部向上补到 8 的倍数；
            //   补齐后仍落在 GM 张量最后一个 32 B 块内（Ascend 的 GM 张量按 32 B 对齐分配）⇒ 不越界
            const uint32_t nf8 = (nf + 7u) & ~7u;
            DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Gather(c0, raw, idx, 0u, (uint32_t)valid);      // 第 0 分量（基址 0 B）
            Gather(c1, raw, idx, 4u, (uint32_t)valid);      // 第 1 分量（基址 4 B）
            if (DD == 3) { Gather(c2, raw, idx, 8u, (uint32_t)valid); }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);   // WAR：下一块的 DataCopy 不得覆盖 raw（Gather 是 raw 最后读者）
            WaitFlag<HardEvent::V_MTE2>(0);

            // ---- 向量臂：本块内 32 条查询一次算完，gate 全落 gg 的 32 个独立槽 ----
            SetFlag<HardEvent::S_V>(0);      // 上一块的标量 gate 读结束 → 本块向量写
            WaitFlag<HardEvent::S_V>(0);
            for (int64_t q = 0; q < nq; ++q) {
                if (full[q]) { continue; }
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
                // 指示向量 clamp(r2s - d2, 0, 1)：避开 Compare 的位压缩 mask（位序仓内无一手证据）
                Muls(tt, d2, -1.0f, (uint32_t)VEC_CH);
                Adds(tt, tt, r2s, (uint32_t)VEC_CH);
                Maxs(tt, tt, 0.0f, (uint32_t)VEC_CH);
                Mins(tt, tt, 1.0f, (uint32_t)VEC_CH);
                PipeBarrier<PIPE_V>();
                // 与 pinv_pipeline.h:344 **逐字同构**（同为"64 元素一组、多组"的归约）：
                //   `WholeReduceMax(red, prod, uint64_t(64), static_cast<uint8_t>(full), 1, 1, 8)`
                //   第三参是标量 `uint64_t`（计数形态）；结果 dense 存放：值在 `2r`、索引位型在 `2r+1`
                //   —— 候 Tail 续写 `red[full*2]`（:345）与偶位掩码 `0x5555`（:346）、`chunk*2+1`（:348）三处互证。
                WholeReduceMax(gg[q * VEC_GS], tt, uint64_t(64), (uint8_t)VEC_REP, 1, 1, 8);
            }
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);

            // ---- 标量臂：只对"开门的 64 点块"做精确复核（门是超集，复核用原函数原阈值）----
            for (int64_t q = 0; q < nq; ++q) {
                if (full[q]) { continue; }
                const int64_t gg0 = q * VEC_GS;
                for (int64_t rb = 0; rb < VEC_REP; ++rb) {
                    if (rb * 64 >= valid) { break; }
                    if (gg.GetValue((uint32_t)(gg0 + rb * 2)) <= 0.0f) { continue; }   // 组内无近似命中
                    for (uint32_t e = 0; e < 64u; ++e) {
                        const int64_t jj = rb * 64 + (int64_t)e;
                        if (jj >= valid) { break; }
                        if (tt.GetValue((uint32_t)jj) <= 0.0f) { continue; }
                        const int64_t g = base + jj;
                        if (a.ignSame && g == (bq + q)) { continue; }                  // 全局自身配对剔除
                        if (!(RadiusDist2<DD, false>(a.x, g, y0[q], y1[q], y2[q]) <= a.r2)) { continue; }
                        RadiusPut(a.o0, a.o1, (bq + q) * kk + cnt[q], (bq + q), g, a0, b0, a1, b1);
                        ++cnt[q];
                        if (cnt[q] == kk) { full[q] = true; --remain; break; }
                    }
                    if (full[q]) { break; }
                }
            }
        }
        // 未填满的槽位写 (-1,-1)：只在 [cnt, k) 上写，与标量路径 `radius_done` 之后的循环逐槽等价
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t slot = (bq + q) * kk;
            for (int64_t c = cnt[q]; c < kk; ++c) {
                RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
            }
        }
    }
}
#endif  // RADIUS_HAVE_VEC'''

i0 = txt.index('#ifdef RADIUS_HAVE_VEC')
i1 = txt.index('#endif  // RADIUS_HAVE_VEC') + len('#endif  // RADIUS_HAVE_VEC')
out = txt[:i0] + NEW + txt[i1:]
assert '\r' not in out
io.open(P, 'wb').write(out.encode('utf-8'))
print('已重写向量段，字节 =', len(out.encode('utf-8')), '行数 =', out.count('\n') + 1)
for k in ('VEC_CH  = 1024', 'uint64_t(64)', 'static_cast<uint8_t>', '(uint8_t)VEC_REP', 'gg0 + rb * 2'):
    print('  锚点 %-24s -> %s' % (k, [i for i, ln in enumerate(out.split('\n'), 1) if k in ln]))
