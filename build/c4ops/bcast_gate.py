# -*- coding: utf-8 -*-
"""v2444-c4bcast 专用门禁驱动：给冻结 shim **只在内存里**补 `Brcb` 与带 `BinaryRepeatParams` 的 `Add`。

为什么需要它：本仓冻结 shim（`build/research/2dtile/shim2dt.h` + `build/v2202_suite/shim_sort.h`）
不含这两个 Level-0 原语，而 v2444 的唯一变量正是用它们折叠 `nb` 条 `Adds`。
冻结文件一个字节都不改：`run_suite.SHIMBASE` 是模块级字符串，`build_exe()` 在调用时读它 ⇒
本脚本在 import 之后、编译之前把补丁拼上去（与 `build/laneprobe.py::patch_shim` 同一手法）。

用法：
  python -B build/c4ops/bcast_gate.py <包名> suite     # 34/34 全量对拍（run_suite）
  python -B build/c4ops/bcast_gate.py <包名> bn40      # 判题拓扑 bn=40，c4/c6 两行
  python -B build/c4ops/bcast_gate.py <包名> nqbug     # nqbug_probe --full

语义模型（逐字对应 CANN Level-0 文档语义，用于本地求值，不用于性能）：
  `Brcb(dst, src, repeatTimes, {dstBlkStride, dstRepStride})`
     每个 repeat 吃 8 个源元素；源元素 g（0..7）铺成 **连续 8 lane** = 1 块；
     `dstBlkStride` = 块与块之间的步长（单位 32 B 块），`dstRepStride` = repeat 之间的步长。
  `Add(dst, a, b, mask, repeatTimes, {dstBlk, s0Blk, s1Blk, dstRep, s0Rep, s1Rep})`
     每个 repeat 覆盖 64 lane（8 块 × 8 lane）；lane 地址 = base*block + lane，
     `mask` 的 bit i 控制本 repeat 的第 i 个 lane（本包只用全 64 lane ⇒ mask = 0xFFFF...F）。
     步长单位同样是 **32 B 块 = 8 个 fp32**。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))

import run_suite as RS  # noqa: E402

BCAST = r'''

// ===================== [v2444-c4bcast] 门禁补丁：Brcb + stride-Add =====================
// 只在本脚本的内存 TU 里生效；冻结 shim 不动。
namespace AscendC {

struct BrcbRepeatParams {
    uint8_t dstBlkStride;
    uint8_t dstRepStride;
};

struct BinaryRepeatParams {
    uint8_t dstBlkStride;
    uint8_t src0BlkStride;
    uint8_t src1BlkStride;
    uint8_t dstRepStride;
    uint8_t src0RepStride;
    uint8_t src1RepStride;
};

// 一个 repeat：8 个源元素 → 每个铺成连续 8 lane（1 块 = 8 个 fp32 = 32 B）
template <typename T>
inline void Brcb(const LocalTensor<T> &dst, const LocalTensor<T> &src, uint8_t repeatTimes,
                 const BrcbRepeatParams &p) {
    ++g_n_vec;
    for (uint32_t r = 0; r < (uint32_t)repeatTimes; ++r) {
        for (uint32_t g = 0; g < 8u; ++g) {
            const T v = src.p[r * 8u + g];
            const uint32_t base = (r * (uint32_t)p.dstRepStride + g * (uint32_t)p.dstBlkStride) * 8u;
            for (uint32_t l = 0; l < 8u; ++l) { dst.p[base + l] = v; }
        }
    }
}

template <typename T>
inline void Add(const LocalTensor<T> &dst, const LocalTensor<T> &a, const LocalTensor<T> &b,
                uint64_t mask, uint8_t repeatTimes, const BinaryRepeatParams &p) {
    ++g_n_vec;
    for (uint32_t r = 0; r < (uint32_t)repeatTimes; ++r) {
        for (uint32_t blk = 0; blk < 8u; ++blk) {
            const uint32_t db = r * (uint32_t)p.dstRepStride + blk * (uint32_t)p.dstBlkStride;
            const uint32_t ab = r * (uint32_t)p.src0RepStride + blk * (uint32_t)p.src0BlkStride;
            const uint32_t bb = r * (uint32_t)p.src1RepStride + blk * (uint32_t)p.src1BlkStride;
            for (uint32_t l = 0; l < 8u; ++l) {
                if (((mask >> (blk * 8u + l)) & 1ull) == 0ull) { continue; }
                dst.p[db * 8u + l] = a.p[ab * 8u + l] + b.p[bb * 8u + l];
            }
        }
    }
}

}  // namespace AscendC
'''

assert 'Brcb' not in RS.SHIMBASE, 'SHIMBASE 里已经有 Brcb 了，别重复补'
RS.SHIMBASE = RS.SHIMBASE + BCAST


def main(argv):
    if len(argv) < 3:
        raise SystemExit('用法: python -B build/c4ops/bcast_gate.py <包名> suite|bn40|nqbug')
    pkg, mode = argv[1], argv[2]
    print('[bcast_gate] 包=%s  模式=%s  shim 补丁=%d B' % (pkg, mode, len(BCAST)))
    if mode == 'suite':
        return RS.main(['run_suite.py', pkg])
    if mode == 'bn40':
        sys.argv = ['real_shape_bn40.py', pkg]
        import real_shape_bn40 as B  # noqa: E402
        return B.main()
    if mode == 'nqbug':
        import nqbug_probe as N  # noqa: E402
        return N.main(['nqbug_probe.py', '--full', pkg])
    raise SystemExit('未知模式: %s' % mode)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
