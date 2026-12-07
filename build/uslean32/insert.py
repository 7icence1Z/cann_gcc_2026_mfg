# -*- coding: utf-8 -*-
# v2446-uslean32: 把「从零写的 D=3 lean 臂」插入新包 kernel，并在入口加一个窄分派点。
import hashlib, io, os, sys

PKG = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..',
                   'ops', 'radius', 'v2446-uslean32')
KER = os.path.join(PKG, 'op_kernel', 'radius.cpp')

FUNC = r'''
// ===== [v2446-uslean32] D=3 小 shape 的 lean 机身（**从零写**：无池 / 无排序 / 无 per-query 表）=====
//   依据 build/US_LEAN_REF.md（2026-12-04 17:1x）：
//     ① `data/statements.md` L265-L266 的输入是**交错**的（x0,y0,z0,x1,y1,z1,…）⇒ 向量算术前必须解交错；
//        唯一合法做法是 `Gather` + 常数下标表（DMA 按 4 B 拆交错 = n 个描述符，等于已闭的 12 B 跨步线）。
//     ② 下标表**每核建一次**、所有块所有查询复用；建法 = `Arange` 的同一算法**手写**
//        （8 次 `SetValue` + 倍长 `Adds<int32>`；`Adds<int32>` 是 v719 判题 8/8 证过的唯一 int32 向量算术）。
//        **不用** `Muls<int32>`(v365 RE) / `CreateVecIndex`+`Muls`(v640 RE) / `ArithProgression`(已下架)。
//     ③ 命中提取用 `GatherMask`（源 = ramp 恒等表）⇒ 命中**整段**一次拷进输出行，**无逐命中 GM 存**；
//        空槽由 `Duplicate` 预填 `-1`，`o0` 行用 v2335 同一条 5 条 op 的魔数链（命中→qi，空槽→-1）。
//   first-K = **扫描序**（`GatherMask` 保 lane 升序、`Adds` 只取前 `kk` 个），不按距离排序；
//   空槽 `(-1,-1)`；`out` int64；`ignore_same_index` 按**全局号**剔除（自身 lane 毒化，不是批内偏移）。
//   ⚠️ 32 B 写粒度：命中拷贝按 8 的整数倍走 `Adds`，余数 ≤7 个用标量 `SetValue` 补齐（不跨行）。
constexpr uint32_t UL_CH   = 512u;      // 每块点数（D=3 ⇒ 512*3*4 = 6 KB）
constexpr uint32_t UL_GQ   = 8u;        // 每组查询数（落盘缓冲上限；bn 小时分组跑）
constexpr uint32_t UL_KK   = 64u;       // 槽位上限（入口已闸 k<=64）
constexpr uint32_t UL_RAW  = 0u;        // 6144 B  交错原样（float）
constexpr uint32_t UL_RAWH = 6144u;     // 3072 B  交错原样（half）
constexpr uint32_t UL_C0   = 9216u;     // 2048 B
constexpr uint32_t UL_C1   = 11264u;    // 2048 B
constexpr uint32_t UL_C2   = 13312u;    // 2048 B
constexpr uint32_t UL_D2   = 15360u;    // 2048 B
constexpr uint32_t UL_TT   = 17408u;    // 2048 B
constexpr uint32_t UL_MK   = 19456u;    // 64 B  = 512 bit
constexpr uint32_t UL_IDX  = 19520u;    // 2048 B gidx[j] = 12 j（Gather 字节偏移）
constexpr uint32_t UL_RAMP = 21568u;    // 2048 B ramp[j] = j（GatherMask 恒等源）
constexpr uint32_t UL_SEL  = 23616u;    // 2048 B GatherMask 压实结果
constexpr uint32_t UL_YH   = 25664u;    // 256 B  本组 y（uint16 视图）
constexpr uint32_t UL_YF   = 25920u;    // 256 B  本组 y（float）
constexpr uint32_t UL_QV   = 26176u;    // 2048 B 魔数链：每条查询的 qi+1
constexpr uint32_t UL_FT   = 28224u;    // 2048 B 魔数链暂存
constexpr uint32_t UL_O0I  = 30272u;    // 2048 B int32 输出行 0
constexpr uint32_t UL_O1I  = 32320u;    // 2048 B int32 输出行 1
constexpr uint32_t UL_O1F  = 34368u;    // 2048 B float 视图（魔数链）
constexpr uint32_t UL_O0L  = 36416u;    // 4096 B int64 输出行 0
constexpr uint32_t UL_O1L  = 40512u;    // 4096 B int64 输出行 1
constexpr uint32_t UL_END  = 44608u;    // 43.6 KB
static_assert(UL_END <= 188u * 1024u, "v2446: lean arm UB overflow");
static_assert(UL_GQ * UL_KK <= 512u, "v2446: lean arm 落盘缓冲 512 元素");

template <int DD, bool FP16>
__aicore__ inline bool RadiusSmallLeanD3(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1) {
    const int64_t n  = a.n;
    const int64_t nq = qs1 - qs0;
    if ((nq <= 0) || (a.m <= 0) || (a.k < 1) || (a.k > (int64_t)UL_KK) || (n < 1)) { return false; }
    const int32_t  kk   = (int32_t)a.k;
    const uint32_t kk32 = (uint32_t)kk;

    LocalTensor<float>    raw  (TPosition::VECCALC, UL_RAW,  UL_CH * 3u);
    LocalTensor<half>     rawH (TPosition::VECCALC, UL_RAWH, UL_CH * 3u);
    LocalTensor<float>    c0   (TPosition::VECCALC, UL_C0,   UL_CH);
    LocalTensor<float>    c1   (TPosition::VECCALC, UL_C1,   UL_CH);
    LocalTensor<float>    c2   (TPosition::VECCALC, UL_C2,   UL_CH);
    LocalTensor<float>    d2   (TPosition::VECCALC, UL_D2,   UL_CH);
    LocalTensor<float>    tt   (TPosition::VECCALC, UL_TT,   UL_CH);
    LocalTensor<uint8_t>  mkb  (TPosition::VECCALC, UL_MK,   64u);
    LocalTensor<uint32_t> mkw  = mkb.template ReinterpretCast<uint32_t>();
    LocalTensor<int32_t>  gidx (TPosition::VECCALC, UL_IDX,  UL_CH);
    LocalTensor<int32_t>  ramp (TPosition::VECCALC, UL_RAMP, UL_CH);
    LocalTensor<int32_t>  selI (TPosition::VECCALC, UL_SEL,  UL_CH);
    LocalTensor<float>    yf   (TPosition::VECCALC, UL_YF,   64u);
    LocalTensor<float>    qv   (TPosition::VECCALC, UL_QV,   UL_GQ * UL_KK);
    LocalTensor<float>    ft   (TPosition::VECCALC, UL_FT,   UL_GQ * UL_KK);
    LocalTensor<int32_t>  o0i  (TPosition::VECCALC, UL_O0I,  UL_GQ * UL_KK);
    LocalTensor<int32_t>  o1i  (TPosition::VECCALC, UL_O1I,  UL_GQ * UL_KK);
    LocalTensor<float>    o1f  (TPosition::VECCALC, UL_O1F,  UL_GQ * UL_KK);
    LocalTensor<int64_t>  o0l  (TPosition::VECCALC, UL_O0L,  UL_GQ * UL_KK);
    LocalTensor<int64_t>  o1l  (TPosition::VECCALC, UL_O1L,  UL_GQ * UL_KK);

    //   ===== 常数下标表：每核一次，所有块 / 所有查询复用（`Arange` 的同一算法手写）=====
    const int64_t  tnRaw = (n < (int64_t)UL_CH) ? n : (int64_t)UL_CH;
    const uint32_t tn8   = (uint32_t)((tnRaw + 7) & ~(int64_t)7);
    {
        const int32_t st = (int32_t)(DD * 4);
        for (int32_t j = 0; j < 8; ++j) {
            gidx.SetValue((uint32_t)j, j * st);
            ramp.SetValue((uint32_t)j, j);
        }
        SetFlag<HardEvent::S_V>(0);      // S(种子) → V(倍长 Adds)
        WaitFlag<HardEvent::S_V>(0);
        uint32_t sp = 8u;
        while (sp < tn8) {
            const uint32_t cnt = ((tn8 - sp) < sp) ? (tn8 - sp) : sp;
            Adds(gidx[sp], gidx, (int32_t)((int32_t)sp * st), (int32_t)cnt);
            Adds(ramp[sp], ramp, (int32_t)sp, (int32_t)cnt);
            PipeBarrier<PIPE_V>();       // 下一轮的源包含本轮落点
            sp <<= 1u;
        }
    }

    for (int64_t gs = qs0; gs < qs1; gs += (int64_t)UL_GQ) {
        const int32_t  ng   = (int32_t)(((qs1 - gs) < (int64_t)UL_GQ) ? (qs1 - gs) : (int64_t)UL_GQ);
        const uint32_t tot  = (uint32_t)ng * kk32;
        const uint32_t tot8 = (tot + 7u) & ~7u;

        //   ===== 本组 y 一次 GM→UB（替代 3*nq 次 GM 标量读；v2025 同形）=====
        {
            const uint32_t ynd = (uint32_t)((int64_t)ng * (int64_t)DD);
            const int64_t  ysrc = gs * (int64_t)DD;
            DataCopyExtParams cpy;
            cpy.blockCount = (uint16_t)1u;
            cpy.blockLen   = ynd * (uint32_t)(FP16 ? 2 : 4);
            cpy.srcStride  = 0u;
            cpy.dstStride  = 0u;
            cpy.rsv        = 0u;
            if constexpr (FP16) {
                LocalTensor<uint16_t> yd(TPosition::VECCALC, UL_YH, 64u);
                GlobalTensor<uint16_t> gy;
                gy.SetGlobalBuffer(reinterpret_cast<__gm__ uint16_t *>(a.y) + ysrc);
                DataCopyPadExtParams<uint16_t> pdy;
                pdy.isPad = false; pdy.leftPadding = 0u; pdy.rightPadding = 0u; pdy.paddingValue = 0u;
                DataCopyPad(yd, gy, cpy, pdy);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                Cast(yf, yd.template ReinterpretCast<half>(), RoundMode::CAST_NONE, (int32_t)ynd);
            } else {
                GlobalTensor<float> gy;
                gy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y) + ysrc);
                DataCopyPadExtParams<float> pdy;
                pdy.isPad = false; pdy.leftPadding = 0u; pdy.rightPadding = 0u; pdy.paddingValue = 0.0f;
                DataCopyPad(yf, gy, cpy, pdy);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
            }
        }

        Duplicate(o0i, (int32_t)-1, tot8);      // 空槽 (-1,-1) 一次预填整组
        Duplicate(o1i, (int32_t)-1, tot8);
        PipeBarrier<PIPE_V>();
        SetFlag<HardEvent::S_V>(0);
        WaitFlag<HardEvent::S_V>(0);

        int32_t cnt[8] = {0, 0, 0, 0, 0, 0, 0, 0};
        for (int64_t base = 0; base < n; base += (int64_t)UL_CH) {
            const int64_t  valid = (((n - base) < (int64_t)UL_CH) ? (n - base) : (int64_t)UL_CH);
            const uint32_t len   = (uint32_t)valid;
            const uint32_t al    = (uint32_t)((valid + 63) & ~(int64_t)63);
            const uint32_t nf    = len * (uint32_t)DD;
            const uint32_t nf8   = (nf + 7u) & ~7u;
            //   点数据：交错原样 DMA（1 描述符/块）
            if constexpr (FP16) {
                GlobalTensor<half> gx;
                gx.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x), (uint64_t)(n * (int64_t)DD));
                DataCopy(rawH, gx[(uint32_t)(base * (int64_t)DD)], nf8);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                Cast(raw, rawH, RoundMode::CAST_NONE, (int32_t)nf);
            } else {
                GlobalTensor<float> gx;
                gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x), (uint64_t)(n * (int64_t)DD));
                DataCopy(raw, gx[(uint32_t)(base * (int64_t)DD)], nf8);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
            }
            Duplicate(c0, GRID_FAR, al);           // 尾 lane 毒化：d2 = +inf > r2 ⇒ 永不算命中
            Duplicate(c1, GRID_FAR, al);
            Duplicate(c2, GRID_FAR, al);
            PipeBarrier<PIPE_V>();
            Gather(c0, raw, gidx, 0u, len);        // 第 0 分量（基址 0 B）
            Gather(c1, raw, gidx, 4u, len);        // 第 1 分量（基址 4 B）
            Gather(c2, raw, gidx, 8u, len);        // 第 2 分量（基址 8 B）
            PipeBarrier<PIPE_V>();

            for (int32_t t = 0; t < ng; ++t) {
                if (cnt[t] >= kk) { continue; }    // 本查询已满（first-K 截断，合法早退）
                const int64_t qi = gs + (int64_t)t;
                const float qx = yf.GetValue((uint32_t)(t * DD));
                const float qy = yf.GetValue((uint32_t)(t * DD + 1));
                const float qz = (DD == 3) ? yf.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
                Adds(d2, c0, -qx, al);
                Mul(d2, d2, d2, al);
                Adds(tt, c1, -qy, al);
                Mul(tt, tt, tt, al);
                Add(d2, d2, tt, al);
                if (DD == 3) {
                    Adds(tt, c2, -qz, al);
                    Mul(tt, tt, tt, al);
                    Add(d2, d2, tt, al);
                }
                //   ignore_same_index：只毒化**自身那条 lane**（全局号 qi），不做批内偏移
                if (a.ignSame) {
                    const int64_t lane = qi - base;
                    if ((lane >= 0) && (lane < (int64_t)len)) {
                        SetFlag<HardEvent::V_S>(0);
                        WaitFlag<HardEvent::V_S>(0);
                        d2.SetValue((uint32_t)lane, GRID_FAR);
                        SetFlag<HardEvent::S_V>(0);
                        WaitFlag<HardEvent::S_V>(0);
                    }
                }
                PipeBarrier<PIPE_V>();
                CompareScalar(mkb, d2, a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
                uint64_t selv = 0;
                GatherMask(selI, ramp, mkw, true, al, {1, 1, 0, 0}, selv);
                int32_t hc = (int32_t)selv;
                const int32_t room = kk - cnt[t];
                if (hc > room) { hc = room; }      // 截到剩余槽位 = first-K
                if (hc > 0) {
                    const uint32_t rowOff = (uint32_t)t * kk32 + (uint32_t)cnt[t];
                    const uint32_t hcAl   = ((uint32_t)hc) & ~7u;
                    if (hcAl > 0u) { Adds(o1i[rowOff], selI, (int32_t)0, (int32_t)hcAl); }
                    SetFlag<HardEvent::V_S>(0);    // V(压实 / 命中拷贝) → S(余数 ≤7)
                    WaitFlag<HardEvent::V_S>(0);
                    for (int32_t r = (int32_t)hcAl; r < hc; ++r) {
                        o1i.SetValue(rowOff + (uint32_t)r, selI.GetValue((uint32_t)r));
                    }
                    cnt[t] += hc;
                    SetFlag<HardEvent::S_V>(0);    // S → V(下一查询 / 下一块)
                    WaitFlag<HardEvent::S_V>(0);
                } else {
                    SetFlag<HardEvent::V_S>(0);
                    WaitFlag<HardEvent::V_S>(0);
                }
            }
            SetFlag<HardEvent::V_MTE2>(0);         // WAR：下一块 DataCopy 不得覆盖 raw
            WaitFlag<HardEvent::V_MTE2>(0);
        }   // end chunk

        //   ===== 落盘：o1 行直接是 int32 的 j（空槽 -1）；o0 行走魔数链（命中→qi，空槽→-1）=====
        for (int32_t t = 0; t < ng; ++t) {
            Duplicate(qv[(uint32_t)t * kk32], (float)(int32_t)(gs + (int64_t)t + 1), kk32);
        }
        PipeBarrier<PIPE_V>();
        Cast(o1f, o1i, RoundMode::CAST_NONE, (int32_t)tot);
        PipeBarrier<PIPE_V>();
        Mins(ft, o1f, 0.0f, (int32_t)tot);          // 命中 j>=0 → 0 ；空槽 -1 → -1
        PipeBarrier<PIPE_V>();
        Adds(ft, ft, 1.0f, (int32_t)tot);           // 命中 1 ；空槽 0
        PipeBarrier<PIPE_V>();
        Mul(ft, ft, qv, tot);                       // 命中 qi+1 ；空槽 0
        PipeBarrier<PIPE_V>();
        Adds(ft, ft, -1.0f, (int32_t)tot);          // 命中 qi ；空槽 -1
        PipeBarrier<PIPE_V>();
        Cast(o0i, ft, RoundMode::CAST_ROUND, (int32_t)tot);
        Cast(o0l, o0i, RoundMode::CAST_NONE, (int32_t)tot);
        Cast(o1l, o1i, RoundMode::CAST_NONE, (int32_t)tot);
        SetFlag<HardEvent::V_MTE3>(0);
        WaitFlag<HardEvent::V_MTE3>(0);
        {
            GlobalTensor<int64_t> g0;
            GlobalTensor<int64_t> g1;
            g0.SetGlobalBuffer(a.o0 + (gs * (int64_t)kk), tot);
            g1.SetGlobalBuffer(a.o1 + (gs * (int64_t)kk), tot);
            DataCopyPad(g0, o0l, {1, (uint32_t)(tot * 8u), 0, 0, 0});
            DataCopyPad(g1, o1l, {1, (uint32_t)(tot * 8u), 0, 0, 0});
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
    }   // end group
    return true;
}
'''

DISP = r'''        //   ===== [v2446-uslean32] D=3 小 shape：从零写的 lean 臂（定义在本文件 `radius()` 之前）=====
        //   闸门只用直接量（d/m/k/bx/by/r/指针对齐），服务面最宽到 c1/c7；
        //   `lhit` 为真 ⇒ 本核全部查询的落盘已被独占；为假 ⇒ 原样落回下面的旧薄路径（零退化）。
        if ((tvD == 3u) && (tvBx <= 1u) && (tvBy <= 1u) &&
            (fk > 0) && (fk <= 64) && ((fk & 7LL) == 0LL) &&
            (fm > 0) && (fm <= 128) && (fn >= 1) &&
            (tvR > 0.0f) && (tvR2 <= 3.402823466e38f) &&
            ((reinterpret_cast<uint64_t>(out) & 63ULL) == 0ULL) &&
            ((reinterpret_cast<uint64_t>(x) & 31ULL) == 0ULL)) {
            const int64_t lbn  = static_cast<int64_t>(GetBlockNum());
            const int64_t lbid = static_cast<int64_t>(GetBlockIdx());
            if ((lbn > 0) && (lbid >= 0) && (lbid < lbn)) {
                const int32_t fm32  = (int32_t)fm;
                const int32_t lbn32 = (int32_t)lbn;
                const int64_t lq0 = (int64_t)((fm32 * (int32_t)lbid) / lbn32);
                const int64_t lq1 = (int64_t)((fm32 * ((int32_t)lbid + 1)) / lbn32);
                if (lq1 <= lq0) { return; }    // 本核零槽（与 Process 的 q0>=q1 同义）
                RadiusCoreArgs la;
                la.m = fm;
                la.k = fk;
                la.by = (int64_t)tvBy;
                la.bx = (int64_t)tvBx;
                la.seg = false;
                la.n = fn;
                la.q0 = lq0;
                la.q1 = lq1;
                la.r2 = tvR2;
                la.r = tvR;
                la.ignSame = (tvIgn != 0u);
                la.x = reinterpret_cast<__gm__ uint8_t *>(x);
                la.y = reinterpret_cast<__gm__ uint8_t *>(y);
                la.px = reinterpret_cast<__gm__ int64_t *>(ptr_x);
                la.py = reinterpret_cast<__gm__ int64_t *>(ptr_y);
                la.o0 = reinterpret_cast<__gm__ int64_t *>(out);
                la.o1 = la.o0 + (fm * fk);
                const bool lhit = (sizeof(DT_X) == 2u)
                    ? RadiusSmallLeanD3<3, true>(la, lq0, lq1)
                    : RadiusSmallLeanD3<3, false>(la, lq0, lq1);
                if (lhit) { return; }
            }
        }
'''

ANCH_FUNC = "\ntemplate <typename DT_X, bool SMALL_US, bool USE_CSR>\n__global__ __aicore__ void radius("
ANCH_DISP = "        const int64_t fn = static_cast<int64_t>(tvN);\n        //   ===== [v1990 \u00b7 \u552f\u4e00\u53d8\u91cf] \u5165\u53e3\u95f8\u6309 `k % 8` \u62c6\u4e24\u652f ====="


def main():
    src = io.open(KER, 'r', encoding='utf-8', newline='').read()
    assert '\r' not in src, 'CRLF present before edit'
    assert src.count(ANCH_FUNC) == 1, 'func anchor %d' % src.count(ANCH_FUNC)
    assert src.count(ANCH_DISP) == 1, 'disp anchor %d' % src.count(ANCH_DISP)
    out = src.replace(ANCH_FUNC, FUNC + ANCH_FUNC, 1)
    out = out.replace(ANCH_DISP, ANCH_DISP.split('\n')[0] + '\n' + DISP + ANCH_DISP.split('\n')[1], 1)
    assert '\r' not in out
    io.open(KER, 'w', encoding='utf-8', newline='\n').write(out)
    b = out.encode('utf-8')
    print('bytes', len(b), 'md5', hashlib.md5(b).hexdigest())
    print('lines', out.count('\n') + 1)
    print('CRLF', out.count('\r\n'), 'bareCR', out.count('\r'))
    print('ctrl', [c for c in out if ord(c) < 0x20 and c not in '\n\t'])


main()
