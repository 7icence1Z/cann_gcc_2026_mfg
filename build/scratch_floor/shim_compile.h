// ---------------------------------------------------------------------------
// build/scratch_floor/shim_compile.h —— 只用于 g++ 语法/类型检查的 AscendC 桩
//
// 绝不参与提交、绝不参与语义验证：本文件只提供**签名**，让 v572 的内核能在
// 本机 g++（C:\mingw64）上真编一遍，抓拼写/参数/类型错误。
//
// 签名来源（都是一手）：
//   · build/refhunt/_driving/kernels__op_kernel__radius.cpp —— 官方 265 行内核的真机形态
//       DataCopyPad(local, gm[off], copyParams, DataCopyPadParams{true,0,0,0})
//       DataCopyPad(gm[off], local, outCopyParams)
//       Adds/Mul/Add/PipeBarrier<PIPE_V>/CompareScalar(u8, f32, scalar, CMPMODE, count)
//       ReinterpretCast<uint32_t>() / LocalTensor::GetValue / TPipe::InitBuffer(TBuf&, bytes)
//   · build/research/cann-api/API_CHEATSHEET.md §5.1 Gather(字节偏移) §8 GlobalTensor::SetValue
// ---------------------------------------------------------------------------
#pragma once

#include <cstdint>
#include <cstddef>

#ifndef __gm__
#define __gm__
#endif
#ifndef __aicore__
#define __aicore__
#endif
#ifndef __global__
#define __global__
#endif

using GM_ADDR = uint8_t *;

namespace AscendC {

constexpr int32_t PIPE_V = 0;
constexpr int32_t PIPE_ALL = 1;
constexpr int32_t PIPE_S = 2;
template <int32_t P>
__aicore__ inline void PipeBarrier() {}

enum class TPosition { A1 = 0, A2 = 1, B1 = 2, B2 = 3, CO1 = 4, CO2 = 5, VECIN = 6, VECCALC = 7, VECOUT = 8 };
enum class RoundMode { CAST_NONE = 0, CAST_RINT = 1, CAST_FLOOR = 2, CAST_CEIL = 3, CAST_ROUND = 4, CAST_ODD = 5 };
enum class CMPMODE { LT = 0, LE = 1, GT = 2, GE = 3, EQ = 4, NE = 5 };

struct half {
    uint16_t bits;
};

template <typename T>
struct LocalTensor {
    T *p = nullptr;
    uint32_t len = 0;
    LocalTensor() {}
    LocalTensor(TPosition, uint32_t, uint32_t) {}
    template <typename I>
    LocalTensor operator[](I) const { return *this; }
    __aicore__ inline T GetValue(uint32_t) const { return T(); }
    template <typename I>
    __aicore__ inline void SetValue(I, const T &) {}
    template <typename U>
    LocalTensor<U> ReinterpretCast() const {
        return LocalTensor<U>();
    }
};

template <typename T>
struct GlobalTensor {
    __gm__ T *p = nullptr;
    template <typename I>
    __aicore__ inline void SetGlobalBuffer(__gm__ T *, I) {}
    __aicore__ inline T GetValue(uint32_t) const { return T(); }
    template <typename I>
    __aicore__ inline void SetValue(I, const T &) {}
    template <typename I>
    __aicore__ inline GlobalTensor operator[](I) const { return *this; }
};

template <TPosition P>
struct TBuf {
    template <typename T>
    __aicore__ inline LocalTensor<T> Get() const {
        return LocalTensor<T>();
    }
};

struct TPipe {
    template <TPosition P>
    __aicore__ inline void InitBuffer(TBuf<P> &, uint32_t) {}
};

__aicore__ inline int64_t GetBlockNum() { return 40; }
__aicore__ inline int64_t GetBlockIdx() { return 0; }

struct DataCopyExtParams {
    uint16_t blockCount;
    uint32_t blockLen;
    uint32_t srcStride;
    uint32_t dstStride;
    uint32_t rsv;
};

struct DataCopyPadParams {
    bool isPad;
    uint8_t leftPadding;
    uint8_t rightPadding;
    uint8_t rsv;
};

// GM -> UB
template <typename T>
__aicore__ inline void DataCopyPad(LocalTensor<T> dst, const GlobalTensor<T> &src,
                                   DataCopyExtParams p, DataCopyPadParams pp) {
    (void)dst; (void)src; (void)p; (void)pp;
}
// UB -> GM
template <typename T>
__aicore__ inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src,
                                   DataCopyExtParams p) {
    (void)dst; (void)src; (void)p;
}

template <typename T>
__aicore__ inline void Adds(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    (void)dst; (void)src; (void)s; (void)count;
}
template <typename T>
__aicore__ inline void Muls(LocalTensor<T> dst, const LocalTensor<T> &src, T s, uint32_t count) {
    (void)dst; (void)src; (void)s; (void)count;
}
template <typename T>
__aicore__ inline void Add(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b,
                           uint32_t count) {
    (void)dst; (void)a; (void)b; (void)count;
}
template <typename T>
__aicore__ inline void Sub(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b,
                           uint32_t count) {
    (void)dst; (void)a; (void)b; (void)count;
}
template <typename T>
__aicore__ inline void Mul(LocalTensor<T> dst, const LocalTensor<T> &a, const LocalTensor<T> &b,
                           uint32_t count) {
    (void)dst; (void)a; (void)b; (void)count;
}
template <typename T>
__aicore__ inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) {
    (void)dst; (void)v; (void)count;
}

__aicore__ inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm,
                            int32_t count) {
    (void)dst; (void)src; (void)rm; (void)count;
}
__aicore__ inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm,
                            int32_t count) {
    (void)dst; (void)src; (void)rm; (void)count;
}

// 跨步取列：srcOffset 与 srcBaseAddr 都是**字节**域
template <typename T>
__aicore__ inline void Gather(LocalTensor<T> dst, const LocalTensor<T> &src,
                              const LocalTensor<uint32_t> &srcOffset, uint32_t srcBaseAddr,
                              uint32_t count) {
    (void)dst; (void)src; (void)srcOffset; (void)srcBaseAddr; (void)count;
}

__aicore__ inline void CompareScalar(LocalTensor<uint8_t> dst, const LocalTensor<float> &src,
                                     float scalar, CMPMODE m, uint32_t calCount) {
    (void)dst; (void)src; (void)scalar; (void)m; (void)calCount;
}

}  // namespace AscendC
