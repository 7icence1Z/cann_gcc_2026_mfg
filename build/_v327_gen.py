# -*- coding: utf-8 -*-
# [v327-vecgate3] 由 v326b 派生：把 RE 嫌疑逐条消掉，且每个"不确定"都做成不致命
import io, os, shutil, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
SRC, DST = 'v326b-vecgate2', 'v327-vecgate3'
A = os.path.join(ROOT, 'ops', 'radius', SRC)
B = os.path.join(ROOT, 'ops', 'radius', DST)
if os.path.isdir(B):
    shutil.rmtree(B)
shutil.copytree(A, B)

P = os.path.join(B, 'op_kernel', 'radius.cpp')
txt = io.open(P, 'rb').read().decode('utf-8')
assert '\r' not in txt

NEW = r'''#ifdef RADIUS_HAVE_VEC
using namespace AscendC;

constexpr int64_t VEC_CH  = 1024;              // 每块点数（64 的整数倍；与 v133 真机验证过的块宽一致）
constexpr int64_t VEC_REP = VEC_CH / 64;       // 每块 64 点 gate 个数
constexpr int64_t VEC_QB  = 16;                // 一批查询（共享一次解交错 + 一次跨流水排空）
constexpr int64_t VEC_GSL = 256;               // 每条查询独占的 gate 槽：A 组 [0,128) + B 组 [128,256)
constexpr float   VEC_FAR = 1.0e30f;           // 尾块未覆盖通道的填充（d2=inf ⇒ 指示=0 ⇒ 门关）

// [v327] 本函数把两处"本地无法验证、且猜错就会白掉一发"的真机语义做成**双假设 OR**：
//   ① `WholeReduceMax` 第三参是「计数形态标量」还是「位型数组」——两种都发一次（A 组 / B 组）；
//   ② 结果落点是 dense 的 `2r`（pinv 三处互证）还是 `8r`（v133 当初的读法）——两种偏移都读一次。
//   任一假设为真 ⇒ 该块必被打开；猜错的那一组只会**多开块**（多做标量复核），不会漏命中。
template <int DD>
__aicore__ inline void RadiusVecGateScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n = a.n;
    const int64_t kk = a.k;
    const float   r2s = a.r2 * 1.01f + 1e-30f;   // 预筛宽容阈（真命中的超集）
    const bool    canScan = (a.r > 0.0f) || (a.r2 > 0.0f);

    // ---- UB 静态布局（32 B 对齐；DD=3 时合计 53248 B）----
    uint32_t cur = 0u;
    const uint32_t oRaw = cur; cur += (uint32_t)(VEC_CH * DD * 4);
    const uint32_t oIdx = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC0  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC1  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC2  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oD2  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oTT  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oGG  = cur; cur += (uint32_t)(VEC_QB * VEC_GSL * 4);

    LocalTensor<float>    raw(TPosition::VECCALC, oRaw, (uint32_t)(VEC_CH * DD));
    LocalTensor<uint32_t> idx(TPosition::VECCALC, oIdx, (uint32_t)VEC_CH);
    LocalTensor<float>    c0 (TPosition::VECCALC, oC0,  (uint32_t)VEC_CH);
    LocalTensor<float>    c1 (TPosition::VECCALC, oC1,  (uint32_t)VEC_CH);
    LocalTensor<float>    c2 (TPosition::VECCALC, oC2,  (uint32_t)VEC_CH);
    LocalTensor<float>    d2 (TPosition::VECCALC, oD2,  (uint32_t)VEC_CH);
    LocalTensor<float>    tt (TPosition::VECCALC, oTT,  (uint32_t)VEC_CH);
    LocalTensor<float>    gg (TPosition::VECCALC, oGG,  (uint32_t)(VEC_QB * VEC_GSL));

    // 块内字节偏移表（`Gather` 的 `srcOffset`/`srcBaseAddr` **都是字节域**：
    //   refs/others/code/op_kernel/linalg_pinv.cpp:63/67，pinv_pipeline.h:339 三处互证）。
    // [v327] 用**标量 SetValue** 造表（v133 的真机形态）。`CreateVecIndex`+`Muls` 版本在
    //   127.0.0.1 之外无处可验，本发不赌；它是纯省时项（1024 次标量写 ≈ 几 µs），
    //   等向量路径在真机上跑通后再单独一发验证。
    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));
    }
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
        const int64_t fullEnd = (n / VEC_CH) * VEC_CH;
        const bool    hasTail = (fullEnd < n);
        const int64_t nIter   = fullEnd / VEC_CH + (hasTail ? 1 : 0);
        for (int64_t it = 0; it < nIter && remain > 0; ++it) {
            // [v327] 尾块**先**处理（v133 形态）：最后一个满块的残留不会影响尾块判定
            const int64_t base = (hasTail && it == 0) ? fullEnd
                                                      : (it - (hasTail ? 1 : 0)) * VEC_CH;
            const int64_t  valid = ((n - base) < VEC_CH) ? (n - base) : VEC_CH;
            const uint32_t nf    = (uint32_t)(valid * DD);
            // DataCopy 的 calCount 静默向下取整到 32 B（8 个 fp32）⇒ 向上补到 8 的倍数；
            //   补齐后仍落在 GM 张量最后一个 32 B 块内（GM 张量按 32 B 对齐分配）。v133 同形态、真机未报错。
            const uint32_t nf8 = (nf + 7u) & ~7u;
            DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            // 平面先整段填 VEC_FAR：Gather 只覆盖 [0,valid) ⇒ 未覆盖通道 d2=inf ⇒ 指示=0 ⇒ 门必关
            Duplicate(c0, VEC_FAR, (uint32_t)VEC_CH);
            Duplicate(c1, VEC_FAR, (uint32_t)VEC_CH);
            if (DD == 3) { Duplicate(c2, VEC_FAR, (uint32_t)VEC_CH); }
            PipeBarrier<PIPE_V>();
            Gather(c0, raw, idx, 0u, (uint32_t)valid);      // 第 0 分量（基址 0 B）
            Gather(c1, raw, idx, 4u, (uint32_t)valid);      // 第 1 分量（基址 4 B）
            if (DD == 3) { Gather(c2, raw, idx, 8u, (uint32_t)valid); }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);   // WAR：下一块的 DataCopy 不得覆盖 raw（Gather 是 raw 最后读者）
            WaitFlag<HardEvent::V_MTE2>(0);

            // ---- 向量臂：本块内 VEC_QB 条查询一次算完，两组 gate 假设都落盘 ----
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
                const int64_t gb = q * VEC_GSL;
                // A 组：pinv_pipeline.h:344 的**计数形态**标量 mask（逐字同构）
                WholeReduceMax(gg[gb], tt, uint64_t(64), (uint8_t)VEC_REP, 1, 1, 8);
                // B 组：v133 真机跑过的**位型数组** mask
                uint64_t m64[2] = { ~0ull, 0ull };
                WholeReduceMax(gg[gb + 128], tt, m64, (int32_t)VEC_REP, 1, 1, 8);
            }
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);

            // ---- 标量臂：只对"开门的 64 点块"做精确复核（门是超集，复核用原函数原阈值）----
            for (int64_t q = 0; q < nq; ++q) {
                if (full[q]) { continue; }
                const int64_t gb = q * VEC_GSL;
                for (int64_t rb = 0; rb < VEC_REP; ++rb) {
                    if (rb * 64 >= valid) { break; }
                    // 双假设 OR：{A,B} × {dense 2r, strided 8r}，任一 > 0 就开门
                    const float g00 = gg.GetValue((uint32_t)(gb + rb * 2));
                    const float g08 = gg.GetValue((uint32_t)(gb + rb * 8));
                    const float g10 = gg.GetValue((uint32_t)(gb + 128 + rb * 2));
                    const float g18 = gg.GetValue((uint32_t)(gb + 128 + rb * 8));
                    if (g00 <= 0.0f && g08 <= 0.0f && g10 <= 0.0f && g18 <= 0.0f) { continue; }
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
print('v327 kernel 字节 =', len(out.encode('utf-8')), ' 行数 =', out.count('\n') + 1)
for k in ('constexpr int64_t VEC_QB', 'uint64_t(64)', 'gb + 128 + rb * 8', 'VEC_FAR', 'idx.SetValue'):
    print('  %-24s -> %s' % (k, [i for i, ln in enumerate(out.split('\n'), 1) if k in ln]))
