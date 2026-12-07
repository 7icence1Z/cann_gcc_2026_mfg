# -*- coding: utf-8 -*-
# ⛔⛔ 不要直接把本脚本的产物拿去提交（2026-12-06 结论）：
#   `pairMode` 的相邻对求和用的是 `PairReduceSum`，离线文档无签名/无语义 ⇒ 自造 3-op 版本实测
#   **不 bit-exact**（`build/v2610/pairgate.py`：bn=8/20 共 6 行 golden FAIL，假阳性+假阴性同时出现）。
#   经济性也只有 +0.15~0.24 均分（< +0.5 发炮门）。⇒ 现役包体已回退为父包等价体，详见
#   `build/v2610/REPORT.md` 与 `ops/radius/v2610-us4-launch/NOTES.md`。本脚本保留仅作可复现脚手架。
# [v2610-us4-launch] 生成器：从 v2605-us4-break5 整目录复制，再按**唯一锚点**注入唯一变量。
#   唯一变量 = `DD == 2` 的交错域距离（`v2194`/`v2196` 的形态，但把落点从 `c0`(2048 float) 换成
#   独占的 16 KB `p2`(4096 float) ⇒ 闸从 `nvu <= 1024` 抬到 `al <= 2048`，判题 n=2048 才进得去）。
#   只改 op_kernel/radius.cpp。改完必须跑 build/v2610_size.py 把四文件总量压回 < 386000 B。
import io
import os
import shutil
import hashlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2605-us4-break5')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2610-us4-launch')
K = os.path.join(DST, 'op_kernel', 'radius.cpp')


def rep(txt, old, new, tag):
    n = txt.count(old)
    assert n == 1, 'ANCHOR %s hit %d (expect 1)' % (tag, n)
    return txt.replace(old, new)


if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

txt = io.open(K, encoding='utf-8', newline='').read()
assert '\r' not in txt, 'CR in source'

# ---------------------------------------------------------------- E1: UB 常量
E1_OLD = """    constexpr uint32_t NBM   = 6144u;                      // [v2548] 加宽批 lane / bit 容量
    constexpr uint32_t oMKB  = uEnd;                       // [v2548] 768 B (6144 bit)
    constexpr uint32_t uEnd2 = oMKB + NBM / 8u;            // [v2548] 166784 B = 162.9 KB
"""
E1_NEW = E1_OLD + """    //   ===== [v2610-us4-launch · 唯一变量] 交错域距离的两块独占缓冲（加在所有人之后 ⇒ 旧 offset 一个不动）=====
    //     `p2`    = 4096 float = 16 KB：`raw - qpair` 的整段落点（`pairMode` 需 `2*al <= 4096` lane）
    //     `qpair` = 32 float = 128 B：[qx,qy] × rem(<=4)，广播 `Sub` 的 `src1`（两个 stride 都是 0）
    constexpr uint32_t oP2   = uEnd2;                      // [v2610] 16 KB
    constexpr uint32_t oQP   = oP2 + 16384u;               // [v2610] 128 B
    constexpr uint32_t uEnd3 = oQP + 128u;                 // [v2610] 183296 B = 179.0 KB
    static_assert(uEnd3 <= 188u * 1024u, "v2610: pairMode 缓冲越 188 KB");
    static_assert((oP2 & 31u) == 0u, "v2610: p2 必须 32 B 对齐");
    static_assert((oQP & 31u) == 0u, "v2610: qpair 必须 32 B 对齐");
"""
txt = rep(txt, E1_OLD, E1_NEW, 'E1')

# ---------------------------------------------------------------- E2: pairMode 谓词
E2_OLD = """    constexpr float negSt  = -(float)(DD * 4);           // [v2561] 空槽毒值（-st ⇒ × 1/st 逐位 -1.0f）
"""
E2_NEW = E2_OLD + """    //   ===== [v2610-us4-launch · 唯一变量] `DD == 2` 走**交错域**距离，不再解交错 =====
    //   继承 `v2196-c2c8-bcastsub` 的算术与门（`DD==2 ∧ kk∈{4,8}`），只换两件事：
    //     ① 落点从 `c0`(2048 float) 换成独占 `p2`(4096 float) ⇒ 闸从 `nvu <= 1024` 抬到 `al <= 2048`。
    //        `v2196/NOTES.md` §4 的 A/B 里 `c2-n2048-sp` 是 **gate OFF**（`nvu > 1024`）⇒ 判题 n=2048 全进不去。
    //     ② 毒尾从"解交错之后毒 `c0/c1`"改成"解交错之前毒 `raw[2n, 2al)`"（`nvu == n`，逐 lane 等价）。
    //   为什么算"前处理"：`DD==2` 的 2 条 `GatherMask` + 2 条掩码 `Duplicate` + 毒尾是**每核一次**的 prep；
    //     机身那 5 条链换成 3 条，按 lane 计**等值**（`Sub`/`Mul` 各 `2*al` lane = 2 条 `Adds`），见 NOTES §3。
    //   ⚠️ `DD == 3` 不进：3 lane 归约无法用一次 2 路 `PairReduceSum` 表达（硬凑要 1 lane 偏移视图 = 32 B 红线）
    //      ⇒ c1/c7 一格都不动。
    const bool pairMode = (DD == 2) && (al <= 2048u) && ((kk == 4) || (kk == 8)) && (!segA);
"""
txt = rep(txt, E2_OLD, E2_NEW, 'E2')

# ---------------------------------------------------------------- E3: 掩码 Duplicate 跳过
E3_OLD = """    if constexpr (DD == 2) {
        const uint32_t nwtot = 128u;                 // 与下方同名常量逐字一致
        Duplicate(pmsk, (int32_t)0x55555555, (int32_t)nwtot);          // p=0：偶 lane
        Duplicate(pmsk[nwtot], (int32_t)0xAAAAAAAA, (int32_t)nwtot);   // p=1：奇 lane
    }
"""
E3_NEW = """    if constexpr (DD == 2) {
        //   [v2610] `pairMode` 下没有 `GatherMask` 读 `pmsk` ⇒ 两条 `Duplicate` 整块跳过（prep 净删）
        if (!pairMode) {
        const uint32_t nwtot = 128u;                 // 与下方同名常量逐字一致
        Duplicate(pmsk, (int32_t)0x55555555, (int32_t)nwtot);          // p=0：偶 lane
        Duplicate(pmsk[nwtot], (int32_t)0xAAAAAAAA, (int32_t)nwtot);   // p=1：奇 lane
        }
    }
"""
txt = rep(txt, E3_OLD, E3_NEW, 'E3')

# ---------------------------------------------------------------- E4: 解交错开括号
E4_OLD = """    if constexpr (DD == 2) {
        const uint32_t nwtot = 128u;                     // 128 字 = 4096 lane >= n*DD <= 2048*2
"""
E4_NEW = """    if constexpr (DD == 2) {
        //   [v2610] `pairMode`：整段解交错（2 条 `GatherMask` + 毒尾）消失，只毒 `raw`（见下）
        if (!pairMode) {
        const uint32_t nwtot = 128u;                     // 128 字 = 4096 lane >= n*DD <= 2048*2
"""
txt = rep(txt, E4_OLD, E4_NEW, 'E4')

# ---------------------------------------------------------------- E5: 解交错闭括号 + 新毒尾
E5_OLD = """            PipeBarrier<PIPE_V>();
        }
    } else {
        const uint32_t pf  = (nvu / 64u) * 64u;
"""
E5_NEW = """            PipeBarrier<PIPE_V>();
        }
        } else {
            //   [v2610] 交错域毒尾：旧路毒解交错后的 `c0/c1[n, al)`，新路毒 `raw[2n, 2al)` 同一批点
            //     ⇒ `d2[j] = (GRID_FAR-qx)^2 + (GRID_FAR-qy)^2`（溢出成 `inf` 亦可）> `r2` ⇒ 掩码逐位等价。
            const uint32_t pn = (uint32_t)(2 * n);
            const uint32_t pe = 2u * al;
            if (pn < pe) {
                Duplicate(raw[pn], GRID_FAR, (int32_t)(pe - pn));
                PipeBarrier<PIPE_V>();
            }
        }
    } else {
        const uint32_t pf  = (nvu / 64u) * 64u;
"""
txt = rep(txt, E5_OLD, E5_NEW, 'E5')

# ---------------------------------------------------------------- E6: 张量声明
E6_OLD = """    LocalTensor<float>    tt   (TPosition::VECCALC, bigB ? oRAW : oTT, bigB ? NBM : NBB);
"""
E6_NEW = E6_OLD + """    //   [v2610] 交错域距离缓冲（只有 `pairMode` 读写；其它格只是两条常量地址 ⇒ 零 offset 变化）
    LocalTensor<float>    p2   (TPosition::VECCALC, oP2, 4096u);
    LocalTensor<float>    qpair(TPosition::VECCALC, oQP, 32u);
"""
txt = rep(txt, E6_OLD, E6_NEW, 'E6')

# ---------------------------------------------------------------- E7: 机身分支
E7_OLD = """        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(d2, d2, d2, (uint32_t)tl);
        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(tt, tt, tt, (uint32_t)tl);
        PipeBarrier<PIPE_V>();
        Add(d2, d2, tt, (uint32_t)tl);
"""
E7_NEW = """        if (pairMode) {
            //   ===== [v2610] 交错域：广播 `Sub` → `Mul` → `PairReduceSum`，每查询 3 条 =====
            //   语义见文件头 `#if defined(FPGATE_LAND)` 的补桩注释（真机走 CANN 原生实现）。
            SetFlag<HardEvent::V_S>(0);                  // V(上一批 Sub 读 qpair) → S(本批覆写)
            WaitFlag<HardEvent::V_S>(0);
            for (int32_t t = 0; t < rem; ++t) {
                const uint32_t qo = (uint32_t)(t * 8);
                qpair.SetValue(qo,      yy0[t]);
                qpair.SetValue(qo + 1u, yy1[t]);
            }
            SetFlag<HardEvent::S_V>(0);                  // 全批只此 1 道 S→V
            WaitFlag<HardEvent::S_V>(0);
            for (int32_t t = 0; t < rem; ++t) {
                Sub(p2, raw, qpair[t * 8], (uint64_t)64, (uint8_t)(al >> 5u), {1, 1, 0, 8, 8, 0});
                PipeBarrier<PIPE_V>();
                Mul(p2, p2, p2, (uint32_t)(2u * al));
                PipeBarrier<PIPE_V>();
                PairReduceSum<float>(d2[t * asw], p2, (int32_t)(al >> 5u), 64, 1, 1, 8);
                PipeBarrier<PIPE_V>();
            }
        } else {
        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(d2, d2, d2, (uint32_t)tl);
        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(tt, tt, tt, (uint32_t)tl);
        PipeBarrier<PIPE_V>();
        Add(d2, d2, tt, (uint32_t)tl);
        }
"""
txt = rep(txt, E7_OLD, E7_NEW, 'E7')

# ---------------------------------------------------------------- E8: 本机补桩
E8_OLD = """#ifdef RADIUS_HAVE_VEC
template <int DD, bool FP16>
__aicore__ inline bool RadiusSmallDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
"""
E8_NEW = """#ifdef RADIUS_HAVE_VEC
// ===== [v2610-us4-launch · 本机门禁补桩] 广播 `Sub`(6 参) 与 `PairReduceSum` 的精确语义 =====
//   真机编不到这里：`FPGATE_LAND` 只有本地门禁 TU 定义（`build/v2202_suite/run_suite.py` L220/L273）。
//   ① 必须在 `RadiusSmallDirect` **之前**：`d2`/`p2` 是非依赖类型 ⇒ 名字查找发生在模板定义处。
//   ② `PairReduceSum` 语义照 CANN 910beta3：`dst[r*32+i] = src[r*8blk + 2i] + src[r*8blk + 2i+1]`，
//      `dstRepStride` 单位 128 B、`srcRepStride` 单位 32 B ⇒ `dstRepStride = 1` 时输出**连续**。
//      真机先例（**已提交的算子**，逐字）：`build/elecops/ref/swiglu_.../swiglu_short_vector.h:32`
//        `PairReduceSum<float>(z, bs, rows, 64, 1, 1, 8);`
//   ③ 广播 `Sub` = `Sub(dst, src0, src1, mask, repeatTimes, repeatParams)`，`src1` 两个 stride 都 0
//      ⇒ 每 8 lane 复用同一 32 B 块 = `[qx,qy,qx,qy,...]` 循环。
#if defined(FPGATE_LAND)
namespace AscendC {
struct BinaryRepeatParams {
    uint8_t dstBlkStride;
    uint8_t src0BlkStride;
    uint8_t src1BlkStride;
    uint8_t dstRepStride;
    uint8_t src0RepStride;
    uint8_t src1RepStride;
};

template <typename T>
inline void PairReduceSum(LocalTensor<T> dst, const LocalTensor<T> &src,
                          int32_t repeatTime, int32_t mask, int32_t dstRepStride,
                          int32_t srcBlkStride, int32_t srcRepStride) {
    (void)srcBlkStride;
    const int32_t per = (mask < 64) ? mask : 64;
    for (int32_t r = 0; r < repeatTime; ++r) {
        const T *s = src.p + (int64_t)r * (int64_t)srcRepStride * 8;
        T *d = dst.p + (int64_t)r * (int64_t)dstRepStride * 32;
        for (int32_t i = 0; i < per / 2; ++i) { d[i] = (T)(s[2 * i] + s[2 * i + 1]); }
    }
}

template <typename T>
inline void Sub(LocalTensor<T> dst, const LocalTensor<T> &src0, const LocalTensor<T> &src1,
                uint64_t mask, uint8_t repeatTimes, const BinaryRepeatParams &rp) {
    const int32_t per = (mask < 64u) ? (int32_t)mask : 64;
    for (int32_t r = 0; r < (int32_t)repeatTimes; ++r) {
        for (int32_t i = 0; i < per; ++i) {
            const int32_t b    = i >> 3;
            const int32_t lane = i & 7;
            const int64_t dOff = (int64_t)r * rp.dstRepStride  * 8 + (int64_t)b * rp.dstBlkStride  * 8 + lane;
            const int64_t aOff = (int64_t)r * rp.src0RepStride * 8 + (int64_t)b * rp.src0BlkStride * 8 + lane;
            const int64_t bOff = (int64_t)r * rp.src1RepStride * 8 + (int64_t)b * rp.src1BlkStride * 8 + lane;
            dst.p[dOff] = (T)(src0.p[aOff] - src1.p[bOff]);
        }
    }
}
}
#endif

template <int DD, bool FP16>
__aicore__ inline bool RadiusSmallDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
"""
txt = rep(txt, E8_OLD, E8_NEW, 'E8')

with io.open(K, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)

print('=== written %s' % os.path.relpath(K, ROOT))
tot = 0
for rel in ['op_host/radius.cpp', 'op_kernel/radius.cpp',
            'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']:
    p = os.path.join(DST, rel.replace('/', os.sep))
    raw = open(p, 'rb').read()
    tot += len(raw)
    print('  %-30s %8d  CRLF=%d  BOM=%s  md5=%s' % (
        rel, len(raw), raw.count(b'\r\n'), raw[:3] == b'\xef\xbb\xbf',
        hashlib.md5(raw).hexdigest()[:12]))
print('TOTAL = %d  (limit 386000)  margin = %d' % (tot, 386000 - tot))
