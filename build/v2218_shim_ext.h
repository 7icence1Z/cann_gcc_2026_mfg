// [v2218-ab] shim2dt.h 的缺口补齐（只在 build/v2218_ab.py 拼出的 TU 里使用）
//
// 为什么需要：v2202 血统的 `RadiusGlobalCSR`（CSR 排池）用到 `Sort32` / `MrgSortSrcList` /
//   `MrgSort`，三个符号 `build/research/2dtile/shim2dt.h` 里没有 ⇒ 该血统在 `_suite_vec.py`
//   的 B 列（定义 RADIUS_HAVE_VEC）**父包自己就编不过**。本文件只补「编译能过」，
//   一旦真被调用就 loud abort（宁可报 CRASH，也不让桩悄悄给出错结果）。
//
// 不改 `shim2dt.h`（冻结区），只在拼装出的 TU 文本里插进本文件内容。
#ifndef V2218_SHIM_EXT_H
#define V2218_SHIM_EXT_H

#include <initializer_list>

// shim2dt.h 的 `HardEvent` 少一个 `MTE2_S`（父包 `RadiusSmallDirect` 里用到）。
// 本地 shim 是顺序执行 ⇒ 映射到相邻的 `MTE2_V` 语义上无害；只在拼装 TU 里生效。
#define MTE2_S MTE2_V

// shim2dt.h 的 `GatherMask` 只有「`src1` 是位掩码张量」那一支；内置 pattern（`uint8_t`）那一支缺失
// （父包 40 处调用点全是张量支 ⇒ 这支在本仓从未被编译过）。这里按官方 `D900:0071` 语义补上：
//   · pattern 1 = 偶 lane（0,2,4,...）、2 = 奇 lane（1,3,5,...）；
//   · 一个 repeat 覆盖 64 lane；`src0RepeatStride` 是 **32 B block 数**的 repeat 间步长
//     （fp32 ⇒ ×8 元素；0 = 每个 repeat 都重读第 0 块，真机就是这么错的）；
//   · `mask` = 待处理输入元素数（0 = 不限）；`reduceMode=true` ⇒ 跨 repeat 连续压实到 dst[0]；
//   · `rsvdCnt` = 写出元素数。
// ⚠️ 与 build/v2218_verify.py 的 shim 逐字同式，这样两处独立对拍不会各自自洽。
// ⚠️ 参数表用 `std::initializer_list<int>` 收：shim2dt.h 的 `GatherMaskParams` 是**五字段**桩
//    （多一个前导 `src1Pattern`，真机是四字段），若按它收，`{1, rpt, 8, 0}` 会整体错位一格。
template <typename T>
__attribute__((unused)) static void GatherMask(LocalTensor<T> d, const LocalTensor<T> &s,
                                              uint8_t pattern, bool reduceMode, uint32_t mask,
                                              std::initializer_list<int> gp, uint64_t &rsvd) {
    int gv[4] = {1, 1, 0, 0};
    int gi = 0;
    for (int v : gp) { if (gi < 4) { gv[gi] = v; } ++gi; }
    const uint32_t eb = 32u / (uint32_t)sizeof(T);
    const uint32_t bstr = (gv[0] <= 0) ? 1u : (uint32_t)gv[0];
    const uint32_t rpt = (gv[1] <= 0) ? 1u : (uint32_t)gv[1];
    const uint32_t rstride = ((uint32_t)gv[2]) * eb;
    const uint32_t par = (pattern == 1u) ? 0u : 1u;
    uint32_t left = (mask == 0u) ? 0xFFFFFFFFu : mask;
    uint32_t o = 0u;
    for (uint32_t r = 0u; (r < rpt) && (left > 0u); ++r) {
        const uint32_t base = r * rstride;
        for (uint32_t lane = 0u; (lane < 64u) && (left > 0u); ++lane) {
            const uint32_t si = base + (lane / eb) * eb * bstr + (lane % eb);
            if ((lane & 1u) == par) {
                if (reduceMode) { d.p[o] = s.p[si]; }
                ++o;
            }
            --left;
        }
    }
    ++g_n_vec;
    rsvd = (uint64_t)o;
}

template <class T>
struct MrgSortSrcList {
    LocalTensor<T> s0, s1, s2, s3;
    MrgSortSrcList(LocalTensor<T> a, LocalTensor<T> b)
        : s0(a), s1(b), s2(a), s3(a) {}
    MrgSortSrcList(LocalTensor<T> a, LocalTensor<T> b, LocalTensor<T> c, LocalTensor<T> d)
        : s0(a), s1(b), s2(c), s3(d) {}
};

__attribute__((unused)) static void V2218StubReached(const char *what) {
    fprintf(stderr, "STUB-REACHED %s\n", what);
    abort();
}

template <class TD, class TA, class... R>
__attribute__((unused)) static void Sort32(TD, TA, TA, const R &...) {
    V2218StubReached("Sort32");
}

template <class TD, class TS, class TI, class... R>
__attribute__((unused)) static void Sort32(TD, TS, TI, const R &...) {
    V2218StubReached("Sort32i");
}

template <class T, bool kEx, class... R>
__attribute__((unused)) static void MrgSort(LocalTensor<T>, MrgSortSrcList<T>, const R &...) {
    V2218StubReached("MrgSort");
}

#endif  // V2218_SHIM_EXT_H
