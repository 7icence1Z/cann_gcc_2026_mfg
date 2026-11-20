# -*- coding: utf-8 -*-
"""把 v338 用到的三个官方 API 镜像进**共享**桩 build/research/hypmatrix/shim/ascendc_sim.h。

只做两处**纯插入**（幂等）：
  (1) `LocalTensor<T>::ReinterpretCast<U>()`  —— 位压缩掩码 u8 -> u32 的形态转换；
  (2) 命名空间末尾追加  CMPMODE / CompareScalar / GatherMask / GatherMaskParams / CreateVecIndex。
共享桩没有计数器（那是 2dtile 私有桩的事），这里只保证**行为等价**。
"""
import io
import os

P = r'D:\cann_gcc_2026_mfg\build\research\hypmatrix\shim\ascendc_sim.h'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
orig = t

RC = '''
    // [v338] 官方 kernel 的 `maskUint8.ReinterpretCast<uint32_t>()`：位压缩掩码的形态转换
    template <typename U>
    LocalTensor<U> ReinterpretCast() const {
        LocalTensor<U> r;
        r.p = reinterpret_cast<U *>(p);
        r.len = (uint32_t)(len / (uint32_t)sizeof(U));
        return r;
    }
'''
if 'ReinterpretCast() const' not in t:
    anchor = '''    T GetValue(uint32_t i) const { return p[i]; }
    void SetValue(uint32_t i, T v) { p[i] = v; }
'''
    assert t.count(anchor) == 1, 'LocalTensor 锚点不唯一'
    t = t.replace(anchor, anchor + RC)

TAIL = '''
// ======== [v338] 官方 DrivingSDK 路线用到的三个 API（CompareScalar + GatherMask + CreateVecIndex）========
//   一手：build/refhunt/_driving/kernels__op_kernel__radius.cpp L141-169。
//   桩只保证**行为等价**：掩码 LSB-first（bit k <-> 第 k 个元素），GatherMask 按下标升序压紧。
//   共享桩不带计数器；计数版见 build/research/2dtile/shim2dt.h。
enum class CMPMODE { LT = 0, LE = 1, GT = 2, GE = 3, EQ = 4, NE = 5 };

inline uint32_t ShimMaskBit(uint32_t i) { return i & 31u; }

inline void CompareScalar(LocalTensor<uint8_t> dst, const LocalTensor<float> &src, float scalar,
                          CMPMODE m, uint32_t calCount) {
    uint32_t *w32 = reinterpret_cast<uint32_t *>(dst.p);
    const uint32_t words = (calCount + 31u) / 32u;
    for (uint32_t w = 0; w < words; ++w) { w32[w] = 0u; }
    for (uint32_t i = 0; i < calCount; ++i) {
        const float a = src.p[i];
        bool r = false;
        switch (m) {
            case CMPMODE::LT: r = (a <  scalar); break;
            case CMPMODE::LE: r = (a <= scalar); break;
            case CMPMODE::GT: r = (a >  scalar); break;
            case CMPMODE::GE: r = (a >= scalar); break;
            case CMPMODE::EQ: r = (a == scalar); break;
            case CMPMODE::NE: r = (a != scalar); break;
            default:          r = false;         break;
        }
        if (r) { w32[i >> 5] |= (1u << ShimMaskBit(i)); }
    }
}

struct GatherMaskParams {
    uint8_t  src1Pattern;
    uint8_t  src0BlockStride;
    uint16_t src0RepeatStride;
    uint16_t src1RepeatStride;
};

// 就地安全（输出下标 <= 输入下标）；按掩码把命中元素**按原序**压进 dst
inline void GatherMask(LocalTensor<int32_t> dst, const LocalTensor<int32_t> &src,
                       const LocalTensor<uint32_t> &mask, bool srcMode, uint32_t calCount,
                       GatherMaskParams, uint64_t &selectCnt) {
    (void)srcMode;
    const uint32_t *mw = reinterpret_cast<const uint32_t *>(mask.p);
    uint32_t w = 0;
    for (uint32_t i = 0; i < calCount; ++i) {
        if ((mw[i >> 5] >> ShimMaskBit(i)) & 1u) { dst.p[w++] = src.p[i]; }
    }
    selectCnt = (uint64_t)w;
}

inline void CreateVecIndex(LocalTensor<int32_t> dst, int32_t startValue, uint32_t calCount) {
    for (uint32_t i = 0; i < calCount; ++i) { dst.p[i] = startValue + (int32_t)i; }
}

'''
ANCH = '}  // namespace AscendC'
if 'CompareScalar' not in t:
    assert t.count(ANCH) == 1, '命名空间尾锚点不唯一'
    i = t.rindex(ANCH)
    t = t[:i] + TAIL.lstrip('\n') + t[i:]

if t != orig:
    with io.open(P, 'wb') as f:
        f.write(t.encode('utf-8'))
    print('已镜像；hypmatrix shim %d B' % len(t.encode('utf-8')))
else:
    print('已是最新，无改动；%d B' % len(t.encode('utf-8')))
