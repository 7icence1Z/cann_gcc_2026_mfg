// =====================================================================
// [verify_us4 专用] Sort 族空桩 —— **只用于让 `RADIUS_HAVE_VEC` 列编过**。
//
// 为什么需要：`build/research/2dtile/shim2dt.h`（冻结区）从来没实现过
//   `Sort32` / `MrgSortSrcList` / `MrgSort`。父包 v2571-yub 的 B 列在 shim 下
//   **逐字复现同一批 "not declared in this scope"** ⇒ 这是脚手架的历史缺口，
//   不是本包引入的。我不改冻结区的 shim，只在本目录补一层空桩。
//
// ⚠️ 语义警告：这些是**空实现**，排序结果恒为 0。凡是走 `Sort32` / `MrgSort`
//   的腿（`RadiusQueryCells` 的格首排池、`RadiusGlobalCSR` 的段排序），在这里跑出来的
//   字节**没有语义**。所以本桩只允许用于 **`-c` 编译检查**，
//   **绝不允许**拿它跑 A/B 逐字节对拍（那样的 A==B 或 A!=B 都不能下结论）。
//   真正的排序语义验证在真机（判题/910B3）上做。
// =====================================================================
#ifndef VERIFY_US4_SORT_STUB_H
#define VERIFY_US4_SORT_STUB_H

// shim2dt.h 的 `HardEvent` 枚举**没有** `MTE2_S`（父包 v2571-yub 的 L2649/L2650 就在用，
// 逐字同缺 ⇒ 又一次脚手架缺口，不是本包引入）。这里只做词法替换让它编过；
// 编译检查只看类型与语法，硬事件对的含义在这里不参与任何语义。
#define MTE2_S MTE2_V

namespace AscendC {

// 源列表：真机形态是 4 个 64-lane 段的首地址。空桩只保留构造形态。
template <typename T>
struct MrgSortSrcList {
    template <typename A, typename B, typename C, typename D>
    MrgSortSrcList(A &&, B &&, C &&, D &&) {}
};

// Sort32(dst, src, idx, repeatTimes)
template <typename A1, typename A2, typename A3, typename A4>
inline void Sort32(A1 &&, A2 &&, A3 &&, A4 &&) {}

// MrgSort<T, isDesc>(dst, srcList, elemCount, validBit, repeatTimes)
template <typename T, bool DESC, typename A1, typename A2, typename A3, typename A4, typename A5,
          typename A6>
inline void MrgSort(A1 &&, A2 &&, A3 &&, A4 &&, A5 &&, A6 &&) {}

}  // namespace AscendC

#endif
