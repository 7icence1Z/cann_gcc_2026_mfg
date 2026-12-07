// Local SYNTAX-ONLY shim for the AscendC cube probe block.
// Purpose: catch compile errors in a probe before spending a judge shot.
// NOT a semantic model: DataCopy/Mmad/Fixpipe bodies are empty.
#pragma once
#include <cstdint>
#include <cstring>

#define __gm__
#define __aicore__

using GM_ADDR = __gm__ uint8_t *;

enum class TPosition { A1, A2, B1, B2, CO1, VECCALC, VECIN, VECOUT, A0, B0 };
enum class HardEvent { MTE2_MTE1, MTE1_M, M_FIX, MTE2_FIX, FIX_MTE2, V_MTE2, MTE3_V };
enum class HF32Mode { ENABLE, DISABLE };
enum class QuantMode_t { NoQuant, QF322B8_PRE, QF322F16_PRE };
enum CfgMode { CFG_ROW_MAJOR };

constexpr int PIPE_ALL = 0;
constexpr int PIPE_M = 1;
constexpr int PIPE_V = 2;
constexpr int EVENT_ID0 = 0;

namespace AscendC {

template <typename T>
struct LocalTensor {
    LocalTensor() {}
    LocalTensor(TPosition, uint32_t, uint32_t) {}
    LocalTensor<T> operator[](uint32_t) const { return *this; }
    template <typename U>
    LocalTensor<U> ReinterpretCast() const { return LocalTensor<U>(); }
    void SetValue(uint32_t, T) const {}
    T GetValue(uint32_t) const { return T(); }
};

template <typename T>
struct GlobalTensor {
    void SetGlobalBuffer(__gm__ T *) {}
    void SetGlobalBuffer(__gm__ T *, uint32_t) {}
    void SetValue(uint32_t, T) const {}
    T GetValue(uint32_t) const { return T(); }
};

template <int PIPE>
inline void PipeBarrier() {}
template <HardEvent E>
inline void SetFlag(int32_t) {}
template <HardEvent E>
inline void WaitFlag(int32_t) {}

struct Nd2NzParams {
    uint16_t ndNum, nValue, dValue, srcNdMatrixStride, dstNzC0Stride, dstNzNStride, dstNzMatrixStride;
    uint32_t srcDValue;
};
struct LoadData2DParams { uint16_t startIndex, repeatTimes, srcStride, sid, dstGap; bool ifTranspose; uint8_t addrMode; };
struct LoadData2dTransposeParams { uint16_t startIndex, repeatTimes, srcStride, dstGap, dstFracGap; };
struct MmadParams { uint16_t m, n, k; bool cmatrixInitVal, isBias; };
struct FixpipeParamsV220 {
    uint16_t nSize, mSize, srcStride, dstStride, ndNum;
    uint32_t srcNdStride, dstNdStride;
    QuantMode_t quantPre;
    uint64_t deqScalar;
    bool reluEn;
};

template <typename T>
inline void DataCopy(LocalTensor<T>, const GlobalTensor<T> &, const Nd2NzParams &) {}
template <typename T>
inline void DataCopy(const GlobalTensor<T> &, const LocalTensor<T> &, uint32_t) {}
inline void LoadData(LocalTensor<float>, LocalTensor<float>, const LoadData2DParams &) {}
inline void LoadDataWithTranspose(LocalTensor<float>, LocalTensor<float>, const LoadData2dTransposeParams &) {}
inline void Mmad(LocalTensor<float>, LocalTensor<float>, LocalTensor<float>, const MmadParams &) {}
template <typename D, typename S, CfgMode C>
inline void Fixpipe(const GlobalTensor<D> &, const LocalTensor<S> &, const FixpipeParamsV220 &) {}
inline void SetHF32Mode(HF32Mode) {}
inline int64_t GetBlockIdx() { return 0; }
inline int64_t GetBlockNum() { return 20; }

}  // namespace AscendC
