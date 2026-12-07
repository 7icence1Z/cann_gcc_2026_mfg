# -*- coding: utf-8 -*-
"""v2267-c4-soa 补丁器：在 v2265-c5-postS-ign 的整目录副本上做 6 处定点插入/替换。

每一步都用「唯一锚点 + count==1 断言」，改完必须逐段回读校验（--check 只查不写）。
所有写入都走 newline='\\n'（Windows 上 Path.write_text 会产出 CRLF ⇒ pre_submit A6 拦包）。
"""
import io
import os
import sys

PKG = os.path.join('ops', 'radius', 'v2267-c4-soa')
KER = os.path.join(PKG, 'op_kernel', 'radius.cpp')

# ---------------------------------------------------------------- A1 选址常量
A1_ANCHOR = """    static constexpr int ubEndR = (DD == 2) ? (oRM + rampL * 4) : ubEnd;   // 188928 + 2048 = 190976
"""
A1_ADD = """    static constexpr int ubEndR = (DD == 2) ? (oRM + rampL * 4) : ubEnd;   // 188928 + 2048 = 190976
    // ===== [v2267 · C4SOA] 三张**字节**坡道（只给 `RadiusGlobalCSR<2,false,·>` 的 c4 快路用）=====
    //   `Gather(dst, src, idx, base, cnt)` 的 idx 装的是**字节偏移**（全仓 15 处调用点一致：
    //   `off8[i] = 8i` 取 float 对的第二分量、`base = 0u/4u/8u = 分量号 × 4`），所以三张表都必须 ×4。
    //   落点全部落在 DD==2 的生命周期死区，**UB 峰值零增长**（ubEnd 仍 188928）：
    //     `pramp`/`qramp` ⇒ `[oPZ, oPJ)` = `ppz` 面（DD==2 全程死区：`cidA..cidE` 只在阶段 2/4 写，
    //        `RadiusSortPoolG`/`RadiusCsrCidPlanesF` 的 `pz` 腿都是 `DD == 3`，阶段 6 在格循环之后）
    //     `pcast` ⇒ `[oRM, oRM + 2048)` = fp16 档 `rmp` 尾（`f16s = F16P && !kW && !haloG` 在 !FP16 实例里编译期假）
    static constexpr int oRA = oPZ;              // pramp: 2048 x int32 = [78848, 87040)
    static constexpr int oQA = oPZ + 2048 * 4;   // qramp: 2048 x int32 = [87040, 95232) = oPJ
    static constexpr int oCA = oRM;              // pcast:  512 x int32 = [188928, 190976) = ubEndR
"""

# ---------------------------------------------------------------- A2 张量声明
A2_ANCHOR = """    LocalTensor<int32_t>  rmp {TPosition::VECCALC, oRM, rampL};            // [v2221] 解交错坡道
"""
A2_ADD = """    LocalTensor<int32_t>  rmp {TPosition::VECCALC, oRM, rampL};            // [v2221] 解交错坡道
    // ===== [v2267 · C4SOA] 三张字节坡道（只在 `DD == 2 && !FP16` 实例里被使用）=====
    LocalTensor<int32_t>  pramp{TPosition::VECCALC, oRA, 2048};   // pramp[j] = (j & 255) * 4
    LocalTensor<int32_t>  qramp{TPosition::VECCALC, oQA, 2048};   // qramp[j] = (j >> 8) * 4
    LocalTensor<int32_t>  pcast{TPosition::VECCALC, oCA, 512};    // pcast[j] = ((j>>6)*256 + (j&63)) * 4
"""

# ---------------------------------------------------------------- A3 静态断言
A3_ANCHOR = """static_assert(RadiusCsrUB<2>::ubEndR <= 192512, "v2221 ramp tail inside the 188 KB self-imposed line");
"""
A3_ADD = """static_assert(RadiusCsrUB<2>::ubEndR <= 192512, "v2221 ramp tail inside the 188 KB self-imposed line");
// ===== [v2267 · C4SOA] 三张坡道必须**恰好**嵌进 DD==2 的死区（等号是刻意的：pramp+qramp 拼满 [oPZ, oPJ)）=====
static_assert(RadiusCsrUB<2>::oQA == RadiusCsrUB<2>::oPZ + 2048 * 4, "v2267 DD==2 pramp/qramp are back to back");
static_assert(RadiusCsrUB<2>::oQA + 2048 * 4 == RadiusCsrUB<2>::oPJ, "v2267 DD==2 ramps end exactly at oPJ");
static_assert(RadiusCsrUB<2>::oCA == RadiusCsrUB<2>::oRM, "v2267 DD==2 pcast starts at the ramp tail");
static_assert(RadiusCsrUB<2>::oCA + 512 * 4 == RadiusCsrUB<2>::ubEndR, "v2267 DD==2 pcast ends exactly at ubEndR");
static_assert(RadiusCsrUB<2>::oRA >= RadiusCsrUB<2>::oPX + 8 * 1024 * 4, "v2267 DD==2 pramp clear of the hblk alias");
"""

# ---------------------------------------------------------------- A4 三张表的建法
A4_ANCHOR = """    if (f16s) {
        for (int32_t j = 0; j < 8; ++j) { u.rmp.SetValue((uint32_t)j, (int32_t)(j * 8)); }
"""
A4_ANCHOR_ASCII = A4_ANCHOR
A4_ADD = """
    // ===== [v2267 · C4SOA] 三张字节坡道：每核只建一次（与 `sramp`/`off8`/`rmp` 同一条纪律）=====
    //   全部用「8 个 `SetValue` + 倍长 `Adds`」建：`Adds<int32_t>` 是**判题机证实活着**的原语
    //   （`v719-tabdouble` 8/8 Pass，`Adds(ixi[L], ixi[0], (int32_t)(L*st), m8)` 每格真执行），
    //   而整型乘法/整型坡道生成/`int`↔`float` 造表各自判负（v365/v370/v371/v640，`AGENTS.md` §0.5 ①）
    //   ⇒ 形态只许是「`SetValue` + 倍长 `Adds<int32_t>`」。
    //   建表价 ≈ 30 条 op / 核 / 次调用（≈ 0.3 % of c4 的每核机身），摊销后可忽略。
    if ((DD == 2) && (!FP16)) {
        //   pramp[j] = (j & 255) * 4：倍长时加数必须取 `(sp & 255) * 4` 而不是 `sp * 4`
        //   （sp >= 256 后 `sp & 255 == 0` ⇒ 加 0 ⇒ 前缀 `[0, sp)` 的 256 周期自然接上）。
        for (int32_t j = 0; j < 8; ++j) {
            u.pramp.SetValue((uint32_t)j, (int32_t)((j & 255) * 4));
            u.pcast.SetValue((uint32_t)j, (int32_t)((j & 63) * 4));
        }
        PipeBarrier<PIPE_ALL>();                       // S 写坡道 -> V 倍长 `Adds`
        for (int32_t sp = 8; sp < 2048; sp <<= 1) {
            Adds(u.pramp[(uint32_t)sp], u.pramp[0], (int32_t)((sp & 255) * 4), (uint32_t)sp);
            PipeBarrier<PIPE_V>();                     // 相邻 UB 读写（纪律 0）
        }
        for (int32_t sp = 8; sp < 64; sp <<= 1) {
            Adds(u.pcast[(uint32_t)sp], u.pcast[0], (int32_t)(sp * 4), (uint32_t)sp);
            PipeBarrier<PIPE_V>();
        }
        //   pcast 的 8 个 64-lane 块：块 b 的基址是 `b * 256`（lane），不是 `b * 64`
        for (int32_t b = 1; b < 8; ++b) {
            Adds(u.pcast[(uint32_t)(b * 64)], u.pcast[0], (int32_t)(b * 256 * 4), 64u);
            PipeBarrier<PIPE_V>();
        }
        //   qramp[j] = (j >> 8) * 4：8 段、每段 256 lane、段 b 的值恒为 b*4（不做倍长，直接分段填）
        Duplicate(u.qramp, (int32_t)0, 256u);
        PipeBarrier<PIPE_V>();
        for (int32_t b = 1; b < 8; ++b) {
            Adds(u.qramp[(uint32_t)(b * 256)], u.qramp[0], (int32_t)(b * 4), 256u);
            PipeBarrier<PIPE_V>();
        }
        PipeBarrier<PIPE_ALL>();                       // V 写坡道 -> 阶段 5 的 `Gather` 读
    }
    if (f16s) {
        for (int32_t j = 0; j < 8; ++j) { u.rmp.SetValue((uint32_t)j, (int32_t)(j * 8)); }
"""

# ---------------------------------------------------------------- A5 快路门 + 池面 SoA 复制
A5_ANCHOR = """            if (spOK && (!useHalo) && (!postS)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }   // [v2045] 任意长度整池排好
"""
A5_ADD = """            if (spOK && (!useHalo) && (!postS)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }   // [v2045] 任意长度整池排好
            // ===== [v2267 · C4SOA] c4 快路门 + 池面 SoA 复制（每格一次）=====
            //   必要条件逐条都要，任一不满足 ⇒ 原样掉进下面的旧路（**旧路一条语句都没动**，零回归）：
            //     DD == 2      模板参数（DD==3 的选址/死区前提完全不同）
            //     !FP16        fp16 池走 `u.row32` 的 half 视图 + `RadiusCsrPoolLoadH`，`as` 也不同
            //     spOK         整池已排 ⇒ `ppj[0,real)` 是 j **严格升序**、`ppx/ppy` 已按 j 重排
            //     !useHalo     halo 档池面沿 hstart 走、且 `spOK` 被写成常量 true（未排序）
            //     !postS       postS 跳过 `RadiusSortPoolG` ⇒ 上面两条前提不成立
            //     al <= 256    槽宽固定 256 lane ⇒ 8 条查询恰好铺满 wcap/2
            //     a.k == 64    kk8 == kk == 64 ⇒ 压实后 8 x 64 行、`DataCopyPad` 长度 kk8*8 = kk*8
            //     qn >= 8      至少一整批（qn < 8 的格收益为 0，不该付池面复制的固定价）
            //     !kW          只有 `gO1` 直写这一条腿（kW 走 `gST` staging 行）
            const bool soaBase0 = (DD == 2) && (!FP16) && spOK && (!useHalo)
                                 && (al <= 256u) && (a.k == 64) && (qn >= 8) && (!kW);
            //   坡道自检（6 次 UB 标量读 ≈ 45 cycle/格 ≈ 0.4 %）：坡道活在 `[oPZ, oPJ)`/`[oRM, ubEndR)`
            //   这两个 DD==2 死区里，靠**阅读**保证不被踩；万一某条未审计的写把它们改了，
            //   本格直接退回旧路（旧路永远正确）而不是把 1e30 当字节偏移越界。
            bool soaBase = soaBase0;
            if (soaBase0) {
                soaBase = (u.pramp.GetValue(0u) == 0) && (u.pramp.GetValue(2047u) == 1020)
                       && (u.qramp.GetValue(0u) == 0) && (u.qramp.GetValue(2047u) == 28)
                       && (u.pcast.GetValue(0u) == 0) && (u.pcast.GetValue(511u) == 7420);
            }
            const bool soaOK = soaBase && (!postS);
#ifdef RADIUS_PROBE
            if (soaOK) { RadiusProbeHook(70, 1); }                                  // 快路命中格
            else if (soaBase) { RadiusProbeHook(71, 1); }                           // 只被 postS 抢走
            else if ((DD == 2) && (!FP16) && spOK && (!useHalo) && (a.k == 64) && (qn >= 8)) {
                RadiusProbeHook(72, 1);                                             // 池长 > 256 或 kW
            }
#endif
            if (soaOK) {
                //   池面 = `u.ppx/ppy[0, al)`（已按 j 升序）⇒ 复制成 8 x 256 lane 的 SoA：
                //   `pramp[j] = (j & 255) * 4` ⇒ `dst[j] = src[j & 255]` ⇒ 8 份完全相同的池面。
                //   `[real, al)` 是 `POISON`(1e30)、`[al, 256)` 是上一格残留（可能是 NaN）：
                //   两者算出的距离恒 `> r2`（`NaN <= r2` 按 IEEE 恒假）⇒ 掩码位恒 0 ⇒ 不进压实，
                //   所以**不需要**给 `ppx/ppy` 额外投毒，也不会污染 `[0, al)` 里的任何一条 lane。
                Gather(u.spA, u.ppx, u.pramp.template ReinterpretCast<uint32_t>(), 0u, 2048u);
                PipeBarrier<PIPE_V>();
                Gather(u.spB, u.ppy, u.pramp.template ReinterpretCast<uint32_t>(), 0u, 2048u);
                PipeBarrier<PIPE_V>();
            }
"""

# ---------------------------------------------------------------- A6 SoA 批体（替换 while 循环为互斥两支）
A6_ANCHOR = """                LocalTensor<float> dB = u.dd;
                LocalTensor<float> tB = u.tmp;
                int32_t q = 0;
"""
A6_ADD = """                LocalTensor<float> dB = u.dd;
                LocalTensor<float> tB = u.tmp;
                if (soaOK) {
                    // ===== [v2267 · C4SOA] c4 快路：8 条查询 x 256 lane 的 SoA 距离 + 整批压实 =====
                    //   旧路每条查询的固定价：2 x `Adds`(al) + 1 x `Mul`(al) + 1 次 V->S（`GatherMask` 计数）
                    //   + 1 次 `Cast` + 1 次 `DataCopyPad`；`as = al` 时 `TbB = wcap/al` 条一批，
                    //   `w = nb*as` 与查询数成线性 ⇒ 算术与 V->S 都是"每查询一次"。
                    //   新路把 8 条查询钉死在 256-lane 槽里（`w = 8*256 = 2048` 恒定），
                    //   ⇒ 算术/掩码/压实/`Cast` 全是**每批一次**，DMA 仍是每条一次（`out1` 是逐行落盘）。
                    LocalTensor<float> pxT = u.spA;                       // 池面 8 槽（`RadiusSortPoolG` 之后 spA/spB 已空）
                    LocalTensor<float> pyT = u.spB;
                    LocalTensor<float> qxT = u.dd[(uint32_t)2048];        // 查询广播落 `dd`/`tmp` 的**上半段**
                    LocalTensor<float> qyT = u.tmp[(uint32_t)2048];       //   （下半段 `[0,w)` 才是本轮工作区）
                    LocalTensor<int32_t> ddI = u.dd.template ReinterpretCast<int32_t>();
                    LocalTensor<int32_t> tmpI = u.tmp.template ReinterpretCast<int32_t>();
                    const uint32_t qw = RadiusCsrUB<DD>::qblk;
                    for (int32_t q = 0; q < qm; q += 8) {
                        int32_t nb = qm - q;
                        if (nb > 8) { nb = 8; }
                        const uint32_t w = (uint32_t)(nb * 256);
                        // ① 查询面广播：`u.qcb[q .. q+nb)` 的 nb 行 -> nb x 256 lane
                        //    `qramp[j] = (j >> 8) * 4` ⇒ `dst[j] = src[j >> 8]`（槽 t 整槽都是第 t 条查询的值）
                        Gather(qxT, u.qcb[(uint32_t)q], u.qramp.template ReinterpretCast<uint32_t>(), 0u, w);
                        PipeBarrier<PIPE_V>();
                        Gather(qyT, u.qcb[(uint32_t)(qw + (uint32_t)q)],
                               u.qramp.template ReinterpretCast<uint32_t>(), 0u, w);
                        PipeBarrier<PIPE_V>();
                        // ② d^2 = (px-qx)^2 + (py-qy)^2（**逐 op 一次舍入，不用 FMA**：
                        //    FMA 会把 (a-b)^2 融成单次舍入 ⇒ 末位不同 ⇒ 1e-3 判据必翻）
                        Sub(u.tmp, pxT, qxT, w);
                        PipeBarrier<PIPE_V>();
                        Mul(u.tmp, u.tmp, u.tmp, w);
                        PipeBarrier<PIPE_V>();
                        Sub(u.dd, pyT, qyT, w);
                        PipeBarrier<PIPE_V>();
                        Mul(u.dd, u.dd, u.dd, w);
                        PipeBarrier<PIPE_V>();
                        Add(u.dd, u.dd, u.tmp, w);
                        PipeBarrier<PIPE_V>();
                        // ③ `ignore_same_index`：逐字移植旧路的「标量二分屏蔽 / 6-op 向量链」，
                        //    只把槽宽 `as` 换成 256。二分的前提（`ppj[0,real)` 升序）由 `!postS` 门保证。
                        if (a.ignSame) {
                            if (a.r2 < 1.0e29f) {
                                int32_t pLane[8];
                                for (int32_t ts = 0; ts < nb; ++ts) {
                                    const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));
                                    const float qf = (float)qi2;
                                    int32_t lo = 0, hi = real - 1, hit = -1;
                                    while (lo <= hi) {
                                        const int32_t mid = (lo + hi) >> 1;
                                        const float pv = u.ppj.GetValue((uint32_t)mid);
                                        if (pv == qf) { hit = mid; break; }
                                        if (pv < qf) { lo = mid + 1; } else { hi = mid - 1; }
                                    }
                                    pLane[ts] = hit;
                                }
                                SetFlag<HardEvent::V_S>(0);   // 距离链写 dB 结束 -> 标量写单 lane
                                WaitFlag<HardEvent::V_S>(0);
                                for (int32_t ts = 0; ts < nb; ++ts) {
                                    if (pLane[ts] >= 0) {
                                        u.dd.SetValue((uint32_t)(ts * 256 + pLane[ts]), 3.0e38f);
                                    }
                                }
                                SetFlag<HardEvent::S_V>(0);   // 标量写 dB -> CompareScalar 向量读
                                WaitFlag<HardEvent::S_V>(0);
                            } else {
                                //   6-op 向量屏蔽链（不依赖任何顺序）：t = (ppj-qi)^2 ⇒ [t==0 ? +1e30 : 0]
                                for (int32_t ts = 0; ts < nb; ++ts) {
                                    const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));
                                    Adds(u.tmp[(uint32_t)(ts * 256)], u.ppj, -(float)(int32_t)qi2, 256u);
                                }
                                PipeBarrier<PIPE_V>();
                                Mul(u.tmp, u.tmp, u.tmp, w);
                                PipeBarrier<PIPE_V>();
                                Mins(u.tmp, u.tmp, 1.0f, w);
                                PipeBarrier<PIPE_V>();
                                Adds(u.tmp, u.tmp, -1.0f, w);
                                PipeBarrier<PIPE_V>();
                                Muls(u.tmp, u.tmp, -1.0e30f, w);
                                PipeBarrier<PIPE_V>();
                                Add(u.dd, u.dd, u.tmp, w);
                                PipeBarrier<PIPE_V>();
                            }
                        }
                        // ④ 掩码 + 整批压实：`Duplicate` 的 -1 必须是 **float** -1.0f
                        //    （`Cast(float->int32)` 数值转换；若填 int32 的 0xFFFFFFFF，浮点视图是 NaN ⇒ 转换出垃圾）
                        CompareScalar(u.msk, u.dd, a.r2, CMPMODE::LE, w);
                        PipeBarrier<PIPE_V>();
                        Duplicate(u.dd, -1.0f, w);
                        PipeBarrier<PIPE_V>();
                        LocalTensor<uint32_t> mskU = u.msk.template ReinterpretCast<uint32_t>();
                        uint64_t nhv[8];
                        for (int32_t tq = 0; tq < nb; ++tq) {
                            GatherMask(ddI[(uint32_t)(tq * 256)], u.ppj.template ReinterpretCast<int32_t>(),
                                       mskU[(uint32_t)(tq * 8)], true, al, {1, 1, 0, 0}, nhv[tq]);
                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
                        }
                        PipeBarrier<PIPE_ALL>();          // 整个批**一次** V->S：`nhv[]` 全部可见
                        // ⑤ 压实成 8 x 64 行：`Cast` 一次（-1.0f -> -1 由数值转换保证），
                        //    `Gather(pcast)` 一次把 `[t*256 + s]` 搬到 `[t*64 + s]`，
                        //    再 `Cast(int64 <- int32)` 一次（`v809-mk64` 8/8 Pass 证实可用）。
                        Cast(tmpI, u.dd, RoundMode::CAST_NONE, w);
                        PipeBarrier<PIPE_V>();
                        Gather(u.row32, tmpI, u.pcast.template ReinterpretCast<uint32_t>(), 0u,
                               (uint32_t)(nb * 64));
                        PipeBarrier<PIPE_V>();
                        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * 64));
                        PipeBarrier<PIPE_V>();
                        SetFlag<HardEvent::V_MTE3>(0);
                        WaitFlag<HardEvent::V_MTE3>(0);
                        for (int32_t tq = 0; tq < nb; ++tq) {
                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                            const int32_t nhx = (int32_t)nhv[tq];
                            const int32_t cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;
                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;
                            //   `out1` 行 = 64 个 int64（512 B），槽 `[cnt, 64)` 是 -1（压实后天然带出）
                            DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(tq * 64)],
                                        {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                        }
                        SetFlag<HardEvent::MTE3_V>(0);
                        WaitFlag<HardEvent::MTE3_V>(0);
                    }
                } else {
                int32_t q = 0;
"""

A6_TAIL_ANCHOR = """                    q += nb;
                }       // while (q < qm)
"""
A6_TAIL_ADD = """                    q += nb;
                }       // while (q < qm)
                }       // [v2267] !soaOK：旧路（与上面 c4 快路互斥，旧路逐字节未改）
"""

# ---------------------------------------------------------------- A7 池投毒让开坡道死区
A7_ANCHOR = """            Duplicate(u.ppz, POISON, al);
"""
A7_ADD = """            // ===== [v2267 · C4SOA] `u.ppz` 的池投毒只在**有人读 ppz** 的实例里保留 =====
            //   审计（`ppz` 全文件 6 处）：①`RadiusSortPoolG` 的 3 个 z 腿在 `DD == 3` 里；
            //   ②阶段 5 的 `Cast/Gather` 解交错腿在 `f16s` 里；③`RadiusCsrCidPlanesF` 的 `pz` 腿
            //   与 `RadiusCsrPrefixVec` 的 `E` 腿都只被 `DD == 3` 调用（且本文件内这两支无调用点）。
            //   ⇒ 对 `RadiusGlobalCSR<2,false,·>`（c4/c6 的实例）ppz **只被写、从不被读**，
            //   而本包把三张字节坡道放进 `[oPZ, oPJ)` ⇒ 这行投毒会把 `pramp/qramp` 盖成 1e30，
            //   接着 `Gather` 把 1e30 当字节偏移 ⇒ 越界（本地 `0xC0000005`，已实证）。
            //   条件全是编译期/常量布尔 ⇒ 零运行时代价；`<2,false>` 下的语义变化是"少写一块无人读的 UB"。
            if ((DD == 3) || FP16 || f16s) { Duplicate(u.ppz, POISON, al); }
"""


def patch(text, anchor, add, tag):
    n = text.count(anchor)
    if n != 1:
        raise SystemExit('%s: anchor count = %d (expected 1)\n%r' % (tag, n, anchor[:120]))
    return text.replace(anchor, add, 1)


def main():
    write = '--check' not in sys.argv
    raw = io.open(KER, encoding='utf-8', newline='').read()
    if '\r' in raw:
        raise SystemExit('CR in source before patch')
    t = raw
    # A4 的锚点里带箭头字符，用两种写法兜一下（源文件是 U+2192）
    a4 = A4_ANCHOR_ASCII if t.count(A4_ANCHOR_ASCII) == 1 else A4_ANCHOR
    t = patch(t, A1_ANCHOR, A1_ADD, 'A1')
    t = patch(t, A2_ANCHOR, A2_ADD, 'A2')
    t = patch(t, A3_ANCHOR, A3_ADD, 'A3')
    t = patch(t, a4, A4_ADD, 'A4')
    t = patch(t, A5_ANCHOR, A5_ADD, 'A5')
    t = patch(t, A6_ANCHOR, A6_ADD, 'A6')
    t = patch(t, A6_TAIL_ANCHOR, A6_TAIL_ADD, 'A6tail')
    t = patch(t, A7_ANCHOR, A7_ADD, 'A7')
    print('patched: %d B -> %d B (+%d)' % (len(raw.encode('utf-8')), len(t.encode('utf-8')),
                                           len(t.encode('utf-8')) - len(raw.encode('utf-8'))))
    if write:
        with io.open(KER, 'w', encoding='utf-8', newline='\n') as f:
            f.write(t)
        chk = io.open(KER, encoding='utf-8', newline='').read()
        assert chk == t, 'round-trip mismatch'
        assert '\r' not in chk, 'CRLF produced'
        print('written, CR count = 0')
    # NOTES.md 的真源在 build/ 里（整目录重拷会把它冲掉），跑完补丁器顺手覆盖
    nsrc = os.path.join('build', 'v2267_soa', 'NOTES_2267.md')
    if os.path.exists(nsrc):
        txt = io.open(nsrc, encoding='utf-8', newline='').read()
        with io.open(os.path.join(PKG, 'NOTES.md'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(txt)
        print('NOTES.md <- %s (%d B)' % (nsrc, len(txt.encode('utf-8'))))


if __name__ == '__main__':
    main()
