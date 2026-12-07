// ============================================================================
//  cube_proto.cpp  --  v2219  Cube(AIC) + Vector(AIV)  L2 乒乓 Ring  骨架
// ----------------------------------------------------------------------------
//  状态：**【未编译】【未上机】**。本文件不是可提交产物，只做"接口形状"自检。
//        默认整段被 `#ifdef RADIUS_CUBE_PROTO` 关掉，不会进任何构建。
//
//  接口逐字抄本仓真机跑过的那一版（`refs/` 是只读区，不许改）：
//    · refs/others/code/op_kernel/pinv_cube_residual.h:14-60   AIC 服务核 + 命令字协议 + DCCI
//    · refs/others/code/op_kernel/pinv_dsl_window.h:43-67      Mmad / Fixpipe / Nd2Nz 三件套
//    · refs/others/code/op_kernel/tiling_key_linalg_pinv.h:22  ASCENDC_TPL_KERNEL_TYPE_SEL(MIX_AIC_1_2)
//
//  三条铁律（写错了不是慢，是炸）：
//    ① 不用 `KERNEL_TASK_TYPE_DEFAULT` —— 在 Tiling 模板编程下**不生效**（AGENTS §4(a)）。
//       类型只由 `op_kernel/tiling_key_radius.h` 里 `ASCENDC_TPL_KERNEL_TYPE_SEL(...)` 决定，
//       且**只挂在 ms 四格的 key 上**；µs 四格继续 `AIV_ONLY`（否则 v442 实测 +34~37%）。
//    ② `workspace[0]` 恒 0：环与信箱全部住在 `out` 的尾段（`Align512(out_size) - RING_ALL`）。
//    ③ AIV **绝不无条件等 AIC**：每轮 AIV 先写命令 → SetFlag(8) → Wait(10)；
//       AIC 收到 `CMD_STOP` 必须回旗再 `return`（pinv_cube_residual.h:21 同款）。
// ============================================================================
#ifdef RADIUS_CUBE_PROTO

#include "kernel_operator.h"

using namespace AscendC;

namespace radiuscube {

// ---------------------------------------------------------------- 环的几何
// 掩码 = 稠密 (查询 × 点) 对，每对 1 B（Fixpipe 最小落盘宽度 int8，物理地板）。
// 块必须是 128×128：Fixpipe 固定开销 11.4 tick/次 与块大小几乎无关 ⇒
//   4 KB 块 = 359 B/tick/核，16 KB 块 = 1437 B/tick/核（devlab 实测，FIXPIPE.md）。
constexpr int   TQ        = 128;            // 每块覆盖多少条查询
constexpr int   TP        = 128;            // 每块覆盖多少个点
constexpr int   KC        = 8;              // 折项 4 项 → fp32 K 粒度 8（fp16 改 16）
constexpr int   TILE_B    = TQ * TP;        // 16384 B
constexpr int   RING_B    = 2 * TILE_B;     // 32 KB/核（乒乓）
constexpr int   AIC_N     = 20;             // MIX_AIC_1_2 下 blockDim=40 ⇒ 20 AIC
constexpr int   RING_ALL  = RING_B * AIC_N; // 640 KB（占 c4 out 2.5% / c3 out 51%）
constexpr int   MAIL_B    = 64;             // 信箱：写在环首 64 B（对齐 512 不用，64 够）
enum { CMD_IDLE = 0, CMD_GO = 1, CMD_STOP = 2 };

// 环与信箱在 `out`（int64[2,m,k]，16*k B/查询）里的落点。
// 必须 512 B 对齐：环与"仍在生产中的答案槽"绝不能共用一个 L2 cache line。
__aicore__ inline uint64_t RingBase(uint64_t outBytes) {
    return (outBytes > RING_ALL + MAIL_B)
         ? (((outBytes - RING_ALL - MAIL_B) >> 9) << 9)   // Align512 向下
         : 0;                                             // 放不下 ⇒ 本格禁用 cube 路
}

// ---------------------------------------------------------------- AIC：服务核
// 每轮：抄 A={TQ 查询 × K} B={K × TP 点} → Mmad → Fixpipe(int8) 到环槽 → 回旗。
//   A 侧（查询）= [-2qx, -2qy, Sq, 1]（D=2 时 4 项，第 4 项吃 -r² 的那份改放 B）
//   B 侧（点）  = [ x,     y,    1, -r²]   ← -r² 按查询变，所以放 B（B 按查询块装）
//   C[i][j]     = d²(q_i, p_j) - r_i²  ⇒ **只看符号**，故 int8 量化只需单调保号。
__aicore__ inline void CubeService(GM_ADDR out, const RadiusCubeTiling &t) {
    GlobalTensor<int8_t> ring;
    GlobalTensor<float>  qGm, xGm;
    ring.SetGlobalBuffer(reinterpret_cast<__gm__ int8_t *>(out) + RingBase(t.outBytes));
    GlobalTensor<int32_t> mail;
    mail.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t *>(ring.GetPhyAddr() + RING_B));

    TPipe pipe;
    TBuf<TPosition::A1>    a1Buf;   // 查询块（TQ × KC）fp32  → L0A
    TBuf<TPosition::B1>    b1Buf;   // 点块  （KC × TP）fp32  → L0B
    TBuf<TPosition::CO1>   c0Buf;   // C（TQ × TP）fp32 → Fixpipe 源
    pipe.InitBuffer(a1Buf, TQ * KC * 4);
    pipe.InitBuffer(b1Buf, KC * TP * 4);
    pipe.InitBuffer(c0Buf, TQ * TP * 4);

    const uint32_t deq = t.deqScalar;   // 使 |int8|<=2 ⟺ 落在保护带内（见 host 注释）
    for (;;) {
        // ---- 等命令（AIV→AIC 方向 = flag 8），pinv_cube_residual.h:18-19 同款
        CrossCoreWaitFlag<2>(8);
        DataCacheCleanAndInvalid<int32_t, CacheLine::SINGLE_CACHE_LINE,
                                DcciDst::CACHELINE_OUT>(mail);
        const int32_t cmd = mail.GetValue(0);
        if (cmd == CMD_STOP) {                       // 退出协议：先回旗再 return
            PipeBarrier<PIPE_ALL>();
            CrossCoreSetFlag<2, PIPE_FIX>(10);
            return;
        }
        if (cmd != CMD_GO) continue;

        const uint32_t slot = static_cast<uint32_t>(mail.GetValue(1)) & 1u;   // 乒乓槽
        const uint32_t qb   = static_cast<uint32_t>(mail.GetValue(2));        // 查询块起点
        const uint32_t pb   = static_cast<uint32_t>(mail.GetValue(3));        // 点块起点

        // ---- GM → L1（Mmad 的输入必须是 NZ 排布，pinv_dsl_window.h:20 同款）
        {
            Nd2NzParams p;
            p.ndNum = 1; p.nValue = TQ; p.dValue = KC;
            p.srcDValue = t.kPitch; p.srcNdMatrixStride = 0;
            p.dstNzC0Stride = TQ; p.dstNzNStride = 1; p.dstNzMatrixStride = 0;
            DataCopy(a1Buf.Get<float>(), qGm[qb * t.kPitch], p);
        }
        SetFlag<HardEvent::MTE2_MTE1>(0); WaitFlag<HardEvent::MTE2_MTE1>(0);

        // ---- Mmad：fp32 必须显式关 HF32（pinv_dsl_window.h:45；`SetMadType` 在 kernel 侧不存在）
        SetHF32Mode(HF32Mode::DISABLE);
        MmadParams mp;
        mp.m = TQ; mp.n = TP; mp.k = KC;
        mp.cmatrixInitVal = true;                 // 先清零，不累加
        Mmad(c0Buf.Get<float>(), a1Buf.Get<float>(), b1Buf.Get<float>(), mp);
        PipeBarrier<PIPE_M>();

        // ---- L0C → GM（环槽）：Fixpipe 固定 11.4 tick，落盘宽度最小 int8
        FixpipeParamsV220 fp;
        fp.nSize = TP; fp.mSize = TQ;
        fp.srcStride = TQ; fp.dStride /*dstStride*/ = TP;
        fp.ndNum = 1; fp.srcNdStride = 0; fp.dstNdStride = 0;
        fp.quantPre = QuantMode_t::QF322B8_PRE;
        fp.deqScalar = deq;
        fp.reluEn = false;                        // 不要 ReLU：我们要负号（带内）
        Fixpipe<float, int8_t, CFG_ROW_MAJOR>(ring[slot * TILE_B], c0Buf.Get<float>(), fp);
        PipeBarrier<PIPE_FIX>();

        // ---- 回旗（AIC→AIV 方向 = flag 10）
        CrossCoreSetFlag<2, PIPE_FIX>(10);
    }
}

// ---------------------------------------------------------------- AIV：消费端
// 每块：写命令 → 等旗 → 环槽 → UB → 比较 → 压实 → 写答案槽。
// ⚠️ 比较用的是 int8 掩码的**符号**，带内（|m| <= 2）必须回退精确重算 —— 见 test_precision.py：
//    fp32+HF32 关：带外翻判 0 例（1.2e8 样本），带内才是唯一必须复核的薄带。
__aicore__ inline bool ConsumeTile(uint32_t qb, uint32_t pb, uint32_t slot,
                                   LocalTensor<int8_t> maskUb, uint32_t pairs) {
    // 1) 掩码字节 → UB（32 B 对齐；TILE_B = 16384 天然对齐）
    SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0);
    // DataCopy(maskUb, ring[slot * TILE_B], TILE_B);            // TODO: 接入基线 DataCopy
    // 2) 负号 → 位：mask < 0 即 d² >= r²（出局）；用 CompareScalar + 掩码取反
    //    CompareScalar(selUb, maskUb, (int8_t)0, CMPMODE::LT, pairs);  PipeBarrier<PIPE_V>();
    // 3) 压实：GatherMask → rsvdCnt → 逐命中取出 → 按扫描序 append 到本查询的 k 槽
    // 4) 带内复核：|m| <= 2 的位走原精确路径（golden = 先减后乘 fp32）
    return true;
}

}  // namespace radiuscube

// ---------------------------------------------------------------- 入口分发
// 注意：这里**没有** `KERNEL_TASK_TYPE_DEFAULT`。类型来自 tiling_key_radius.h 的
//       `ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIC_1_2)`（只给 ms 四格的 key）。
extern "C" __global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x,
                                             GM_ADDR ptr_y, GM_ADDR out, GM_ADDR tiling) {
    RadiusTilingData td;
    InitTilingData(tiling, &td);
    if (td.useCube == 0) {                     // 非 ms 格 / 环放不下 ⇒ 原 AIV 路，逐字节不变
        KernelRadius(x, y, ptr_x, ptr_y, out, tiling);
        return;
    }
    if ASCEND_IS_AIC {                         // AIC 臂
        radiuscube::CubeService(out, td.cube);
        return;
    }
    if ASCEND_IS_AIV {                         // AIV 臂（blockDim=40 ⇒ 40 个 Vector 核）
        radiuscube::AivHost(x, y, ptr_x, ptr_y, out, td.cube);
        return;
    }
}

#endif  // RADIUS_CUBE_PROTO
