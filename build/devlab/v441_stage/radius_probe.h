// [v441-mixprobe] cube->int8 probe.  Self-contained; spliced into radius.cpp by
// _stage441.sh.  Question: on the judge platform, does Mmad + Fixpipe<int8,
// QF322B8_PRE> -> GM really execute?  A=B=all ones => C = 16.0 exactly, so the
// int8 codes must be 0x10 whatever the nd2nz / L0A / L0B / dstStride layout is.
#pragma once

using namespace AscendC;   // this header is spliced in before the files own using-declaration

namespace matmul {
template <typename T>
__aicore__ inline void clearWorkspace(T) {}   // the MIX wrapper injects matmul::clearWorkspace(workspace)
}  // namespace matmul

namespace radprobe {

constexpr int32_t kWsI8   = 0;        // int8 window, 16384 B
constexpr int32_t kWsFlag = 16384;    // int32[3] = {verdict, magic, cnt16}
constexpr int32_t kWsA    = 32768;    // 64x16 f32
constexpr int32_t kWsB    = 36864;    // 16x64 f32
constexpr int32_t kMagic  = 0x600D;
constexpr int32_t kTile   = 64;
constexpr int32_t kKK     = 16;

__aicore__ inline void GmToL1(const LocalTensor<float> &l1, const GlobalTensor<float> &gm,
                              int32_t rows, int32_t cols, int32_t stride)
{
    Nd2NzParams p;
    if (rows > 16) {
        p.ndNum = rows / 16; p.nValue = 16; p.dValue = cols; p.srcDValue = stride;
        p.srcNdMatrixStride = 16 * stride; p.dstNzC0Stride = 16; p.dstNzNStride = 1;
        p.dstNzMatrixStride = 16 * cols;
    } else {
        p.ndNum = 1; p.nValue = rows; p.dValue = cols; p.srcDValue = stride;
        p.srcNdMatrixStride = 0; p.dstNzC0Stride = 16; p.dstNzNStride = 1;
        p.dstNzMatrixStride = 0;
    }
    DataCopy(l1, gm, p);
}

__aicore__ inline void L1ToL0A(const LocalTensor<float> &l0a, const LocalTensor<float> &l1,
                               int32_t rows, int32_t cols)
{
    const int32_t width = 32 / (int32_t)sizeof(float);
    LoadData2DParams p;
    p.startIndex = 0; p.repeatTimes = cols / width; p.srcStride = rows / 16;
    p.sid = 0; p.dstGap = 0; p.ifTranspose = false; p.addrMode = 0;
    for (int32_t i = 0; i < rows / 16; ++i) {
        LoadData(l0a[i * cols * 16], l1[i * 16 * width], p);
    }
}

__aicore__ inline void L1ToL0B(const LocalTensor<float> &l0b, const LocalTensor<float> &l1,
                               int32_t k, int32_t n)
{
    LoadData2dTransposeParams p;
    p.startIndex = 0; p.repeatTimes = n / 16; p.srcStride = 1;
    p.dstGap = 0; p.dstFracGap = n / 16 - 1;
    for (int32_t part = 0; part < k / 16; ++part) {
        LoadDataWithTranspose(l0b[part * 16 * n], l1[part * 16 * n], p);
    }
}

__aicore__ inline void AicBody(GM_ADDR wsGm)
{
    if (GetBlockIdx() != 0) { return; }
    __gm__ float *wsF = reinterpret_cast<__gm__ float *>(wsGm);
    __gm__ int32_t *wsI = reinterpret_cast<__gm__ int32_t *>(wsGm);

    for (int32_t i = 0; i < kTile * kKK; ++i) { wsF[(kWsA >> 2) + i] = 1.0f; }
    for (int32_t i = 0; i < kKK * kTile; ++i) { wsF[(kWsB >> 2) + i] = 1.0f; }

    GlobalTensor<float> ga; ga.SetGlobalBuffer(wsF + (kWsA >> 2));
    GlobalTensor<float> gb; gb.SetGlobalBuffer(wsF + (kWsB >> 2));

    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    LocalTensor<float> l1b(TPosition::A1, 16384, 4096);
    LocalTensor<float> l0a(TPosition::A2, 0, 4096);
    LocalTensor<float> l0b(TPosition::B2, 0, 4096);
    LocalTensor<float> l0c(TPosition::CO1, 0, 4096);

    GmToL1(l1a, ga, kTile, kKK, kKK);
    GmToL1(l1b, gb, kKK, kTile, kTile);
    SetFlag<HardEvent::MTE2_MTE1>(0); WaitFlag<HardEvent::MTE2_MTE1>(0);
    L1ToL0A(l0a, l1a, kTile, kKK);
    L1ToL0B(l0b, l1b, kKK, kTile);
    SetFlag<HardEvent::MTE1_M>(0); WaitFlag<HardEvent::MTE1_M>(0);
    PipeBarrier<PIPE_M>();
    SetHF32Mode(HF32Mode::DISABLE);

    MmadParams mp; mp.m = kTile; mp.n = kTile; mp.k = kKK; mp.cmatrixInitVal = true;
    Mmad(l0c, l0a, l0b, mp);
    SetFlag<HardEvent::M_FIX>(0); WaitFlag<HardEvent::M_FIX>(0);
    PipeBarrier<PIPE_ALL>();

    FixpipeParamsV220 fp;
    fp.nSize = kTile; fp.mSize = kTile; fp.srcStride = kTile; fp.dstStride = kTile;
    fp.ndNum = 1; fp.srcNdStride = 0; fp.dstNdStride = 0;
    fp.quantPre = QuantMode_t::QF322B8_PRE;
    fp.deqScalar = 0x3F800000ull;   // fp32 1.0 : multiplier out of the way, only the conversion is on trial

    GlobalTensor<int8_t> gq;
    gq.SetGlobalBuffer(reinterpret_cast<__gm__ int8_t *>(wsGm) + kWsI8);
    Fixpipe<int8_t, float, CFG_ROW_MAJOR>(gq, l0c, fp);
    PipeBarrier<PIPE_ALL>();

    __gm__ int8_t *q = reinterpret_cast<__gm__ int8_t *>(wsGm) + kWsI8;
    int32_t cnt16 = 0;
    for (int32_t i = 0; i < 16384; ++i) {
        if (q[i] == (int8_t)16) { ++cnt16; }
    }
    wsI[(kWsFlag >> 2) + 2] = cnt16;
    wsI[(kWsFlag >> 2) + 0] = (cnt16 >= 256) ? 1 : 0;
    wsI[(kWsFlag >> 2) + 1] = kMagic;   // magic last: everything above has landed
}

__aicore__ inline void AivGate(GM_ADDR wsGm, GM_ADDR outGm)
{
    if (GetBlockIdx() != 0) { return; }
    volatile __gm__ int32_t *f = reinterpret_cast<volatile __gm__ int32_t *>(wsGm) + (kWsFlag >> 2);
    int32_t magic = 0;
    for (int64_t i = 0; i < 40000000LL; ++i) {     // bounded: never waits on AIC forever
        magic = f[1];
        if (magic == kMagic) { break; }
    }
    if (magic != kMagic || f[0] != 1) {
        GlobalTensor<int64_t> go;
        go.SetGlobalBuffer(reinterpret_cast<__gm__ int64_t *>(outGm));
        go.SetValue(0, (int64_t)-2);               // -2 is not a legal output value => guaranteed WA
    }
}

}  // namespace radprobe
