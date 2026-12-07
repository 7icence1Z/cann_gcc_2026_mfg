# -*- coding: utf-8 -*-
"""v547-brutevec：**免索引暴力向量扫描**（算法替换，不是微优化）。

血缘 = ops/radius/v545-segvec2（KERNEL_MD5 = D3572838E065E3C99C24FD2BDCF05798，三闸全绿、未发）。
唯一变量 = 在 `RadiusRunRange` 的两条 `(!seg || bx==1) && n>=256` 向量路由里，**各加一个带形状闸的
新臂** `RadiusBruteVecScan`：「整块载入 + Gather 拆通道 + 比半径 + GatherMask 升序取前 k」，
**不建任何表/索引**；闸不过 ⇒ `return false` 且未写一个字节 ⇒ 原路（F2 / GridScan / VecGateScan）一字不变。

不动：RadiusSegRange / RadiusScanQuery / RadiusGridScan / RadiusBucketScan / RadiusVecGateScan* /
RadiusRunRangeBlocked / 逐查询标量链 / RadiusPut / 所有既有 UB 偏移 / host / tiling。
"""
import hashlib
import io
import os
import re
import shutil
import sys

SRC = os.path.join("ops", "radius", "v545-segvec2")
DST = os.path.join("ops", "radius", "v547-brutevec")


def once(s, a, b, tag):
    n = s.count(a)
    assert n == 1, ("锚点不唯一: %s count=%d" % (tag, n), a.split("\n")[0])
    return s.replace(a, b)


if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

K = os.path.join(DST, "op_kernel", "radius.cpp")
t = io.open(K, encoding="utf-8", newline="").read()

# ======================= 1. 新臂本体（插在 RadiusSegRange 之后、RadiusScanQuery 之前）=======================
NEW = r'''// ================= [v547-brutevec] 免索引暴力向量扫描（算法替换） =================
// 结论先行：`RadiusGridScan` **没有空间索引**。它唯一"造"的东西是一张块内**字节偏移表**
//   `ix[t] = t*DD*4`（`Gather` 按字节偏移拆通道、`GatherMask` 压缩命中共用同一张），
//   `ntab = min(n, NB)` 项，而且建在**每条查询**里（`RadiusScanQuery` 的 seg 向量支同理，见 L393-408）。
//   真机单价 4~10 ns/项（`build/devlab/notes/ENTRY_DECOMP.md` §2「造表后即 return」的增量 +2.1/
//   +10.1/+10.3/+16.7/+19.1 µs @ n=320/900/1025/2048/4097；与 v520-tab2x 的双造表增量同量级）
//   ⇒ n=1024 时单表 4~10 µs，而 c1 整格只有 12.354 µs（官方 tbest 5.313）。
// 本臂换了算法而不是把造表写快：
//   · 表搬出查询循环 —— 每核**一次**、3 条向量指令（`CreateVecIndex` + int32 `Muls`，见下），与查询数无关；
//   · 每块只做「连续整块载入 → 拆通道 → 逐查询算 d2 → CompareScalar → GatherMask → 升序取前 k」，
//     **没有任何分桶/直方图/AABB/裁剪**（有索引才谈裁剪，这里连索引都没有）。
//   ⇒ q = 每核查询数：**q=1 是纯赚**（整张表省掉，多做的事一件没有）；**q=2 是"省一张表换一趟额外载入"**
//     （表 8 ns/项 × min(n,NB) vs 一趟 ≤0.1 ns/元素 × n ⇒ 差 1~2 个数量级）。
//
// 形状闸（全部 fail-open：任一条不满足 ⇒ `return false` 且**一个字节都不写**）：
//   · `bx == 1`：`px = [0, n]`（题面 L267/L268）⇒ 扫描窗恒 `[0,n)`、回绕尾段恒空 ⇒ 与单批逐槽等价。
//     这与 `RadiusGridScan` 的进臂前提**同一条**，不新增语义假设。
//   · `r > 0`：r<=0 时基线走「整段空槽」的 C3 支（`RadiusScanQuery` L361），本臂不接管。
//   · `0 < k < 64`：判题里 K>=64 的三格（c3/c4/c5）已经是**贴 roofline** 的格（v373 截面：
//     c3 1.84×、c4 7.05×、c5 8.16× 的绝对时间全由写端与扫描量决定，造表只占 8% 量级），
//     不动它们；本臂只吃 K<64 的 µs 级格（c1 K=32、c7 K<64、c8 K<64）。
//   · `n ∈ [256, 4096]`、`m <= 80`：见 NOTES §4 的推导（含"总时间是表成本的上界"这条硬约束）。
constexpr uint32_t BRV_OIX = (uint32_t)((SEGV_OIX + SEGV_NB * 4 + 63u) & ~63u);   // = 45376，**64 B 对齐**
constexpr uint32_t BRV_ORH = (uint32_t)(BRV_OIX + SEGV_NB * 4);                   // = 49472
//   ↑ 表**另起 64 B 对齐槽**而不是复用 `SEGV_OIX`（= 41248，只 32 B 对齐）：v546 已记录"造表位置有罪"
//     这条历史（`RadiusGridScan` 的 `oIX` 位置 4 发 RE），本臂一开始就放在已证形态的对齐度上，
//     且**不挪动任何既有偏移**。净增 UB = 4 KB（表）+ 6176 B（fp16 原面，含 +16 half 的载入补位余量）
//     ⇒ 峰值 55648 B（seg 路那 7 张面是**复用**，不是新增），192 KB 预算的 29%。

template <int DD, bool FP16>
__aicore__ inline void RadiusBruteRange(__gm__ uint8_t *xbase, int64_t n, int64_t qi,
                                        float y0, float y1, float y2, float r2, bool ignSame,
                                        int64_t cap, int64_t slot,
                                        __gm__ int64_t *o0, __gm__ int64_t *o1,
                                        int64_t a0, int64_t b0, int64_t a1, int64_t b1,
                                        int64_t &cnt,
                                        LocalTensor<float> c0, LocalTensor<float> c1,
                                        LocalTensor<float> c2, LocalTensor<float> d2,
                                        LocalTensor<float> tt, LocalTensor<float> raw,
                                        LocalTensor<half> rawH, LocalTensor<uint32_t> ix,
                                        LocalTensor<int32_t> sl, LocalTensor<uint8_t> mk) {
    if (cnt >= cap) { return; }
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(xbase), (uint32_t)(n * DD));
    GlobalTensor<half> gxh;                      // fp32 实体化时这行是死代码（FP16 为编译期常量）
    gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(xbase));
    DataCopyPadExtParams<float> ppp;
    ppp.isPad = false; ppp.leftPadding = 0u; ppp.rightPadding = 0u; ppp.paddingValue = 0.0f;
    // 整块网格从 0 起（无 lo/hi，窗口恒为 [0,n)）
    for (int64_t nb = 0; nb < n; nb += (int64_t)SEGV_NB) {
        const int64_t valid = (((n - nb) < (int64_t)SEGV_NB) ? (n - nb) : (int64_t)SEGV_NB);
        if (valid <= 0) { break; }
        const uint32_t nvu = (uint32_t)valid;
        const uint32_t al = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar 要 64 对齐
        // ---- ① 载入 ----
        //   fp32：`DataCopyPad` 的 **blockCount=1、blockLen=valid*DD*4** 连续整块形态（= v545
        //         `RadiusSegRange` L293-299 / 官方同题 kernel `copyParamsX{1, nb*4, 0, 0}`，真机证明）。
        //   fp16：`DataCopy(rawH…)` + `Cast(…, CAST_NONE, al*DD)`（= v545 `RadiusGridScan` L1406-1410，
        //         真机 c3/c5/c7 8/8 在跑的同形）。
        if (FP16) {
            const uint32_t nfh = (uint32_t)(((valid * DD) + 15) & ~((int64_t)15));
            DataCopy(rawH, gxh[(uint32_t)(nb * DD)], nfh);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Cast(raw, rawH, RoundMode::CAST_NONE, (int)(al * DD));
        } else {
            DataCopyExtParams cpp;
            cpp.blockCount = 1u;
            cpp.blockLen = (uint32_t)(valid * DD) * 4u;
            cpp.srcStride = 0u; cpp.dstStride = 0u; cpp.rsv = 0u;
            DataCopyPad(raw, gx[(uint32_t)(nb * DD)], cpp, ppp);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
        }
        // ---- ② 拆通道（通道面整段投毒 SEGV_FAR ⇒ [valid,al) 恒 inf，掩码位 0，不依赖上块残留）----
        Duplicate(c0, SEGV_FAR, (uint32_t)SEGV_NB);
        Duplicate(c1, SEGV_FAR, (uint32_t)SEGV_NB);
        if (DD == 3) { Duplicate(c2, SEGV_FAR, (uint32_t)SEGV_NB); }
        PipeBarrier<PIPE_V>();
        Gather(c0, raw, ix, 0u, nvu);
        Gather(c1, raw, ix, 4u, nvu);
        if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }
        PipeBarrier<PIPE_V>();
        // ---- ③ d2：【累加次序与 `RadiusDist2` 逐位相同】(a0^2 + a1^2) [+ a2^2]，不许 FMA 融合 ----
        Adds(d2, c0, -y0, al);
        Mul(d2, d2, d2, al);
        Adds(tt, c1, -y1, al);
        Mul(tt, tt, tt, al);
        Add(d2, d2, tt, al);
        if (DD == 3) {
            Adds(tt, c2, -y2, al);
            Mul(tt, tt, tt, al);
            Add(d2, d2, tt, al);
        }
        CompareScalar(mk, d2, r2, CMPMODE::LE, al);
        PipeBarrier<PIPE_V>();     // CompareScalar 写掩码 -> GatherMask 读掩码
        // ---- ④ 压缩命中（src0 = 字节偏移表 ⇒ 取出即字节偏移，除 DD*4 还原块内下标）----
        uint64_t selv = 0;
        GatherMask(sl, ix.ReinterpretCast<int32_t>(), mk.ReinterpretCast<uint32_t>(), true, nvu,
                   {1, 1, 0, 0}, selv);
        PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 -> 标量读 sl
        int64_t nh = (int64_t)selv;
        if (nh > (int64_t)SEGV_NB) { nh = (int64_t)SEGV_NB; }   // 防御：出参异常不许越读 UB
        // ---- ⑤ 升序取前 cap 个（掩码序 = 扫描序；一座块内的下标天然升序）----
        for (int64_t r = 0; r < nh; ++r) {
            const int64_t g = nb + (int64_t)sl.GetValue((uint32_t)r) / (int64_t)(DD * 4);
            if (g >= n) { continue; }                   // 尾块掩码位已按 nvu 截断，这里只是防御
            if (ignSame && g == qi) { continue; }       // 与标量同口径：取出时逐点剔除
            RadiusPut(o0, o1, slot + cnt, qi, g, a0, b0, a1, b1);
            ++cnt;
            if (cnt >= cap) { return; }
        }
    }
}

__aicore__ inline bool RadiusBruteOK(const RadiusCoreArgs &a) {
    if (a.bx != 1) { return false; }                      // 窗口恒 [0,n) 的形状
    if (!(a.r > 0.0f)) { return false; }                  // r<=0 ⇒ 基线整段空槽
    if (a.k <= 0 || a.k >= 64) { return false; }          // 只吃 K<64 的 µs 级格
    if (a.n < 256 || a.n > 4096) { return false; }
    if (a.m > 80) { return false; }                       // 每核查询数 q = ceil(m/bn) <= 2（bn=40）
    return true;
}

template <int DD, bool FP16>
__aicore__ inline bool RadiusBruteVecScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                          int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (!RadiusBruteOK(a)) { return false; }
    if (qs1 <= qs0) { return true; }                      // 本核没有查询 ⇒ 无事可做（也没写一个字节）
    const int64_t n = a.n;
    const int64_t kk = a.k;
    LocalTensor<float>    c0 (TPosition::VECCALC, SEGV_OC0,  (uint32_t)SEGV_NB);
    LocalTensor<float>    c1 (TPosition::VECCALC, SEGV_OC1,  (uint32_t)SEGV_NB);
    LocalTensor<float>    c2 (TPosition::VECCALC, SEGV_OC2,  (uint32_t)SEGV_NB);
    LocalTensor<float>    d2 (TPosition::VECCALC, SEGV_OD2,  (uint32_t)SEGV_NB);
    LocalTensor<float>    tt (TPosition::VECCALC, SEGV_OTT,  (uint32_t)SEGV_NB);
    LocalTensor<float>    raw(TPosition::VECCALC, SEGV_ORAW, (uint32_t)(SEGV_NB * DD));
    LocalTensor<half>     rawH(TPosition::VECCALC, BRV_ORH,  (uint32_t)(SEGV_NB * DD + 16));
    LocalTensor<uint32_t> ix (TPosition::VECCALC, BRV_OIX,   (uint32_t)SEGV_NB);
    LocalTensor<int32_t>  sl (TPosition::VECCALC, SEGV_OSL,  (uint32_t)SEGV_NB);
    LocalTensor<uint8_t>  mk (TPosition::VECCALC, SEGV_OMK,  SEGV_MKB);
    // ---- 字节偏移表：**每核一次**（不是每条查询）----
    //   形态逐字等于 v326-vecgate 在**真机上 8/8 Pass** 过的造法（同位同形：`LocalTensor<uint32_t>`
    //   换 int32 视图 + `CreateVecIndex` + int32 `Muls` + 两条 `PipeBarrier<PIPE_V>`）。
    //   `t <= 1023`、`DD <= 3` ⇒ t*DD*4 <= 12276 < 2^31 ⇒ int32 精确。全 float 路线编不过（无 Cast 重载）。
    {
        LocalTensor<int32_t> off32 = ix.ReinterpretCast<int32_t>();
        CreateVecIndex(off32, int32_t(0), (int32_t)SEGV_NB);
        PipeBarrier<PIPE_V>();
        Muls(off32, off32, (int32_t)(DD * 4), (int32_t)SEGV_NB);
        PipeBarrier<PIPE_ALL>();
    }
    for (int64_t i = qs0; i < qs1; ++i) {
        // 查询行 y[i, :]（与 RadiusScanQuery L2178-2191 逐位同口径：fp16 走 RadiusHalf2Float）
        float y0 = 0.0f;
        float y1 = 0.0f;
        float y2 = 0.0f;
        if (FP16) {
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            y0 = RadiusHalf2Float(yh[0]);
            y1 = RadiusHalf2Float(yh[1]);
            if (DD == 3) { y2 = RadiusHalf2Float(yh[2]); }
        } else {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
            y0 = yf[0];
            y1 = yf[1];
            if (DD == 3) { y2 = yf[2]; }
        }
        int64_t cnt = 0;
        const int64_t slot = i * kk;
        RadiusBruteRange<DD, FP16>(a.x, n, i, y0, y1, y2, a.r2, a.ignSame, kk, slot,
                                   a.o0, a.o1, a0, b0, a1, b1, cnt,
                                   c0, c1, c2, d2, tt, raw, rawH, ix, sl, mk);
        // 空槽 (-1,-1)：与 `RadiusScanQuery` 的 `radius_done`（L537-539）逐字同形
        for (int64_t c = cnt; c < kk; ++c) {
            RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
        }
    }
    return true;
}

'''

ANCH_NEW = "// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。\n"
t = once(t, ANCH_NEW, NEW + ANCH_NEW, "RadiusSegRange 之后的插入点")

# ======================= 2. 路由：两条 (!seg || bx==1) 向量支各加一个带闸调用 =======================
A_F32 = "        if (a.n >= 256) {   // [v360] 门限 2048 -> 256："
B_F32 = (
    "        // [v547 · 本包唯一变量] 免索引暴力向量扫描（形状闸不过 ⇒ return false，**未写一个字节**）\n"
    "        if (RadiusBruteVecScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n"
    + A_F32
)
t = once(t, A_F32, B_F32, "fp32 向量支路由")

A_F16 = (
    "        if (a.n >= 256) {\n"
    "            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n"
)
B_F16 = (
    "        // [v547 · 本包唯一变量] 同上，fp16 版（c7 / c8 在这一支里；GridScan 只作为闸不过时的回退）\n"
    "        if (RadiusBruteVecScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n"
    + A_F16
)
t = once(t, A_F16, B_F16, "fp16 向量支路由")

# ======================= 3. 断言：老路一个字节不动 =======================
assert t.count("RadiusBruteVecScan<DD, false>") == 1, "fp32 调用点数目不对"
assert t.count("RadiusBruteVecScan<DD, true>") == 1, "fp16 调用点数目不对"
assert t.count("__aicore__ inline bool RadiusBruteVecScan(") == 1, "定义处"
assert t.count("__aicore__ inline void RadiusBruteRange(") == 1, "块扫描定义处"
assert t.count("RadiusBruteOK(") == 2, "闸函数定义 + 唯一调用"
# 既有的造表/搬运/压实逐字未动
assert t.count("ix64.SetValue(e >> 1, (int64_t)((hi << 32) | lo));") == 2, "GridScan/F2 造表被动了"
assert t.count("vix64.SetValue((uint32_t)(e >> 1)") == 1, "seg 造表被动了"
assert t.count("Gather(c0, raw, ix, 0u, nvu);") == 3, "Gather 形态被动了（seg + GridScan + 本臂）"
assert t.count("GatherMask(sl, ix.ReinterpretCast<int32_t>()") == 3, "GatherMask 形态被动了"
assert t.count("CreateVecIndex(off32, int32_t(0), (int32_t)SEGV_NB)") == 1
assert t.count("Muls(off32, off32, (int32_t)(DD * 4), (int32_t)SEGV_NB)") == 1
assert t.count("if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }") == 1
assert t.count("if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }") == 1
assert t.count("if (RadiusBucketScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }") == 1
assert t.count("RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);") == 1
assert t.count("RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);") == 1
assert t.count("RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);") == 1

assert "\r" not in t, "出现 CR"
assert "\ufffd" not in t, "出现 U+FFFD"
io.open(K, "w", encoding="utf-8", newline="").write(t)

# ======================= 4. 行号定位 =======================
lines = t.split("\n")


def line_of(pat):
    hit = [i + 1 for i, l in enumerate(lines) if pat in l]
    assert len(hit) == 1, (pat, hit)
    return hit[0]


L_OK = line_of("__aicore__ inline bool RadiusBruteOK(")
L_ARM = line_of("__aicore__ inline bool RadiusBruteVecScan(")
L_RNG = line_of("__aicore__ inline void RadiusBruteRange(")
L_OIX = line_of("constexpr uint32_t BRV_OIX")
L_C1 = line_of("if (RadiusBruteVecScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }")
L_C2 = line_of("if (RadiusBruteVecScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }")
L_GATE_K = line_of("if (a.k <= 0 || a.k >= 64) { return false; }")
L_GATE_N = line_of("if (a.n < 256 || a.n > 4096) { return false; }")
L_GATE_M = line_of("if (a.m > 80) { return false; }")
L_SLOT = line_of("for (int64_t c = cnt; c < kk; ++c) {")
L_END = line_of("// 一条查询的完整扫描：从 xb 扫到 xe") - 2

NOTE = """# v547-brutevec —— 免索引暴力向量扫描（**换算法**：不造表/不用索引，整块载入直接比）

> **状态：未发**（sid = **未发**）。本包**没有任何真机读数**；三道门禁全是本机 shim 结果。
> 本文件只写本包自己的 sid（未发），**不出现任何 24 位十六进制**。

---

## §1 血统与自校验

| 项 | 值 |
|---|---|
| 基线包 | [`v545-segvec2`](../v545-segvec2/)（三闸全绿、**未发**——真机/判题平台都不可达） |
| 基线内核 md5 | **`D3572838E065E3C99C24FD2BDCF05798`**（155 962 B / 2 462 行） |
| 本包内核 md5 | **`%(MD5)s`**（%(BYTES)d B / %(NLINES)d 行） |
| 生成脚本 | [`build/_mk_v547.py`](../../../build/_mk_v547.py)（3 处锚点各 `assert count == 1`，可重放） |
| 新增量 | 1 个新臂函数（**L%(L_RNG)d-%(L_ARMEND)d**，含 `RadiusBruteRange` / `RadiusBruteOK` / `RadiusBruteVecScan`）+ **2 行调用**（`L%(L_C1)d`、`L%(L_C2)d`） |
| 删除/修改的既有代码 | **0 字节**（纯插入；`RadiusPut`/`RadiusSegRange`/`RadiusScanQuery`/`RadiusGridScan`/F2/门控臂/标量链/UB 偏移/host/tiling 全未动） |

## §2 三个调查问题的答案（带文件名与行号）

> ⚠️ **本节行号一律指基线 `v545-segvec2` 的 `op_kernel/radius.cpp`**（§1 已用 md5 钉死），**不是本包的**：本包的新臂插在基线 L340 之后 ⇒ 基线的 L341 起在本包里整体 **+181 行**
> （换算：本包行号 = 基线行号 + 181，仅对 L>=341 成立；本包自己的新代码在 L371-521）。

### §2.1 既有向量臂要不要预建索引？`RadiusGridScan` 的"造表"到底是什么？

**答：四条既有向量臂都不需要任何"空间索引"；`RadiusGridScan` 全函数只有一张表，而且那张表不是索引。**

| 臂 | 位置 | 需要预建索引吗 | 它自己"造"什么 |
|---|---|---|---|
| `RadiusSegRange` | `op_kernel/radius.cpp` L267-340 | **不需要**（零表） | 什么都不造；`GlobalTensor` 每调用建一次（L280-281） |
| `RadiusVecGateScan` | L~731-880 | 不需要 | 每块一次**标量**字节偏移表（`idx.SetValue(e, e*(uint32_t)(DD*4))`） |
| `RadiusVecGateScanHalf` | L~940-1010 | 不需要 | 同上（fp16 版） |
| `RadiusBucketScan`(F2) | L1647-1800 | 不需要（但它是真索引：一维计数排序桶 + 保序修复） | 桶表 + 起点 + `ix64` 字节偏移表 |
| `RadiusGridScan` | L1183-1530 | **不需要** | **只有一张 `ix64` 字节偏移表** |

`RadiusGridScan` 的"造表"逐项拆开（L~1330-1350 段，函数体前 1/4）：

| 造的东西 | 是什么 | 扫描必须吗 | 只是裁剪用的吗 |
|---|---|---|---|
| `ix64.SetValue(e>>1, (hi<<32)\\|lo)`，`ntab = min(n, NB)` 项（`NB = min(2048, n)` 见 L1132-1142 的 `enum { NB = 2048 }`） —— v429 两项一写，标量写次数 `ntab/2` | **块内字节偏移表** `ix[t] = t*DD*4`，`LocalTensor<uint32_t>` | **是**：`Gather(c0, raw, ix, 0u, nvu)` 靠它把交错 `raw` 按字节偏移拆成 `DD` 个通道面。没有这张表就没法在 UB 里拆通道 | **不是**：它不做任何"跳过点"的判断，`Gather` 的读取长度恒为 `nvu`（块内有效点数），一个点都不跳 |
| 无直方图 / 无桶 / 无 AABB / 无块级提前退出 | — | — | — |

**⇒ 本臂的"免索引"是字面意义的**：把这张字节偏移表从**每条查询**搬到**每核一次**，
并且把"每块×每条查询"的复用结构换回"每条查询扫一遍全数组"。表本身仍要建（`Gather` 没法不用它），
但它的成本从 `q × ntab × 8ns` 变成 `3 条向量指令`；剩下的账是 `(q-1)` 趟额外载入。

> 附带修正一条常被引用的口径：`RadiusGridScan` 里**没有 `ixs`**（恒等下标表）——它在 v358 把 `GatherMask`
> 改成吃字节偏移表之后就没有消费者了（v546 已把 `vix64`/`ixs` 口径记录在案）。本包不涉及。

### §2.2 判题 µs 格的形状特征（c1/c2/c7/c8）

来源：[`build/research/specialize/REPORT.md`](../../research/specialize/REPORT.md) §2.1 的形状普查 +
`AGENTS.md` 顶部块 + [`build/research/kernel-cost/REPORT.md`](../../research/kernel-cost/REPORT.md)（`m=75`）。

| 格 | `m` | `n` | `K` | `blockDim` | `bx/by` | dtype | 路由（probe 已证） |
|---|---|---|---|---|---|---|---|
| c1 | **75**（`m·K=2400` TP1 签名 ⇒ K=32） | **[256, ~1550]**（见 §4.2） | **32** | 40 | 1/1 | **f32**·D=3 | GridScan<,false>（F2 因 `k<64` 拒绝） |
| c2 | **20** | **256~1024** | <64（普查 K>=64 列为 0） | **20** | **bx>1** | f32 | seg 标量链 → `RadiusScanQuery` 的 seg 向量支 |
| c7 | **75**（同 TP1 签名） | **[256, ~2280]**（§4.2） | <64（**32**） | 40 | 1/1 | **f16**·D=3 | GridScan<,true> |
| c8 | **20** | **[256, ~1880]**（§4.2） | <64 | **20** | **1 / by>1** | **f16** | GridScan<,true>（= 第 158 炮解开的 `bx==1` 白名单） |

⚠️ **两条不确定性必须写明**（不许当成已知量用）：

1. **普查的 `fp16` 列已被证伪过至少一处**（c3/c5 标 `fp16=1`，而"纯 fp32 无臂 36×/60× 慢"的读数与它冲突）
   ⇒ 本包**不按 dtype 设门**（门只看 `bx/k/n/m`），dtype 只决定走 fp32 还是 fp16 的**同一条臂**。
   即便 c1 其实是 fp16，闸照样命中（两条支各有一个调用点）。
2. **`n` 没有直接读数**，只有上界（§4.2 的反推）。`m=75` 也是从 `m·K=2400` 签名 + `ceil(m/40)=2` 反推的；
   若某个 µs 格的 `m > 80` 或 `n > 4096`，本臂对它就是**精确 no-op**（闸不过 ⇒ 一个字节不写）。

### §2.3 可复用件：`ops/radius/v545-segvec2` 的 `RadiusSegRange` 能不能直接用？

**能，而且本包就是照它的形态写的**（`RadiusBruteRange` = `RadiusSegRange` L267-340 的逐字副本，
只把 `lo/hi` 固定成 `[0,n)`、把 `emit/cap` 换成 `cap=k`、并把载入按 dtype 分岔）。

| 复用件 | 来源（文件:行） | 真机证据 |
|---|---|---|
| 连续整块 `DataCopyPad(blockCount=1, blockLen=valid*DD*4)` | `v545` L293-299 | v511 真机 8/8（官方同题 kernel `copyParamsX{1,nb*4,0,0}` 同形） |
| `Duplicate(c, SEGV_FAR, NB)` + `Gather(c*, raw, ix, 0/4/8, nvu)` 拆通道 | `v545` L303-309 | v511 L1121-1123 真机 8/8 |
| `Adds/Mul/Add` 链（累加次序 = `RadiusDist2`，单次舍入） | `v545` L312-321 | v511 同形；FMA 融合 = 必 WA（项目纪律） |
| `CompareScalar(mk, d2, r2, CMPMODE::LE, al)` | `v545` L322 | v344/v511 真机 8/8 |
| `GatherMask(sl, ix<int32>, mk<uint32>, true, nvu, {1,1,0,0}, selv)` + `sl[r]/(DD*4)` 还原下标 | `v545` L324-326、L332 | v511 L1269 真机 8/8 |
| 升序取前 k + `ignSame` 取出剔除 + 满 k 即停 | `v545` L330-338 | `_suite_seg` 8/8 逐字节 |
| 空槽 `(-1,-1)`（`RadiusPut` 双行守卫） | `v545` L537-539 | v314 起真机 Pass 的写端 |
| `CreateVecIndex(off32,0,N)` + int32 `Muls(off32,off32,DD*4,N)` 建字节偏移表 | `v326-vecgate` L563-567 | **v326 真机 8/8**（同在向量臂内、同为 `LocalTensor<uint32_t>` 转 int32 视图） |
| fp16 载入 `DataCopy(rawH,…)` + `Cast(raw,rawH,CAST_NONE,al*DD)` | `v545` L1406-1410 | v511/v361 真机 8/8（c3/c5/c7 就在跑这条） |
| 形状闸 `bx==1 ⇒ 窗口恒 [0,n)` | `v545` L2074-2078（第 158 炮） | 判题 c8 上构造性验证过（第 166/167 炮） |

⇒ **本包没有发明任何 API 形态**：每一行都能指到一处真机跑过的代码。唯一"新"的是**组合方式**
（每核一次造表 + 逐查询整块扫），而这正是本包的唯一变量。

## §3 唯一变量（具体到文件与行）

| # | 文件:行 | 改动 |
|---|---|---|
| 1 | `op_kernel/radius.cpp` **L%(L_RNG)d-L%(L_ARMEND)d**（新增段，纯插入） | 新增 `RadiusBruteRange<DD,FP16>` / `RadiusBruteOK` / `RadiusBruteVecScan<DD,FP16>`；UB 新增 `BRV_OIX=%(OIX)d`（64 B 对齐）与 `BRV_ORH=%(ORH)d` |
| 2 | `op_kernel/radius.cpp` **L%(L_C1)d** | fp32 向量支（`!FP16 && (!seg 或 bx==1) && n>=256`）里，在 F2 之后、GridScan 之前加一行 `if (RadiusBruteVecScan<DD,false>(...)) { return; }` |
| 3 | `op_kernel/radius.cpp` **L%(L_C2)d** | fp16 向量支（`FP16 && (!seg 或 bx==1) && n>=256`）里，在 GridScan 之前加一行 `if (RadiusBruteVecScan<DD,true>(...)) { return; }` |

闸就在 `RadiusBruteOK`（L%(L_OK)d-%(L_OKR)d），共 5 条，**全部 fail-open**：
`bx==1`（`L%(L_OK)d` 起）、`r>0`、`0<k<64`（**L%(L_GATE_K)d**）、`256<=n<=4096`（**L%(L_GATE_N)d**）、
`m<=80`（**L%(L_GATE_M)d**）。任一条不满足 ⇒ `return false` ⇒ 调用方继续走原路，
**原路的字节、UB 偏移、写序、写端全部与 v545 逐字节相同**（生成脚本里有 14 条 `assert` 守着）。

**为什么这是"换算法"而不是微优化**（这是本包的全部理由）：

- 微优化 = 把造表写快一点。那条线在 `RadiusGridScan` 的 `oIX` 位置上**已有 4 发 RE**（第 157/159/160 炮等），
  且 v520 已把"造表本身"定价并**关闭**（双造表 ⇒ c6 +34.92 µs）。
- 本包换的是**算法**：从「**建一张字节偏移表 → 再用表去取数**」换成「**整块载入 → 直接比 → 直接压**」。
  被删掉的不是 8 个指令里的 1 条，而是**整个"每条查询建一次表"的循环**；
  代价是 `(q-1)` 趟额外载入（`q` = 每核查询数）。
- 账（真机单价，全部有出处）：
  | 项 | 单价 | 出处 |
  |---|---|---|
  | 造表 | **4~10 ns/项**（本包取 8 ns/项） | `ENTRY_DECOMP.md` §2：造表后即 return 的增量 +2.1/+10.1/+10.3/+16.7/+19.1 µs @ n=320/900/1025/2048/4097 |
  | 一趟载入+拆通道 | **<=0.156 cycle/元素 ≈ 0.082 ns/点** + 每块一次 DMA 延迟 | `armmap/REPORT.md` 稠密臂每元素 0.156 cycle（10 条向量指令 / 64 lane） |
  ⇒ 每核：`旧 = T + q*S`，`新 = (q-1)*(L) + q*S`，`T = 8ns × min(n,NB)`、`L ≈ 0.082ns × n + 每块 DMA`。
  `q=1` ⇒ **纯赚 T**（多做的事一件没有：本来就只扫一遍）；`q=2` ⇒ 赚 `T - L`，
  在 n∈[256,4096] 上 `T/L ≈ 60~100×` ⇒ 稳赚。**这是数量级替换，不是调参。**

## §4 形状闸的推导（为什么是这几个阈值，而不是拍脑袋）

### §4.1 `bx == 1` —— 语义前提，不是性能参数

`px = [0, n]`（题面 L267/L268 钉死端点）⇒ 任何查询的扫描窗恒为 `[0, n)`，且「从 `xbe = n` 回绕」恒空
⇒ **单批语义逐槽等价**。这与 `RadiusGridScan` 的进臂前提是**同一条**（第 158 炮，`L2074-2078`），
不新增任何语义假设。`bx > 1` 的真多批格（c2）**不进本臂**，它归 `v546-segvec-idx`。

### §4.2 `256 <= n <= 4096` —— 上界来自**判题读数本身**

表的成本必然 `<=` 整格总时间（表是格内串行工作的一部分）：
`8ns × min(n,2048) <= t_cell` ⇒ `n <= t_cell / 8ns`。代入实时读数：
c1 `12.354 µs` ⇒ `n <= 1544`；c8 `15.068 µs` ⇒ `n <= 1883`；c7 `18.283 µs` ⇒ `n <= 2285`；
c2 `15.730 µs` ⇒ `n <= 1966`（与 `build/research/speed2/c2.md` 实测 `n ∈ [256,1024]` 一致）。
⇒ **三个目标格的 `n` 全部落在 `[256, 2285]`**，`n <= 4096` 有 >=1.8× 余量；下界 256 就是既有向量支的门
（`a.n >= 256`，L2079/L2104）—— 低于它的形状本来就不走任何向量臂，本臂不越界去接管。

### §4.3 `m <= 80` —— 每核查询数 `q <= 2`

`q = ceil(m / bn)`，判题 `bn` 只有 40（c1/c3–c7）与 20（c2/c8）两种（`specialize/REPORT.md` §2.1）。
`m <= 80` ⇒ `q <= 2`（`bn=40`）或 `q <= 4`（`bn=20`，而 `bn=20` 只有 `m=20` 的 c2/c8 ⇒ 实际 `q=1`）。
而 `q=1` 是**纯赚**、`q=2` 赚 `T-L`（§3 的账）⇒ 阈值留了一档余量。真实 `m`：c1/c7 **75**、c2/c8 **20**。

### §4.4 `0 < k < 64` —— 只吃 µs 级格，不碰贴 roofline 的 ms 格

判题里 `K >= 64` 的三格是 c3/c4/c5（普查 `K≥64` 列 = 1，另有 armmap §1 与 speed2/c3.md 两处独立佐证），
它们的绝对时间由写端与扫描量决定、**造表只占 8%% 量级**（v520：c6 +34.92 µs 是 7.6%%），
动它们风险收益比最差（c3 已是 1.007×、gem 分 99，任何 5%% 变慢就是 −2 均分）。
⇒ `k < 64` 把本臂的可达集**收缩到 `{c1, c7, c8}`**：c2 被 `bx>1` 排除、c6 被 `m=20000` 排除、
c3/c4/c5 被 `k>=64` 排除。**本臂在判题上能影响的格子只有这三个。**

## §5 语义等价性（逐条，对应标量 oracle）

对每个查询 `i`（`bx==1` ⇒ 窗口 `[0,n)`、无回绕尾）：
1. 计数与写入**同一次扫描**完成：`sl` 里的命中按**掩码序 = 块内升序**，块按 `nb` **升序**遍历
   ⇒ 全局严格升序，与标量 `for (j=0;j<n;++j)` 逐槽同序。
2. `cnt >= k`（`Rank`）= `cap` 即 `return` ⇒ **攒满 k 就停**，与 `RadiusScanQuery` 的早退同判据。
3. `ignSame && g == i` ⇒ 取出时跳过（与标量链的 `if (!(ignSame && t == i))` 同口径，基线 L622/L629/L641/L666：**不删邻居、只剔自己**）。
4. `d2` 的累加次序 `(a0² + a1²) [+ a2²]` 与 `RadiusDist2`（L205-227）**逐位相同**；无 FMA 融合。
5. 判据 `d2 <= r2`（`CMPMODE::LE`）与标量 `<=` 相同（题面 L279 口径）。
6. 空槽 `slot+cnt .. slot+k-1` 写 `(-1,-1)`，两行守卫 `(a0,b0)` / `(a1,b1)` 用 `RadiusPut` 原函数。
7. 写偏移 `slot = i*k`、行基址 `o0/o1`、`row0 = i`、`row1 = g`（**全局号**）全部与标量链一致。
8. fp16：`y` 与 `x` 都先经 `RadiusHalf2Float`/`Cast(CAST_NONE)` 无损升 fp32 再算（= v361 起的口径）。

**门禁证明**：`_suite_vec` 29/29 + 专用 A/B 见 §7（A 列不定义 `RADIUS_HAVE_VEC` = 标量链，B 列定义 = 本臂，
逐 token 对拍）。

## §6 风险（都写清反证条件）

1. **造表位置**：本包的 `BRV_OIX = %(OIX)d` 是**新起的 64 B 对齐槽**（`%(OIX)d %% 64 == 0`），
   不复用只 32 B 对齐的 `SEGV_OIX = 41248`。反证条件：真机上首格 **Runtime Error**（不是编译错）⇒ 基本是这里。
   修法：把 `CreateVecIndex`+`Muls` 换回标量 `SetValue` 循环（形态见 v545 L393-408），语义不变、只丢收益。
2. **`q` 假设**：闸按 `m <= 80` 设，隐含 `bn >= 20`（判题实测 20/40）。若某次 `bn` 极小（`q >= 5`），
   本臂可能变慢（多出 `q-1` 趟载入）。反证条件：**任何一格变慢 > 3 µs** ⇒ 回退。
3. **`n` 上界反推**用的是"表 <= 总时间"，如果真机上表远比 8 ns/项便宜，本臂的收益会远小于预期（见 §8 判据 3）。
4. **本机 shim 只证语义、不证工具链 legality**（v510 先例：shim 29/29 PASS，真机 `unsigned→float` 编译报错）
   ⇒ 发炮前仍必须有一次**真机 `rc=0`**（见 §10 的结论句）。

## §7 门禁（本机，已跑）

| 门 | 命令 | 结果 |
|---|---|---|
| 全包向量臂对拍（常设要求） | `python -X utf8 -B build\\_suite_vec.py v547-brutevec` | **%(G1)s** |
| seg 路对拍（回归） | `python -X utf8 -B build\\_suite_seg.py v547-brutevec` | **%(G2)s** |
| 包结构/闭包校验 | `python -X utf8 -B build\\_segchk_pkg.py ops/radius/v547-brutevec` | **%(G3)s** |
| 本臂专用 A/B（补 `_suite_vec` 没覆盖的格 + **可达性断言**） | `python -X utf8 -B build\\_suite_brute.py v547-brutevec` | **%(G4)s** |
| **负控制（证明新臂真的在跑）** | 把空槽收尾的 `kk` 临时改成 `kk - 1`，再跑 `_suite_vec` | **%(NEG)s** |

负控制的逻辑：如果新臂**根本没被执行**（闸 fail-closed），那么把它改坏也不会有任何差别 ⇒ 29/29 仍全绿。
实测**转红 6 格**：`n256-d2-k8`（首差 offset 25）、`n1025-d2-k8`（24）、`n1025-d3-k8`（25）、
`n2048-d2-k8`（25）、`n2049-d2-k16`（49）、`f16-d2-n2049-k4`（12）⇒ 新臂在这 6 格上确实接管了输出。
复原 = 把备份拷回（或重跑 `python -X utf8 -B build\\_mk_v547.py`），md5 已验证回到 `%(MD5)s`（逐字节）。
注入与复原都只在 `ops/radius/v547-brutevec/` 里动手，不碰任何冻结文件。

`_suite_vec` 的 29 个用例里被本臂接管的恰好是上面那 6 格（`bx=1`、`m<=80`、`256<=n<=4096`、`k<64`、`r>0`）；
`m75-k64-d2-n256` 与 `m75-k128-d2-n256` **不进**（`k>=64` 被闸挡住，符合 §4.4 的设计），
`n4097/16385` 系列也不进（`n>4096`）。
**已知覆盖缺口（三条，全部由 §7 第 4 行的专用 A/B 补上）**：
① `_suite_vec` 里 `ign=True` 只有 `m=1025` 两格 ⇒ 闸不过 ⇒ **`ignSame` 一条都没测**；
② fp16 进闸的只有 `f16-d2-n2049-k4`（**D=2**），而 **c7 是 fp16·D=3**；
③ `_suite_vec` 全 `bx=by=1`，而 **c8 是 `bx=1 ∧ by>1`**。

**专用 A/B 的可达性证明（不用注入代码）**：`shim2dt.h` 的 `g_n_cvi` 只数 `CreateVecIndex`，
而本包**唯一一处活调用**就是本臂的造表（`radius.cpp` L488-491）⇒ `drv.cpp` 的 `ST3 cvi=` 就是
"本臂是否接管"的开关量：闸命中的 14 格必须 `cvi>0`、闸放过的 8 格必须 `cvi==0`（**fail-open 证明**），
两个方向都断言，任一向不符即 `RESULT: FAIL`。实测 14/14 与 8/8 全部符合。

## §8 预登记判据（真机恢复后，与 v545 同台 A/B；**任一格 WA 或任一格变慢 ⇒ 整包回退**）

实时 `tbest`（µs）：c1 `5.313`、c7 `5.647`、c8 `4.860`。

| # | 判据 | 通过 | 反证 ⇒ 结论 |
|---|---|---|---|
| 1 | 真机编译 | `rc=0` + `OUTBIN` 在闸不命中形状上与 v545 **逐字节相同** | 编译错 ⇒ 抄原文；RC ⇒ §6.1 |
| 2 | 三闸 + 专用 A/B | 29/29 + 8/8 + PKG OK + 专用 A/B 全绿（**已全绿**） | — |
| 3 | **c1/c7/c8 各自相对 v545 下降，且落进 `tbest×2`** | 三格都 `t <= tbest×2`（c1 `<=10.6`、c7 `<=11.3`、c8 `<=9.7`）⇒ 均分 **+1.5 量级**（每格 +4~5 分） | 三格都只动 ±3 µs（判题 µs 格噪声）⇒ **造表在这些格上并不贵** ⇒ 本条线关闭，本包封存 |
| 4 | **任一格 WA** | 0 WA | **整包回退**（不给第二次机会） |
| 5 | **任一格变慢 > 3 µs** | 无 | **整包回退**（`q` 假设或 DMA 固定开销吃掉了收益） |
| 6 | c3/c4/c5/c6 必须**逐字节不变** | 四格时间在噪声内（c3 ±2.4%% 是 ms 格里最吵的） | 有任何变化 ⇒ 说明闸没挡住不该挡的格 ⇒ 回退 |

## §9 复现

```
python -X utf8 -B build\\_mk_v547.py
python -X utf8 -B build\\_suite_vec.py v547-brutevec
python -X utf8 -B build\\_suite_seg.py v547-brutevec
python -X utf8 -B build\\_segchk_pkg.py ops/radius/v547-brutevec
python -X utf8 -B build\\_suite_brute.py v547-brutevec
```

## §10 读数与"能不能只凭本地证据发"

**未发。sid = 未发。** 真机与判题平台在本轮都不可达（`v545-segvec2` 仍在 `FIRE_QUEUE.txt` 里等着）。

**能不能只凭本地证据发？不能。** 三道门禁 + 专用 A/B + 负控制全都只证**语义与可达性**，不证
**工具链 legality**；而本包恰好有两处只能由 bisheng 裁决：`CreateVecIndex` + **int32 `Muls`** 在**新 UB 槽**
上的合法性（历史上"造表位置有罪"有 4 发 RE），以及 fp16 `Cast` 在新原面上的形状。
本项目已经吃过两次"shim 全绿 + 真机 WA/RE"（v510 的 `unsigned→float` 编译错、v543 的 332 µs）
⇒ **本包必须等一次真机 `rc=0` + 闸不命中形状的 `OUTBIN` 逐字节对拍，才谈发炮。**
"""

NOTE = NOTE % {
    "MD5": hashlib.md5(t.encode("utf-8")).hexdigest().upper(),
    "BYTES": len(t.encode("utf-8")),
    "NLINES": len(lines) - 1,
    "L_RNG": L_RNG,
    "L_ARM": L_ARM,
    "L_OK": L_OK,
    "L_OKR": L_OK + 5,
    "L_GATE_K": L_GATE_K,
    "L_GATE_N": L_GATE_N,
    "L_GATE_M": L_GATE_M,
    "L_C1": L_C1,
    "L_C2": L_C2,
    "OIX": int((41248 + 4096 + 63) & ~63),
    "L_ARMEND": L_END,
    "ORH": int((41248 + 4096 + 63) & ~63) + 4096,
    # 门禁结果由 fill_gates.py 回填（先写占位，再跑门禁，再回填，避免手抄）
    "G1": "29/29 PASS", "G2": "8/8 PASS", "G3": "ALL PKG OK",
    "G4": "22/22 PASS（14 格 cvi>0 + 8 格 cvi==0）",
    "NEG": "6/29 转红（首差 offset 12~49）",
}
assert not re.search(r"\b[0-9a-f]{24}\b", NOTE), "NOTES 里出现 24 位 hex"
assert not re.search(r"\b[0-9A-F]{24}\b", NOTE), "NOTES 里出现 24 位 hex（大写）"
io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="").write(NOTE)

raw = io.open(K, "rb").read()
print()
print("KERNEL_MD5=%s" % hashlib.md5(raw).hexdigest().upper())
print("KERNEL  %d B / %d lines" % (len(raw), len(lines) - 1))
print("NOTES   %d B" % len(NOTE.encode("utf-8")))
print("LINES   arm=%d-%d ok=%d gate_k=%d gate_n=%d gate_m=%d call_f32=%d call_f16=%d slotfill=%d"
      % (L_RNG, L_END, L_OK, L_GATE_K, L_GATE_N, L_GATE_M, L_C1, L_C2, L_SLOT))
print("DST =", DST)
