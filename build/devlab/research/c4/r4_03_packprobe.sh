#!/bin/bash
# r4_01 — c4 稠密扫内层的**真机 A/B 成本探针**（同一 .o、同一 launch 路径，靠 tiling 选臂）
#
#   x  float [2n]     点（交错 D=2）
#   q  float [2m]     查询中心
#   prm int32 [ridx+1, mode+1]   两个标量参数（值从不读，只读 shape）
#   o0 int64 [m*K] , o1 int32 [m*K]
#
#   mode 0 = 现状复刻（5 算 + CompareScalar + GatherMask + 标量取槽）   ← 语义基准
#   mode 1 = 只 5 算（无比较、无压实、无写）                            ← 隔离算术成本
#   mode 2 = 只"带内预定 + 一次压实"（2 比较 + AND + GatherMask）        ← 隔离预定成本
#   mode 3 = 带内预定全路（2 比较 + AND → 带内压实 → 窄段 6 算 + 压实）  ← 主候选（语义与 0 相同）
#   mode 4 = 5 算 + 比较（无压实、无写）                                ← 隔离压实成本
#   mode 5 = 带内预定全路，但预定式换成 Adds+Mul+Cmp（3 条全宽）        ← 零新 API 的备选
#   mode 6..9 = 现状复刻，但 lane 砍到 512/256/128/64（8/4/2/1 repeat）  ← ⭐ L4/L5 判决实验
#   mode 20   = ⭐ r4_03 唯一变量：GatherMask 的 dst 用**运行期元素偏移**（首尾相接），偏移 32 B 对齐
#   mode 21   = 同 mode 20，但 dst 整体 +1 元素（4 B） ⇒ 裁决"dst 是否必须 32 B 对齐"
#   mode20/21 的判定 = o0 前 2048 个 int64 必须逐位等于闭合式：slot s 在段 t=s//256 ⇒ 值 t + 8*(s-256t)
#               只在 r=0.002/0.004 跑（该 r 下 hits=1.6/6.3 ⇒ 无查询顶满 ⇒ 无早退 ⇒ 各臂块数相同）
#
# 计时口径：单核（blockDim=1），每 rep = 190 查询 × 64 块 = 12160 对，与 c4 每核工作量同量级。
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
B=/workspace/dsh/builds/c4cost
P=$B/proj
H=/workspace/dsh/harness/c4cost
rm -rf $B $H
mkdir -p $B $H

echo "===== 1. IR json ====="
cat > $B/rc.json <<'EOF'
[
{
  "op": "RadiusCost",
  "input_desc": [
    {"name": "x",   "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "q",   "param_type": "required", "format": ["ND"], "type": ["float"]},
    {"name": "prm", "param_type": "required", "format": ["ND"], "type": ["int32"]}
  ],
  "output_desc": [
    {"name": "o0", "param_type": "required", "format": ["ND"], "type": ["int64"]},
    {"name": "o1", "param_type": "required", "format": ["ND"], "type": ["int32"]}
  ]
}
]
EOF
msopgen gen -i $B/rc.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $P -op RadiusCost > $B/gen.log 2>&1
echo "gen rc=$?"
grep -iE 'error' $B/gen.log | head -5

echo
echo "===== 2. tiling header ====="
cat > $P/op_kernel/radius_cost_tiling.h <<'EOF'
#ifndef RADIUS_COST_TILING_H
#define RADIUS_COST_TILING_H
#include <cstdint>

struct RadiusCostTilingData {
    uint32_t m;
    uint32_t K;
    uint32_t n;
    uint32_t mode;
    uint32_t ridx;
    float    r2;
    float    r2w;
    float    rv;
};

#endif // RADIUS_COST_TILING_H
EOF

echo "===== 3. kernel ====="
cat > $P/op_kernel/radius_cost.cpp <<'EOF'
#include "kernel_operator.h"
#include "radius_cost_tiling.h"

using namespace AscendC;
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);

namespace {
constexpr uint32_t NBX = 2048u;
constexpr float    FARX = 1.0e30f;
constexpr float    EPSW = 0.000244140625f;   // 2^-12
}

extern "C" __global__ __aicore__ void radius_cost(GM_ADDR x, GM_ADDR q, GM_ADDR prm,
                                                  GM_ADDR o0, GM_ADDR o1,
                                                  GM_ADDR workspace, GM_ADDR tiling)
{
    REGISTER_TILING_DEFAULT(RadiusCostTilingData);
    GET_TILING_DATA(t, tiling);
    (void)prm; (void)workspace;

    const uint32_t m    = t.m;
    const uint32_t kk   = t.K;
    const uint32_t n    = t.n;
    const uint32_t mode = t.mode;
    const float    r2   = t.r2;
    const float    r2w  = t.r2w;
    const float    rv   = t.rv;
    if (GetBlockIdx() != 0u) { return; }
    if (m == 0u || kk == 0u || n == 0u) { return; }
    if (m > 512u) { return; }

    const uint32_t NB = NBX;
    uint32_t cur = 0u;
    const uint32_t oMK  = cur; cur += 1024u;
    const uint32_t oMA  = cur; cur += 1024u;
    const uint32_t oMB  = cur; cur += 1024u;
    const uint32_t oC0  = cur; cur += NB * 4u;
    const uint32_t oC1  = cur; cur += NB * 4u;
    const uint32_t oD2  = cur; cur += NB * 4u;
    const uint32_t oTT  = cur; cur += NB * 4u;
    const uint32_t oB0  = cur; cur += NB * 4u;
    const uint32_t oB1  = cur; cur += NB * 4u;
    const uint32_t oIX  = cur; cur += NB * 4u;
    const uint32_t oIXB = cur; cur += NB * 4u;
    const uint32_t oSEL = cur; cur += NB * 4u;
    const uint32_t oSL2 = cur; cur += NB * 4u;
    const uint32_t oRAW = cur; cur += NB * 2u * 4u;
    const uint32_t oQY0 = cur; cur += 2048u;
    const uint32_t oQY1 = cur; cur += 2048u;
    const uint32_t oQHI = cur; cur += 2048u;
    const uint32_t oQLO = cur; cur += 2048u;
    const uint32_t oQCT = cur; cur += 2048u;
    const uint32_t oQFL = cur; cur += 2048u;
    const uint32_t oM8  = cur; cur += 8u * 1024u;   // mode 20/21: 8 张带段掩码
    const uint32_t oPK  = cur; cur += NB * 4u;      // mode 20/21: 压进同一缓冲（首尾相接）
    const uint32_t oMD  = cur; cur += NB * 4u;      // mode 20/21: 每 lane 的 (i % 8) 浮点表
    const uint32_t ubEnd = cur;
    if (ubEnd > (188u * 1024u)) { return; }

    TPipe pipe;
    TBuf<TPosition::VECCALC> ubb;
    pipe.InitBuffer(ubb, (int32_t)ubEnd);

    LocalTensor<uint8_t>  mk (TPosition::VECCALC, oMK,  1024u);
    LocalTensor<uint8_t>  ma (TPosition::VECCALC, oMA,  1024u);
    LocalTensor<uint8_t>  mb (TPosition::VECCALC, oMB,  1024u);
    LocalTensor<float>    c0 (TPosition::VECCALC, oC0,  NB);
    LocalTensor<float>    c1 (TPosition::VECCALC, oC1,  NB);
    LocalTensor<float>    d2 (TPosition::VECCALC, oD2,  NB);
    LocalTensor<float>    tt (TPosition::VECCALC, oTT,  NB);
    LocalTensor<float>    b0 (TPosition::VECCALC, oB0,  NB);
    LocalTensor<float>    b1 (TPosition::VECCALC, oB1,  NB);
    LocalTensor<int32_t>  ixs(TPosition::VECCALC, oIX,  NB);
    LocalTensor<int32_t>  ixb(TPosition::VECCALC, oIXB, NB);
    LocalTensor<int32_t>  sl (TPosition::VECCALC, oSEL, NB);
    LocalTensor<int32_t>  s2 (TPosition::VECCALC, oSL2, NB);
    LocalTensor<uint32_t> ixu(TPosition::VECCALC, oIXB, NB);
    LocalTensor<uint32_t> slu(TPosition::VECCALC, oSEL, NB);
    LocalTensor<float>    raw(TPosition::VECCALC, oRAW, NB * 2u);
    LocalTensor<float>    qy0(TPosition::VECCALC, oQY0, 512u);
    LocalTensor<float>    qy1(TPosition::VECCALC, oQY1, 512u);
    LocalTensor<float>    qhi(TPosition::VECCALC, oQHI, 512u);
    LocalTensor<float>    qlo(TPosition::VECCALC, oQLO, 512u);
    LocalTensor<uint32_t> qct(TPosition::VECCALC, oQCT, 512u);
    LocalTensor<uint32_t> qfl(TPosition::VECCALC, oQFL, 512u);
    LocalTensor<uint8_t>  m8 (TPosition::VECCALC, oM8, 8u * 1024u);
    LocalTensor<int32_t>  pk (TPosition::VECCALC, oPK, NB);
    LocalTensor<float>    md (TPosition::VECCALC, oMD, NB);

    GlobalTensor<float> gx;
    gx.SetGlobalBuffer((__gm__ float *)x);
    __gm__ float   *pq = (__gm__ float *)q;
    __gm__ int64_t *p0 = (__gm__ int64_t *)o0;
    __gm__ int32_t *p1 = (__gm__ int32_t *)o1;

    // ---- 每核一次的索引表与查询中心（标量，v373 真机 8/8 形态）----
    float fv = 0.0f;   // CCE 禁止 uint32->float 强转 ⇒ 用浮点累加器造 (i % 8) 表
    for (uint32_t e = 0u; e < NB; ++e) {
        ixs.SetValue((int32_t)e, (int32_t)e);
        ixb.SetValue((int32_t)e, (int32_t)(e * 8u));
        md.SetValue((int32_t)e, fv);
        fv += 1.0f;
        if (fv > 7.0f) { fv = 0.0f; }
    }
    PipeBarrier<PIPE_ALL>();
    Duplicate(sl, (int32_t)0, (int32_t)NB);
    Duplicate(s2, (int32_t)0, (int32_t)NB);

    for (uint32_t qq = 0u; qq < m; ++qq) {
        const float y0 = pq[(int64_t)qq * 2];
        const float y1 = pq[(int64_t)qq * 2 + 1];
        qy0.SetValue((int32_t)qq, y0);
        qy1.SetValue((int32_t)qq, y1);
        const float ay = (y1 < 0.0f) ? -y1 : y1;
        const float w  = (ay + rv) * EPSW;
        qhi.SetValue((int32_t)qq, y1 + rv + w);
        qlo.SetValue((int32_t)qq, y1 - rv - w);
        qct.SetValue((int32_t)qq, 0u);
        qfl.SetValue((int32_t)qq, 0u);
    }
    PipeBarrier<PIPE_ALL>();

    float sinkf = 0.0f;

    uint32_t pref[9];            // mode 20/22 的段前缀和（dump 在收尾之后做）
    uint32_t g_al = 0u, g_nvu = 0u;   // 跨块带出（dump 在循环外）
    for (int64_t nbase = 0; nbase < (int64_t)n; nbase += (int64_t)NB) {
        const int64_t valid = (((int64_t)n - nbase) < (int64_t)NB) ? ((int64_t)n - nbase) : (int64_t)NB;
        uint32_t nvu = (uint32_t)valid;
        uint32_t al  = (uint32_t)(((valid + 63) / 64) * 64);
        // ---- 宽度扫描（L4/L5 判决实验）：mode 6/7/8/9 = 同一条 7 指令链，只把 lane 数砍到 512/256/128/64
        if (mode >= 6u) {
            const uint32_t W = (mode == 6u) ? 512u : (mode == 7u) ? 256u : (mode == 8u) ? 128u : 64u;
            if (nvu > W) { nvu = W; }
            if (al  > W) { al  = W; }
        }
        const uint32_t nf8 = (uint32_t)(((valid * 2) + 7) & ~((int64_t)7));

        DataCopy(raw, gx[(uint32_t)(nbase * 2)], nf8);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Duplicate(c0, FARX, NB);
        Duplicate(c1, FARX, NB);
        PipeBarrier<PIPE_V>();
        Gather(c0, raw, ixu, 0u, nvu);
        Gather(c1, raw, ixu, 4u, nvu);
        PipeBarrier<PIPE_V>();

        if (mode == 20u || mode == 21u || mode == 22u) {
            // ---- r4_03 唯一变量：GatherMask 的 dst 用运行期元素偏移，8 段首尾相接 ----
            // 掩码 = (lane % 8 == t) ⇒ 每段计数恒为 256（nvu=2048 时），段起点 = 256*t（1024 B，32 B 对齐）
            // mode 21 把整块 dst 再 +1 元素（4 B）⇒ 故意制造 32 B 不对齐
            const uint32_t Q8 = 8u;
            uint32_t nq = (m < 64u) ? m : 64u;
            const int32_t  dsh = (mode == 21u) ? 1 : 0;
            for (uint32_t qb = 0u; qb + Q8 <= nq; qb += Q8) {
                pref[0] = 0u;
                float ft8 = 0.0f;
                for (uint32_t t8 = 0u; t8 < Q8; ++t8, ft8 += 1.0f) {
                    // ⭐ 定案发：掩码容量必须 >= calCount（2048 lane => 256 B），容量 1024 时原语只产出 64 lane
                    LocalTensor<uint8_t> mq(TPosition::VECCALC, oM8, 2048u);
                    CompareScalar(mq, md, ft8, CMPMODE::EQ, al);
                    PipeBarrier<PIPE_V>();
                    uint64_t cnt = 0u;   // 与 mode 0 的 selv 同类型（uint64_t），否则签名不符编不过
                    const uint32_t dof = (mode == 22u) ? (t8 * 256u)
                                                       : (pref[t8] + (uint32_t)dsh);
                    // ⭐ 显式基址构造，不用 pk[dof] 子张量视图（真机跑通的那版从不给 dst 加下标）
                    LocalTensor<int32_t> dv(TPosition::VECCALC, oPK + dof * 4u, NB - dof);
                    GatherMask(dv, ixs,
                               mq.ReinterpretCast<uint32_t>(), true, nvu,
                               GatherMaskParams{1, 1, 0, 0}, cnt);
                    PipeBarrier<PIPE_ALL>();
                    pref[t8 + 1] = pref[t8] + (uint32_t)cnt;
                }
                // ---- 覆盖律：同一条 CompareScalar 只改 calCount，看掩码置位数如何增长 ----
                LocalTensor<uint8_t> mc(TPosition::VECCALC, oM8 + 4u * 1024u, 4096u);
                CompareScalar(mc, md, 0.0f, CMPMODE::EQ, 64u);
                CompareScalar(mc[1024], md, 0.0f, CMPMODE::EQ, 256u);
                CompareScalar(mc[2048], md, 0.0f, CMPMODE::EQ, 1024u);
                CompareScalar(mc[3072], md, 0.0f, CMPMODE::EQ, al);   // 变量 al（原为字面量 2048u）
                g_al = al;
                g_nvu = nvu;
                PipeBarrier<PIPE_ALL>();
            }
            continue;
        }

        for (uint32_t qq = 0u; qq < m; ++qq) {
            if (qfl.GetValue((int32_t)qq) != 0u) { continue; }
            SetFlag<HardEvent::S_V>(0);
            WaitFlag<HardEvent::S_V>(0);
            const float yy0 = qy0.GetValue((int32_t)qq);
            const float yy1 = qy1.GetValue((int32_t)qq);
            int64_t cntq = (int64_t)qct.GetValue((int32_t)qq);

            if (mode == 0u || mode == 1u || mode == 4u || mode >= 6u) {
                // ---------- 现状复刻 ----------
                Adds(d2, c0, -yy0, al);
                Mul(d2, d2, d2, al);
                Adds(tt, c1, -yy1, al);
                Mul(tt, tt, tt, al);
                Add(d2, d2, tt, al);
                PipeBarrier<PIPE_V>();
                if (mode == 1u) {
                    if (d2.GetValue(0) == -12345.0f) { sinkf += 1.0f; }
                } else {
                    CompareScalar(mk, d2, r2, CMPMODE::LE, al);
                    PipeBarrier<PIPE_V>();
                    if (mode == 4u) {
                        if (mk.GetValue(0) == (uint8_t)0xFFu) { sinkf += 1.0f; }
                    } else {
                        uint64_t selv = 0u;
                        GatherMask(sl, ixs, mk.ReinterpretCast<uint32_t>(), true, nvu,
                                   GatherMaskParams{1, 1, 0, 0}, selv);
                        PipeBarrier<PIPE_ALL>();
                        int64_t nh = (int64_t)selv;
                        if (nh > (int64_t)NB) { nh = (int64_t)NB; }
                        for (int64_t r = 0; r < nh && cntq < (int64_t)kk; ++r) {
                            const int64_t g = nbase + (int64_t)sl.GetValue((int32_t)r);
                            if (g != (int64_t)qq) {
                                const int64_t so = (int64_t)kk * (int64_t)qq + cntq;
                                p0[so] = g;
                                p1[so] = (int32_t)g;
                                ++cntq;
                            }
                        }
                    }
                }
            } else {
                // ---------- 带内预定：|x1 - y1| <= r ----------
                if (mode == 5u) {
                    Adds(tt, c1, -yy1, al);
                    Mul(tt, tt, tt, al);
                    PipeBarrier<PIPE_V>();
                    CompareScalar(mk, tt, r2w, CMPMODE::LE, al);
                } else {
                    CompareScalar(mk, c1, qhi.GetValue((int32_t)qq), CMPMODE::LE, al);
                    CompareScalar(mb, c1, qlo.GetValue((int32_t)qq), CMPMODE::GE, al);
                    PipeBarrier<PIPE_V>();
                    And(mk.ReinterpretCast<uint32_t>(), mk.ReinterpretCast<uint32_t>(),
                        mb.ReinterpretCast<uint32_t>(), (int32_t)(al / 32u));
                }
                PipeBarrier<PIPE_V>();
                uint64_t selv = 0u;
                GatherMask(sl, ixb, mk.ReinterpretCast<uint32_t>(), true, nvu,
                           GatherMaskParams{1, 1, 0, 0}, selv);
                PipeBarrier<PIPE_ALL>();
                if (mode == 2u) {
                    if (selv == 0xFFFFFFFFFFFFFFFFULL) { sinkf += 1.0f; }
                } else {
                    uint32_t nb = (uint32_t)(((selv + 63u) / 64u) * 64u);
                    if (nb > NB) { nb = NB; }
                    if (nb > 0u && selv > 0u) {
                        Gear:
                        Gather(b0, raw, slu, 0u, nb);
                        Gather(b1, raw, slu, 4u, nb);
                        PipeBarrier<PIPE_V>();
                        Adds(d2, b0, -yy0, nb);
                        Mul(d2, d2, d2, nb);
                        Adds(tt, b1, -yy1, nb);
                        Mul(tt, tt, tt, nb);
                        Add(d2, d2, tt, nb);
                        PipeBarrier<PIPE_V>();
                        CompareScalar(mk, d2, r2, CMPMODE::LE, nb);
                        PipeBarrier<PIPE_V>();
                        uint64_t selv2 = 0u;
                        GatherMask(s2, ixb, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)selv,
                                   GatherMaskParams{1, 1, 0, 0}, selv2);
                        PipeBarrier<PIPE_ALL>();
                        int64_t nh = (int64_t)selv2;
                        if (nh > (int64_t)NB) { nh = (int64_t)NB; }
                        for (int64_t r = 0; r < nh && cntq < (int64_t)kk; ++r) {
                            const int64_t g = nbase + (int64_t)(s2.GetValue((int32_t)r) >> 3);
                            if (g != (int64_t)qq) {
                                const int64_t so = (int64_t)kk * (int64_t)qq + cntq;
                                p0[so] = g;
                                p1[so] = (int32_t)g;
                                ++cntq;
                            }
                        }
                    }
                }
            }
            qct.SetValue((int32_t)qq, (uint32_t)cntq);
            if (cntq >= (int64_t)kk) { qfl.SetValue((int32_t)qq, 1u); }
        }
    }

    // ---- 空槽收尾 (-1,-1) ----
    for (uint32_t qq = 0u; qq < m; ++qq) {
        int64_t cs = (int64_t)qct.GetValue((int32_t)qq);
        for (int64_t c = cs; c < (int64_t)kk; ++c) {
            const int64_t so = (int64_t)kk * (int64_t)qq + c;
            p0[so] = (int64_t)-1;
            p1[so] = (int32_t)-1;
        }
    }
    // ---- mode 20/22 的诊断 dump：必须在空槽收尾之后（收尾会把整个 o0 抹成 -1）----
    if (mode == 20u || mode == 22u) {
        const int32_t ob = (mode == 22u) ? 2100 : 0;
        for (int32_t s = 0; s < 2048; ++s) { p0[ob + s] = (int64_t)pk.GetValue(s); }
        for (int32_t u = 0; u < 9; ++u) { p0[ob + 2048 + u] = (int64_t)pref[u]; }
    }
    // ---- 掩码置位数：裁决 CompareScalar 到底压了多少 lane ----
    if (mode == 20u) {
        PipeBarrier<PIPE_ALL>();
        LocalTensor<uint32_t> m8w(TPosition::VECCALC, oM8, 2048u);
        int64_t tot = 0, fr = 0;
        for (int32_t w = 0; w < 64; ++w) {
            const uint32_t x = m8w.GetValue(w);
            int64_t c = 0;
            for (int32_t b = 0; b < 32; ++b) { if (((x >> b) & 1u) != 0u) { ++c; } }
            tot += c;
            if (w < 2) { fr += c; }
        }
        p0[2100] = tot;   // mask#0 在 2048 lane 上的置位数（期望 256）
        p0[2101] = fr;    // 其中前 64 lane（期望 8）
        // ---- 覆盖律四个 calCount 的置位数（期望 8 / 32 / 128 / 256）----
        for (int32_t k = 0; k < 4; ++k) {
            LocalTensor<uint32_t> mw(TPosition::VECCALC, oM8 + (4 + k) * 1024u, 64u);
            int64_t t2 = 0;
            for (int32_t w = 0; w < 64; ++w) {
                const uint32_t x = mw.GetValue(w);
                for (int32_t b = 0; b < 32; ++b) { if (((x >> b) & 1u) != 0u) { ++t2; } }
            }
            p0[2110 + k] = t2;
        }
        // ---- md 表完好性（纯标量读）----
        int64_t summd = 0, c0 = 0, c1 = 0, c7 = 0;
        for (int32_t e = 0; e < 2048; ++e) {
            const float v = md.GetValue(e);
            summd += (int64_t)v;
            if (v == 0.0f) { ++c0; }
            if (v == 1.0f) { ++c1; }
            if (v == 7.0f) { ++c7; }
        }
        p0[2120] = summd;          // 期望 7168 = 256*(0+1+..+7)
        p0[2121] = c0;             // 期望 256
        p0[2122] = c1;             // 期望 256
        p0[2123] = c7;             // 期望 256
        p0[2124] = (int64_t)md.GetValue(64);    // 期望 0
        p0[2125] = (int64_t)md.GetValue(1999);  // 期望 7
        p0[2130] = (int64_t)g_al;
        p0[2131] = (int64_t)g_nvu;
    }
    if (sinkf == -777.0f) { p1[0] = (int32_t)-1; }
}
EOF
sed -i 's/^                    Gear:$//' $P/op_kernel/radius_cost.cpp
sed -i 's/^                        Gear:$//' $P/op_kernel/radius_cost.cpp
grep -n "Gear" $P/op_kernel/radius_cost.cpp

echo
echo "===== 4. host ====="
cat > $P/op_host/radius_cost.cpp <<'EOF'
#include "../op_kernel/radius_cost_tiling.h"
#include "register/op_def_registry.h"

namespace optiling {
static const float RV_TAB[8] = {0.002f, 0.004f, 0.006f, 0.009f, 0.012f, 0.02f, 0.03f, 0.05f};

static ge::graphStatus TilingFunc(gert::TilingContext* context)
{
    RadiusCostTilingData *t = context->GetTilingData<RadiusCostTilingData>();
    const gert::StorageShape* sx = context->GetInputShape(0);
    const gert::StorageShape* sq = context->GetInputShape(1);
    const gert::StorageShape* sp = context->GetInputShape(2);
    if (sx == nullptr || sq == nullptr || sp == nullptr) { return ge::GRAPH_FAILED; }
    const int64_t d0 = sp->GetStorageShape().GetDim(0);
    const int64_t d1 = sp->GetStorageShape().GetDim(1);
    if (d1 < 1 || d1 > 64) { return ge::GRAPH_FAILED; }
    t->m    = (uint32_t)sq->GetStorageShape().GetDim(0);
    t->n    = (uint32_t)(sx->GetStorageShape().GetDim(0) / 2);
    t->K    = 64u;
    t->ridx = (uint32_t)(d0 - 1);
    t->mode = (uint32_t)(d1 - 1);
    const float r  = RV_TAB[(d0 - 1) & 7];
    t->rv  = r;
    t->r2  = r * r;
    t->r2w = (r * r) * 1.0009765625f;
    context->SetBlockDim(1);
    size_t *ws = context->GetWorkspaceSizes(1);
    ws[0] = 0;
    return ge::GRAPH_SUCCESS;
}
}  // namespace optiling

namespace ge {
static ge::graphStatus InferShape(gert::InferShapeContext* context)
{
    const gert::Shape* sq = context->GetInputShape(1);
    const int64_t m = sq->GetDim(0);
    gert::Shape* so = context->GetOutputShape(0);
    gert::Shape* si = context->GetOutputShape(1);
    so->SetDimNum(2); so->SetDim(0, m); so->SetDim(1, 64);
    si->SetDimNum(2); si->SetDim(0, m); si->SetDim(1, 64);
    return GRAPH_SUCCESS;
}
static ge::graphStatus InferDataType(gert::InferDataTypeContext* context)
{
    (void)context->GetInputDataType(0);
    context->SetOutputDataType(0, ge::DT_INT64);
    context->SetOutputDataType(1, ge::DT_INT32);
    return GRAPH_SUCCESS;
}
}  // namespace ge

namespace ops {
class RadiusCost : public OpDef {
public:
    explicit RadiusCost(const char* name) : OpDef(name)
    {
        this->Input("x").ParamType(REQUIRED).DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND}).UnknownShapeFormat({ge::FORMAT_ND});
        this->Input("q").ParamType(REQUIRED).DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND}).UnknownShapeFormat({ge::FORMAT_ND});
        this->Input("prm").ParamType(REQUIRED).DataType({ge::DT_INT32})
            .Format({ge::FORMAT_ND}).UnknownShapeFormat({ge::FORMAT_ND});
        this->Output("o0").ParamType(REQUIRED).DataType({ge::DT_INT64})
            .Format({ge::FORMAT_ND}).UnknownShapeFormat({ge::FORMAT_ND});
        this->Output("o1").ParamType(REQUIRED).DataType({ge::DT_INT32})
            .Format({ge::FORMAT_ND}).UnknownShapeFormat({ge::FORMAT_ND});
        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
        this->AICore().SetTiling(optiling::TilingFunc);
        this->AICore().AddConfig("ascend910b");
    }
};
OP_ADD(RadiusCost);
}  // namespace ops
EOF

echo
echo "===== 5. build ====="
cd $P
bash $P/build.sh > $B/build.log 2>&1
echo "build rc=$?  (log $(wc -l < $B/build.log) lines)"
grep -n -iE ' error|Error [0-9]|fatal|undefined' $B/build.log | head -20
ls -la $P/build_out/*.run $P/build_out/op_host/*.so 2>/dev/null | head

echo
echo "===== 6. install ====="
INS=$B/install
mkdir -p $INS
bash $P/build_out/custom_opp_openEuler_aarch64.run --quiet --nox11 --install-path=$INS > $B/inst.log 2>&1
echo "install rc=$?"
I=$INS/vendors/customize
ls $I/op_api/include/ 2>/dev/null
grep -n "GetWorkspaceSize" $I/op_api/include/aclnn_radius_cost.h 2>/dev/null | head -3

echo
echo "===== 7. data + oracle (numpy) ====="
python3 - "$H" <<'PY'
import sys, numpy as np
H = sys.argv[1]
m, K, n, D = 190, 64, 131071, 2
RV = [0.002, 0.004, 0.006, 0.009, 0.012, 0.02, 0.03, 0.05]
rng = np.random.default_rng(20261120)
x = rng.random((n, D)).astype(np.float32)
q = rng.random((m, D)).astype(np.float32)
x.astype(np.float32).tofile(H + "/x.bin")
q.astype(np.float32).tofile(H + "/q.bin")
open(H + "/meta.txt", "w").write("%d %d %d %d\n" % (m, K, n, len(RV)))
for i, r in enumerate(RV):
    r2 = np.float32(np.float32(r) * np.float32(r))
    d2 = np.empty((m, K), np.int64)
    ref = np.full((m, K), -1, np.int64)
    hits = 0; bands = 0; bandsum = 0
    for t in range(m):
        dx = (q[t, 0] - x[:, 0]).astype(np.float32)
        dy = (q[t, 1] - x[:, 1]).astype(np.float32)
        dd = ((dx * dx).astype(np.float32) + (dy * dy).astype(np.float32)).astype(np.float32)
        idx = np.nonzero(dd <= r2)[0]
        idx = idx[idx != t][:K]
        ref[t, :len(idx)] = idx
        hits += len(idx)
        b = int(np.count_nonzero(np.abs(dy) <= np.float32(r)))
        bands += 1; bandsum += b
    ref.astype(np.int64).tofile(H + ("/ref_%d.bin" % i))
    print("  ridx=%d r=%.3f  hits/query=%.1f  band/block=%.1f (%.2f%%)" %
          (i, r, hits / m, bandsum / m / (n / 2048.0), 100.0 * bandsum / m / n))
PY

echo
echo "===== 8. driver ====="
cat > $H/driver.cpp <<'EOF'
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <vector>
#include <algorithm>
#include <chrono>
#include "acl/acl.h"
#if __has_include("aclnn/acl_meta.h")
#include "aclnn/acl_meta.h"
#elif __has_include("aclnn/aclnn_base.h")
#include "aclnn/aclnn_base.h"
#else
#include "aclnn_util.h"
#endif
#include "aclnn_radius_cost.h"
#include <string>

#define CK(expr) do { int _r = (int)(expr); if (_r != 0) { \
    printf("FAIL %s -> %d  msg=%s\n", #expr, _r, aclGetRecentErrMsg()); return 2; } } while (0)

template <typename T>
static void rd(const char* p, std::vector<T>& v, size_t c)
{
    v.resize(c);
    FILE* f = fopen(p, "rb");
    if (!f) { printf("cannot open %s\n", p); exit(2); }
    size_t g = fread(v.data(), sizeof(T), c, f);
    fclose(f);
    if (g != c) { printf("short read %s %zu/%zu\n", p, g, c); exit(2); }
}
static double med(std::vector<double>& v)
{ std::sort(v.begin(), v.end()); return v[v.size() / 2]; }

int main(int argc, char** argv)
{
    const char* dir = (argc > 1) ? argv[1] : ".";
    const int REPS = (argc > 2) ? atoi(argv[2]) : 21;
    const int WARM = 3;
    char p[2048];
    int m = 0, K = 0, n = 0, nR = 0;
    snprintf(p, sizeof(p), "%s/meta.txt", dir);
    FILE* mf = fopen(p, "r");
    if (!mf) { printf("no meta\n"); return 2; }
    if (fscanf(mf, "%d %d %d %d", &m, &K, &n, &nR) != 4) { return 2; }
    fclose(mf);
    printf("PROBE m=%d K=%d n=%d nR=%d\n", m, K, n, nR);

    std::vector<float> hx, hq;
    rd((std::string(dir) + "/x.bin").c_str(), hx, (size_t)n * 2);
    rd((std::string(dir) + "/q.bin").c_str(), hq, (size_t)m * 2);

    CK(aclInit(nullptr));
    {
        int ok = -1;
        const int cand[8] = {0, 1, 2, 3, 4, 5, 6, 7};
        for (int i = 0; i < 8 && ok < 0; ++i) { if (aclrtSetDevice(cand[i]) == 0) { ok = cand[i]; } }
        if (ok < 0) { printf("no usable device\n"); return 3; }
        printf("DEVICE=%d\n", ok);
    }
    aclrtStream stream = nullptr;
    CK(aclrtCreateStream(&stream));
    void *dx = nullptr, *dq = nullptr, *dp = nullptr, *do0 = nullptr, *do1 = nullptr;
    CK(aclrtMalloc(&dx, (size_t)n * 8, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dq, (size_t)m * 8, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&dp, 4096, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&do0, (size_t)m * K * 8, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMalloc(&do1, (size_t)m * K * 4, ACL_MEM_MALLOC_HUGE_FIRST));
    CK(aclrtMemcpy(dx, (size_t)n * 8, hx.data(), (size_t)n * 8, ACL_MEMCPY_HOST_TO_DEVICE));
    CK(aclrtMemcpy(dq, (size_t)m * 8, hq.data(), (size_t)m * 8, ACL_MEMCPY_HOST_TO_DEVICE));

    int64_t xd[1] = {(int64_t)n * 2};
    int64_t qd[1] = {(int64_t)m * 2};
    int64_t od[2] = {(int64_t)m, (int64_t)K};
    int64_t os[2] = {(int64_t)K, 1};
    aclTensor* tx = aclCreateTensor(xd, 1, ACL_FLOAT, nullptr, 0, ACL_FORMAT_ND, xd, 1, dx);
    aclTensor* tq = aclCreateTensor(qd, 1, ACL_FLOAT, nullptr, 0, ACL_FORMAT_ND, qd, 1, dq);
    aclTensor* to0 = aclCreateTensor(od, 2, ACL_INT64, os, 0, ACL_FORMAT_ND, od, 2, do0);
    aclTensor* to1 = aclCreateTensor(od, 2, ACL_INT32, os, 0, ACL_FORMAT_ND, od, 2, do1);

    printf("%-5s %-5s %-6s %10s %10s %8s  %s\n", "ridx", "r", "mode", "median_us", "min_us", "verify", "note");
    std::vector<int64_t> got0((size_t)m * K), ref0;
    std::vector<int32_t> got1((size_t)m * K);

    for (int ri = 0; ri < nR; ++ri) {
        const int MODES[3] = {0, 20, 22};
        for (int mi = 0; mi < 3; ++mi) {
        const int mode = MODES[mi];
        if (mode >= 20 && ri > 0) { continue; }   // 宽度扫描只在 r=0.002/0.004（无查询顶满 ⇒ 无早退，各臂处理同样多块）
            int64_t prmd[2] = {ri + 1, mode + 1};
            int64_t prms[2] = {2, 1};
            CK(aclrtMemcpy(dp, 16, prmd, 16, ACL_MEMCPY_HOST_TO_DEVICE));
            aclTensor* tp = aclCreateTensor(prmd, 2, ACL_INT32, nullptr, 0, ACL_FORMAT_ND, prmd, 2, dp);
            uint64_t ws = 0;
            aclOpExecutor* ex = nullptr;
            int rc = (int)aclnnRadiusCostGetWorkspaceSize(tx, tq, tp, to0, to1, &ws, &ex);
            if (rc != 0) { printf("  ridx=%d mode=%d GetWorkspaceSize rc=%d msg=%s\n", ri, mode, rc, aclGetRecentErrMsg()); return 4; }
            void* wsm = nullptr;
            if (ws > 0) { CK(aclrtMalloc(&wsm, ws, ACL_MEM_MALLOC_HUGE_FIRST)); }
            CK(aclSetAclOpExecutorRepeatable(ex));

            int rc2 = (int)aclnnRadiusCost(wsm, ws, ex, stream);
            int rc3 = (int)aclrtSynchronizeStream(stream);
            if (rc2 != 0 || rc3 != 0) {
                printf("%-5d %-5s %-6d %10s %10s  %s  rc=%d/%d %s\n", ri, "-", mode,
                       "CRASH", "CRASH", "RE", rc2, rc3, aclGetRecentErrMsg());
                return 5;
            }
            const char* ver = "-";
            if (mode == 20 || mode == 22) {
                CK(aclrtMemcpy(got0.data(), (size_t)m * K * 8, do0, (size_t)m * K * 8, ACL_MEMCPY_DEVICE_TO_HOST));
                const int bs = (mode == 22) ? 2100 : 0;
                const long SL[12] = {0, 1, 2, 7, 8, 9, 15, 16, 31, 32, 255, 256};
                std::vector<int64_t> raw;
                for (int t = 0; t < 12; ++t) { raw.push_back(got0[(size_t)(bs + SL[t])]); }
                // 去重 + 位置反查：值 v 应在槽 256*(v%8) + v/8
                std::vector<char> seen(4096, 0);
                long distinct = 0, inrange = 0, posok = 0;
                for (long sl2 = 0; sl2 < 2048; ++sl2) {
                    const int64_t v = got0[(size_t)(bs + sl2)];
                    if (v >= 0 && v < 4096 && !seen[(size_t)v]) { seen[(size_t)v] = 1; ++distinct; }
                    if (v >= 0 && v < 2048) {
                        ++inrange;
                        if ((256 * (v % 8) + v / 8) == sl2) { ++posok; }
                    }
                }
                long posof[4] = {-1, -1, -1, -1};
                for (long sl2 = 0; sl2 < 2048; ++sl2) {
                    const int64_t v = got0[(size_t)(bs + sl2)];
                    if (v >= 0 && v < 4) { posof[v] = sl2; }
                }
                printf("%-5d %-5s %-6d %10s %10s  LAYOUT  distinct=%ld inrange=%ld posok=%ld p0=%ld p1=%ld p2=%ld p3=%ld\n",
                       ri, "-", mode, "-", "-", distinct, inrange, posok, posof[0], posof[1], posof[2], posof[3]);
                printf("      raw[s=0,1,2,7,8,9,15,16,31,32,255,256] = %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld\n",
                       (long long)raw[0], (long long)raw[1], (long long)raw[2], (long long)raw[3],
                       (long long)raw[4], (long long)raw[5], (long long)raw[6], (long long)raw[7],
                       (long long)raw[8], (long long)raw[9], (long long)raw[10], (long long)raw[11]);
                printf("      mask0 popcnt: 2048lane=%lld  64lane=%lld  (期望 256 / 8)\n",
                       (long long)got0[2100], (long long)got0[2101]);
                printf("      覆盖律 calCount=64/256/1024/2048 -> %lld %lld %lld %lld  (期望 8 32 128 256)\n",
                       (long long)got0[2110], (long long)got0[2111],
                       (long long)got0[2112], (long long)got0[2113]);
                printf("      al=%lld nvu=%lld\n", (long long)got0[2130], (long long)got0[2131]);
                printf("      md: sum=%lld c0=%lld c1=%lld c7=%lld  md[64]=%lld md[1999]=%lld  (期望 7168 256 256 256 0 7)\n",
                       (long long)got0[2120], (long long)got0[2121], (long long)got0[2122],
                       (long long)got0[2123], (long long)got0[2124], (long long)got0[2125]);
                printf("      [容量 2048 后] pref 应约为 0 256 512 1024 1280 1536 1792 2048\n");
                printf("      pref[0..8] = %lld %lld %lld %lld %lld %lld %lld %lld %lld\n",
                       (long long)got0[(size_t)(bs + 2048)], (long long)got0[(size_t)(bs + 2049)],
                       (long long)got0[(size_t)(bs + 2050)], (long long)got0[(size_t)(bs + 2051)],
                       (long long)got0[(size_t)(bs + 2052)], (long long)got0[(size_t)(bs + 2053)],
                       (long long)got0[(size_t)(bs + 2054)], (long long)got0[(size_t)(bs + 2055)],
                       (long long)got0[(size_t)(bs + 2056)]);
                ver = "LAYOUT";
            }
            if (mode == 0 || mode == 3 || mode == 5) {
                CK(aclrtMemcpy(got0.data(), (size_t)m * K * 8, do0, (size_t)m * K * 8, ACL_MEMCPY_DEVICE_TO_HOST));
                CK(aclrtMemcpy(got1.data(), (size_t)m * K * 4, do1, (size_t)m * K * 4, ACL_MEMCPY_DEVICE_TO_HOST));
                char nm[512];
                snprintf(nm, sizeof(nm), "%s/ref_%d.bin", dir, ri);
                rd(nm, ref0, (size_t)m * K);
                long bad = 0, firstbad = -1;
                for (size_t i = 0; i < got0.size(); ++i) {
                    if (got0[i] != ref0[i] || (long long)got1[i] != ref0[i]) {
                        if (firstbad < 0) { firstbad = (long)i; }
                        ++bad;
                    }
                }
                if (bad == 0) { ver = "BITEXACT"; }
                else {
                    printf("%-5d %-5s %-6d %10s %10s  %s  bad=%ld first@%ld got=%lld/%d ref=%lld\n",
                           ri, "-", mode, "-", "-", "MISMATCH", bad, firstbad,
                           (long long)got0[(size_t)firstbad], (int)got1[(size_t)firstbad],
                           (long long)ref0[(size_t)firstbad]);
                    ver = "MISMATCH";
                }
                if (ri == 1 && mode == 0) {
                    printf("  slots got0/got1/ref0:");
                    for (int s = 0; s < 6; ++s) {
                        printf(" %lld|%d|%lld", (long long)got0[(size_t)s], (int)got1[(size_t)s],
                               (long long)ref0[(size_t)s]);
                    }
                    printf("\n");
                }
            }
            std::vector<double> ts;
            aclrtEvent e0 = nullptr, e1 = nullptr;
            CK(aclrtCreateEvent(&e0)); CK(aclrtCreateEvent(&e1));
            for (int it = 0; it < WARM + REPS; ++it) {
                CK(aclrtSynchronizeStream(stream));
                CK(aclrtRecordEvent(e0, stream));
                CK(aclnnRadiusCost(wsm, ws, ex, stream));
                CK(aclrtRecordEvent(e1, stream));
                CK(aclrtSynchronizeStream(stream));
                float ms = 0.0f;
                CK(aclrtEventElapsedTime(&ms, e0, e1));
                if (it >= WARM) { ts.push_back((double)ms * 1000.0); }
            }
            printf("%-5d %-5s %-6d %10.3f %10.3f  %s\n", ri, "-", mode, med(ts),
                   *std::min_element(ts.begin(), ts.end()), ver);
            aclrtDestroyEvent(e0); aclrtDestroyEvent(e1);
            aclDestroyTensor(tp);
            if (wsm) { aclrtFree(wsm); }
            aclDestroyAclOpExecutor(ex);
        }
        fflush(stdout);
    }
    printf("----- done -----\n");
    return 0;
}
EOF
g++ -O2 -std=c++17 $H/driver.cpp -o $H/driver -I$AH/include -I$I/op_api/include \
    -L$I/op_api/lib -L$AH/lib64 -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -20
echo "g++ done: $(stat -c %s $H/driver 2>/dev/null || echo NONE) B"

echo
echo "===== 9. RUN ====="
LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
    $H/driver $H 21 2>&1 | tail -60
echo "----- driver rc=$? -----"
