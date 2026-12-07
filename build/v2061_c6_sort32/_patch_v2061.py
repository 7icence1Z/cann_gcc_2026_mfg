# -*- coding: utf-8 -*-
"""v2061-c6-sort32 内核补丁（唯一变量：c6 的 512-lane 快路用 Sort32 + 2 级 MrgSort 取代 GatherMask）。
用法: python -B build/v2061_c6_sort32/_patch_v2061.py <pkg_dir>
幂等性: 只在未打过补丁时生效（检测 R2061_MARK）。
"""
import sys, io, os

PKG = sys.argv[1] if len(sys.argv) > 1 else r"ops/radius/v2061-c6-sort32"
PATH = os.path.join(PKG, "op_kernel", "radius.cpp")
raw = open(PATH, "rb").read()
assert b"\r" not in raw, "CR found in source"
src = raw.decode("utf-8")

MARK = "// ===== [v2061] c6 快路"
if MARK in src:
    print("ALREADY PATCHED")
    sys.exit(0)

# ---------------------------------------------------------------- 1. helpers
HELPERS = r'''// ===== [v2061] c6 快路的 512-lane 硬件排序（零 `Select`、零 `GatherMask`）=====
//   语法逐字照 Ascend C 官方 `Sort32` / `MrgSort` 页（Atlas A2 支持；头文件
//   `basic_api/kernel_operator_proposal_intf.h`）：
//     `Sort32(dst, src0, src1U32, repeatTime)`：每次迭代把 32 个数降序排好，dst 每迭代跳 256 B、
//       src0/src1 各跳 128 B；float 时 payload(index) 在**高 4 B**、score 在**低 4 B**。
//     `MrgSortSrcList<T> sl(a, b, c, d)`（官方给出的 4 参构造 ⇒ 不碰成员名）；
//     `MrgSort4Info{ elementLengths[4]（单位 8 B 对）, ifExhaustedSuspension, validBit, repeatTimes }`。
//   本处一律 `repeatTimes = 1`：>1 才要求"4 条等长且连续"的队列，这里用不到。
//   官方红线：`Sort32` dst 基址 32 B、每迭代 dst 256 B / src0 128 B / src1 128 B；
//     `MrgSort` dst 32 B、src 8 B、dst 与所有有效 src 不重叠（调用点逐条 static_assert）。
__aicore__ inline void RadiusMrg4(LocalTensor<float> dst, LocalTensor<float> a, LocalTensor<float> b,
                                  LocalTensor<float> c, LocalTensor<float> d, uint16_t len) {
    MrgSortSrcList<float> sl(a, b, c, d);
    MrgSort4Info mi;
    mi.elementLengths[0] = len;
    mi.elementLengths[1] = len;
    mi.elementLengths[2] = len;
    mi.elementLengths[3] = len;
    mi.validBit = 15u;
    mi.repeatTimes = 1u;
    mi.ifExhaustedSuspension = false;
    MrgSort<float>(dst, sl, mi);
    PipeBarrier<PIPE_V>();
}
// 512 lane：`Sort32`(16 块) → 4 次 4 路 `MrgSort`（每 4 个 32 块并成 1 条 128 槽）→ 1 次 4 路收尾。
//   `l2len`：生产取 32（`kk <= 31` ⇒ 只要前 32 名，省一半归并量）；自检取 128（要全 512 名）。
//   块按 j 升序排布 ⇒ 归并树保序；键 = -j 全局唯一 ⇒ 跨段同分次序对结果完全无影响。
__aicore__ inline void RadiusSort512(LocalTensor<float> sf, LocalTensor<uint32_t> idx,
                                     LocalTensor<float> sdst, LocalTensor<float> l1,
                                     LocalTensor<float> mdst, uint16_t l2len) {
    Sort32(sdst, sf, idx, 16);
    PipeBarrier<PIPE_V>();
    for (int32_t g = 0; g < 4; ++g) {
        const uint32_t o = (uint32_t)(g * 256);
        RadiusMrg4(l1[o], sdst[o], sdst[o + 64u], sdst[o + 128u], sdst[o + 192u], 32u);
    }
    RadiusMrg4(mdst, l1[0], l1[256], l1[512], l1[768], l2len);
}
// 单条查询：`sc[512]`（已 = -j - 未命中罚项）→ 排序 → 前 `kpad` 名 payload 落 `rJ`。
//   返回 1 = 前 `kk` 名全是命中 ⇒ first-K 已在 [0,512) 内。
//   判据读第 `kk-1` 名的 score 槽：命中键 = -j ∈ [-8191, 0]，未命中键 <= -1.4e5 ⇒ 阈值 -1e10。
__aicore__ inline int32_t RadiusSortOne(LocalTensor<float> sc, LocalTensor<uint32_t> ixiU,
                                        LocalTensor<uint32_t> o8u, LocalTensor<float> sdst,
                                        LocalTensor<float> l1, LocalTensor<float> mdst,
                                        LocalTensor<int32_t> mdI, LocalTensor<int32_t> rJ,
                                        int32_t kpad, int32_t kk32, uint32_t pbase) {
    RadiusSort512(sc, ixiU, sdst, l1, mdst, 32u);
    SetFlag<HardEvent::V_S>(0);
    WaitFlag<HardEvent::V_S>(0);
    const uint32_t sw = (pbase == 4u) ? 0u : 1u;     // score 落在 8 B 对里的哪一个 4 B 槽
    const int32_t fast = (mdst.GetValue(2u * (uint32_t)(kk32 - 1) + sw) > -1.0e10f) ? 1 : 0;
    Gather(rJ, mdI, o8u, pbase, (uint32_t)kpad);      // 一次取回 kpad 个 payload（8 B 跨步 ⇒ offset 表）
    PipeBarrier<PIPE_V>();
    return fast;
}
// 批量（`nt` ∈ {4,8} 条查询共一批）：造排序键 → 逐查询排序取前 kk；返回 fast 位掩码。
__aicore__ inline uint32_t RadiusSortBatch(LocalTensor<float> d2b, LocalTensor<float> ttb, int32_t nt,
                                           LocalTensor<uint32_t> ixiU, LocalTensor<float> negJ,
                                           LocalTensor<uint32_t> o8u, LocalTensor<float> sdst,
                                           LocalTensor<float> l1, LocalTensor<float> mdst,
                                           LocalTensor<int32_t> mdI, LocalTensor<int32_t> rowJ,
                                           int64_t qb, int32_t kpad, int32_t kk32, uint32_t pbase,
                                           float r2) {
    const uint32_t nn = (uint32_t)(nt * 512);
    //   未命中罚项 = clamp(1e30*(d2 - r2), 0, 1)：`d2 == r2` 落在 0（= 命中，与 `CMPMODE::LE` 一致）；
    //   **先乘 1e30 再 clamp** ⇒ 极小的正间隙也不会被舍成 0（>= 1.4e-45*1e30 = 1.4e-15）；
    //   `+inf` / 巨大 `d2` 被 `Mins` 收回 1，不存在 inf*0 = NaN，超远点也不会排到最前。
    Adds(ttb, d2b, -r2, nn);
    PipeBarrier<PIPE_V>();
    Muls(ttb, ttb, 1.0e30f, nn);
    PipeBarrier<PIPE_V>();
    Maxs(ttb, ttb, 0.0f, nn);
    PipeBarrier<PIPE_V>();
    Mins(ttb, ttb, 1.0f, nn);
    PipeBarrier<PIPE_V>();
    Muls(ttb, ttb, -1.0e20f, nn);
    PipeBarrier<PIPE_V>();
    for (int32_t t = 0; t < nt; ++t) { Sub(d2b[t * 512u], negJ, ttb[t * 512u], 512u); }
    PipeBarrier<PIPE_V>();
    uint32_t bm = 0u;
    for (int32_t t = 0; t < nt; ++t) {
        if (RadiusSortOne(d2b[t * 512u], ixiU, o8u, sdst, l1, mdst, mdI,
                          rowJ[(uint32_t)((qb + (int64_t)t) * (int64_t)kpad)], kpad, kk32,
                          pbase) != 0) {
            bm |= (1u << (uint32_t)t);
        }
    }
    return bm;
}

'''

ANCHOR_H = ("template <int DD, bool FP16>\n"
            "__aicore__ inline bool RadiusUbDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,")
assert src.count(ANCHOR_H) == 1, src.count(ANCHOR_H)
src = src.replace(ANCHOR_H, HELPERS + ANCHOR_H)

# ------------------------------------------------- 2. UB scratch + per-core calib
ANCHOR_T = """    for (int32_t r = 0; r < GRP; ++r) {
        Duplicate(tmpl[(uint32_t)(r * kpad)], r, (uint32_t)kpad);
    }
    PipeBarrier<PIPE_V>();
"""
assert src.count(ANCHOR_T) == 1
DECL = r'''
    // ===== [v2061] 排序快路的 UB 布局：**整块住进 `uIXC`**（点云解交错后它的 16 KB 全闲置）
    //   ⇒ `uEndT = 185856` 一个字节都不动（**零 UB 增长**）。
    //   对齐红线钉死：`uIXC % 256 == 128` ⇒ `sdst` 必须 +128 才是 256 B 对齐
    //   （v1997 就是漏了这 128：排序"跑完"但 payload 回来是 0,1,2,… 静默全错）。
    const int32_t uSD = uIXC + 128, uL1 = uSD + 4096, uMD = uL1 + 4096;
    const int32_t uNJ = uMD + 4096, uO8 = uNJ + 2048;
    static_assert((uSD & 255) == 0, "v2061 Sort32 dst must be 256 B aligned");
    static_assert((uL1 & 255) == 0, "v2061 MrgSort L1 dst must be 256 B aligned");
    static_assert((uMD & 255) == 0, "v2061 MrgSort L2 dst must be 256 B aligned");
    static_assert((uNJ & 31) == 0, "v2061 negJ must be 32 B aligned");
    static_assert((uO8 & 31) == 0, "v2061 off8 must be 32 B aligned");
    static_assert(uO8 + 256 <= uT0, "v2061 sort scratch must fit the uIXC slot");
    static_assert((uRAW & 127) == 0, "v2061 Sort32 src0 (d2b) must be 128 B aligned");
    static_assert((uIXI & 127) == 0, "v2061 Sort32 src1 (ixi) must be 128 B aligned");
    LocalTensor<float>    sdT (TPosition::VECCALC, uSD, 1024u);
    LocalTensor<float>    l1T (TPosition::VECCALC, uL1, 1024u);
    LocalTensor<float>    mdT (TPosition::VECCALC, uMD, 1024u);
    LocalTensor<int32_t>  mdI  = mdT.template ReinterpretCast<int32_t>();
    LocalTensor<float>    negJ(TPosition::VECCALC, uNJ, 512u);
    LocalTensor<int32_t>  o8i (TPosition::VECCALC, uO8, 64u);
    LocalTensor<uint32_t> o8u  = o8i.template ReinterpretCast<uint32_t>();
    LocalTensor<uint32_t> ixiU = ixi.template ReinterpretCast<uint32_t>();
    //   `negJ[j] = -j`（float 键基）与 `o8[i] = 8i`（8 B 对的字节偏移）各造一次：
    //   都借 `ixi` 的 int32 恒等表 —— `Adds(+0)` 拷贝 + 3 次 `Add(x,x)` = ×8，比 8 个
    //   `SetValue` + 倍长便宜，且 `Adds<int32>` 是本仓真机验过的那一族。
    Cast(negJ, ixi, RoundMode::CAST_NONE, 512u);
    Adds(o8i, ixi, (int32_t)0, 64u);
    PipeBarrier<PIPE_V>();
    Muls(negJ, negJ, -1.0f, 512u);
    Add(o8i, o8i, o8i, 64u);
    Add(o8i, o8i, o8i, 64u);
    Add(o8i, o8i, o8i, 64u);
    PipeBarrier<PIPE_V>();
    //   ---- 每核一次的 fail-closed 自检：`sortOK == 0` ⇒ 本臂整条回落 v2058 的 `GatherMask` 快路 ----
    //   512 lane 全链跑一遍 `score = +i` / `payload = i + 7` 的恒等置换：payload 必须严格降序
    //   (518, 517, …) ⇒ 同时标定 `pbase`（payload 在 8 B 对里的字节偏移）与验证两级归并不乱序。
    //   前 32 槽逐槽查（快路判据只看这些），其余按 32 抽检，末槽再核一次 score 落点。
    uint32_t pbase  = 4u;                            // 官方页：float 时 index 在高 4 B ⇒ 4
    int32_t  sortOK = 1;
    {
        Cast(d2b, ixi, RoundMode::CAST_NONE, 512u);
        Adds(ttb.template ReinterpretCast<int32_t>(), ixi, (int32_t)7, 512u);
        PipeBarrier<PIPE_V>();
        RadiusSort512(d2b, ttb.template ReinterpretCast<uint32_t>(), sdT, l1T, mdT, 128u);
        SetFlag<HardEvent::V_S>(0);
        WaitFlag<HardEvent::V_S>(0);
        if (mdT.GetValue(0u) == 511.0f && mdI.GetValue(1u) == 518) { pbase = 4u; }
        else if (mdI.GetValue(0u) == 518 && mdT.GetValue(1u) == 511.0f) { pbase = 0u; }
        else { sortOK = 0; }
        if (sortOK != 0) {
            const uint32_t lo = (pbase == 4u) ? 1u : 0u;
            for (uint32_t s = 0u; s < 512u; s += ((s < 32u) ? 1u : 32u)) {
                if (mdI.GetValue(2u * s + lo) != (int32_t)(518u - s)) { sortOK = 0; break; }
            }
            if (sortOK != 0 && mdT.GetValue(1022u + (1u - lo)) != 0.0f) { sortOK = 0; }
        }
        PipeBarrier<PIPE_V>();
    }
'''
src = src.replace(ANCHOR_T, ANCHOR_T + DECL)

# ------------------------------------------------------------ 3. Tb = 8 batch
T8_START = "            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 4096u);\n"
T8_END = "            fastMask |= (bmask << (uint32_t)qb);\n"
i0 = src.index(T8_START)
i1 = src.index(T8_END, i0) + len(T8_END)
NEW8 = r'''            if (sortOK != 0) {
                uint64_t fm = RadiusSortBatch(d2b, ttb, 8, ixiU, negJ, o8u, sdT, l1T, mdT, mdI,
                                              rowJ, qb, kpad, kk32, pbase, a.r2);
                fastMask |= (fm << (uint32_t)qb);
            } else {
            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 4096u);
            PipeBarrier<PIPE_V>();
            //   回落路（v2058 原样，`GatherMask` 直落 `rowJ` + `selv` 判据）；`[kk,kpad)` 空洞
            //   与 `[selv,kpad)` 残留都由 flush 的 `mkp` 掩码掉落。
            uint64_t selvV[8];
            for (int32_t t = 0; t < 8; ++t) { selvV[t] = 0; }
            for (int32_t t = 0; t < 8; ++t) {
                GatherMask(rowJ[(uint32_t)((qb + (int64_t)t) * (int64_t)kpad)], ixi,
                           mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selvV[t]);
            }
            PipeBarrier<PIPE_ALL>();
            uint32_t bmask = 0u;
            for (int32_t t = 0; t < 8; ++t) {
                if (selvV[t] >= (uint64_t)kk32) { bmask |= (1u << (uint32_t)t); }
            }
            fastMask |= ((uint64_t)bmask << (uint32_t)qb);
            }
'''
src = src[:i0] + NEW8 + src[i1:]

# ------------------------------------------------------------ 4. Tb = 4 tail
T4_START = "            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 2048u);\n"
T4_END = "            fastMask |= (bmask4 << (uint32_t)qb);\n"
j0 = src.index(T4_START)
j1 = src.index(T4_END, j0) + len(T4_END)
NEW4 = r'''            if (sortOK != 0) {
                uint64_t fm4 = RadiusSortBatch(d2b, ttb, 4, ixiU, negJ, o8u, sdT, l1T, mdT, mdI,
                                               rowJ, qb, kpad, kk32, pbase, a.r2);
                fastMask |= (fm4 << (uint32_t)qb);
            } else {
            CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, 2048u);
            PipeBarrier<PIPE_V>();
            uint64_t selv4[4];
            for (int32_t t = 0; t < 4; ++t) { selv4[t] = 0; }
            for (int32_t t = 0; t < 4; ++t) {
                GatherMask(rowJ[(uint32_t)((qb + (int64_t)t) * (int64_t)kpad)], ixi,
                           mkbu[(uint32_t)(t * 16)], true, 512u, {1, 1, 0, 0}, selv4[t]);
            }
            PipeBarrier<PIPE_ALL>();
            uint32_t bmask4 = 0u;
            for (int32_t t = 0; t < 4; ++t) {
                if (selv4[t] >= (uint64_t)kk32) { bmask4 |= (1u << (uint32_t)t); }
            }
            fastMask |= ((uint64_t)bmask4 << (uint32_t)qb);
            }
'''
src = src[:j0] + NEW4 + src[j1:]

assert b"\r" not in src.encode("utf-8")
open(PATH, "wb").write(src.encode("utf-8"))
print("PATCHED %s : %d B" % (PATH, len(src.encode("utf-8"))))
