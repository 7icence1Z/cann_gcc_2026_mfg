// q8_k.cpp -- does Fixpipe L0C -> GM really quantise fp32 to int8 with a dyadic
// multiplier, RNE and saturation?  (lead 2026-11-21, priority 1)
//
// Header surface says yes: FixpipeParamsV220::quantPre = QuantMode_t::QF322B8_PRE
// + deqScalar, dispatched at dav_c220/kernel_operator_fixpipe_impl.h:246 and
// ..._v2_impl.h:464.  It ALSO says the multiplier keeps only bits[31:13] of the
// fp32 pattern (:248) => 10-bit mantissa => 2^n is the only lossless choice.
// But compiling proves nothing here (the L0C->UB stub compiles too), so this rig
// reads the bytes back.
//
// VALUE PLAN (the whole point): B is a 0/1 selector, B[k][j] = (k == j % 16), so
//   C[i][j] = sum_k A[i][k]*B[k][j] = A[i][j % 16]
// EXACTLY, with no fp32 accumulation rounding at all.  So the host knows the
// true L0C contents bit-for-bit and can compare against numpy-equivalent rules.
// A's 1024 slots carry: / ties at k+1/2, / saturation probes, / the zero band,
// / uniform in-range values.
//
// Every launch ends with the SAME trailing pair, outside the timed window:
//   Fixpipe<float,float>  of l0c -> f32 region   (proves what L0C held)
//   Fixpipe<int8_t,float> of l0c -> i8 region    (the quantiser under test)
// so semantics and bandwidth come out of one binary.
//
//   par[0]=mode 0=Mmad only 1=Mmad+f32 export 2=Mmad+int8 export 3=empty
//   par[1]=R (timed loop trips)   par[2]=n (multiplier = 2^n)
//   par[3]=deqScar   = fp32 bit pattern of 2^n, as int32
//   par[4]=S   par[5]=T   par[6]=K
//
// API provenance: cube surface copied verbatim from build/devlab/fixpipe/
// fixpipe_k.cpp, which really built and ran on this board (BUILD_RC=0).
#include "kernel_operator.h"
#include "q8_tiling.h"

using namespace AscendC;

// the op wrapper injects matmul::clearWorkspace(workspace) into every MIX kernel
namespace matmul {
template <typename T>
__aicore__ inline void clearWorkspace(T)
{
}
}  // namespace matmul

namespace {

constexpr int32_t kOutRow   = 16;      // int32 telemetry slots per AIC block
constexpr int32_t kDataBase = 8192;    // float offset of the per-block window
constexpr int32_t kDataWin  = 16384;   // 64 KB window per block
constexpr int32_t kTile      = 4096;   // 64x64 f32
constexpr int32_t kI8Off     = 4096;   // int8 region starts 4096 floats in

__aicore__ inline void LoadGmToL1(const LocalTensor<float> &l1, const GlobalTensor<float> &gm,
                                  int32_t rows, int32_t cols, int32_t stride)
{
    Nd2NzParams p;
    if (rows > 16) {
        p.ndNum = rows / 16;
        p.nValue = 16;
        p.dValue = cols;
        p.srcDValue = stride;
        p.srcNdMatrixStride = 16 * stride;
        p.dstNzC0Stride = 16;
        p.dstNzNStride = 1;
        p.dstNzMatrixStride = 16 * cols;
    } else {
        p.ndNum = 1;
        p.nValue = rows;
        p.dValue = cols;
        p.srcDValue = stride;
        p.srcNdMatrixStride = 0;
        p.dstNzC0Stride = rows;
        p.dstNzNStride = 1;
        p.dstNzMatrixStride = 0;
    }
    DataCopy(l1, gm, p);
}

__aicore__ inline void LoadL1ToL0A(const LocalTensor<float> &l0a, const LocalTensor<float> &l1,
                                   int32_t rows, int32_t cols)
{
    const int32_t width = 32 / (int32_t)sizeof(float);
    LoadData2DParams p;
    p.startIndex = 0;
    p.repeatTimes = cols / width;
    p.srcStride = rows / 16;
    p.sid = 0;
    p.dstGap = 0;
    p.ifTranspose = false;
    p.addrMode = 0;
    for (int32_t i = 0; i < rows / 16; ++i) {
        LoadData(l0a[i * cols * 16], l1[i * 16 * width], p);
    }
}

__aicore__ inline void LoadL1ToL0B(const LocalTensor<float> &l0b, const LocalTensor<float> &l1,
                                   int32_t k, int32_t n)
{
    LoadData2dTransposeParams p;
    p.startIndex = 0;
    p.repeatTimes = n / 16;
    p.srcStride = 1;
    p.dstGap = 0;
    p.dstFracGap = n / 16 - 1;
    for (int32_t part = 0; part < k / 16; ++part) {
        LoadDataWithTranspose(l0b[part * 16 * n], l1[part * 16 * n], p);
    }
}

__aicore__ inline void AicBody(const Q8Tiling &td, GM_ADDR aGm, GM_ADDR bGm, GM_ADDR parGm,
                               GM_ADDR outGm)
{
    if (td.blockDim == 0u) { return; }
    __gm__ int32_t *pp = reinterpret_cast<__gm__ int32_t *>(parGm);
    const int32_t mode = pp[0];
    int32_t R = pp[1];
    const int32_t n = pp[2];
    const int32_t deqBits = pp[3];
    const int32_t K = (pp[6] >= 16 && pp[6] <= 64) ? (pp[6] & ~15) : 16;
    const int32_t T = (pp[5] >= 16 && pp[5] <= 64) ? (pp[5] & ~15) : 64;

    GlobalTensor<float> ga;
    ga.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(aGm));
    GlobalTensor<float> gb;
    gb.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bGm));
    GlobalTensor<int32_t> go;
    go.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t *>(outGm));

    const int32_t bid = (int32_t)GetBlockIdx();
    const int32_t ob = bid * kOutRow;
    if (R < 0) { R = 0; }
    if (mode == 3) { R = 0; }

    const int32_t dbase = kDataBase + bid * kDataWin;
    __gm__ float *op = reinterpret_cast<__gm__ float *>(outGm);

    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    LocalTensor<float> l1b(TPosition::A1, 16384, 4096);
    LocalTensor<float> l0a(TPosition::A2, 0, 4096);
    LocalTensor<float> l0b(TPosition::B2, 0, 4096);
    LocalTensor<float> l0c(TPosition::CO1, 0, 4096);

    LoadGmToL1(l1a, ga, T, K, K);
    LoadGmToL1(l1b, gb, K, T, T);
    SetFlag<HardEvent::MTE2_MTE1>(0);
    WaitFlag<HardEvent::MTE2_MTE1>(0);
    LoadL1ToL0A(l0a, l1a, T, K);
    LoadL1ToL0B(l0b, l1b, K, T);
    SetFlag<HardEvent::MTE1_M>(0);
    WaitFlag<HardEvent::MTE1_M>(0);
    PipeBarrier<PIPE_M>();
    SetHF32Mode(HF32Mode::DISABLE);

    MmadParams mp;
    mp.m = T;
    mp.n = T;
    mp.k = K;
    mp.cmatrixInitVal = true;      // C = A*B, never accumulate

    // ---- the multiplier: fp32 pattern of 2^n; hw keeps bits[31:13] ----
    FixpipeParamsV220 fpF;
    fpF.nSize = T; fpF.mSize = T; fpF.srcStride = T; fpF.dstStride = T;
    fpF.ndNum = 1; fpF.srcNdStride = 0; fpF.dstNdStride = 0;

    FixpipeParamsV220 fpQ = fpF;
    fpQ.quantPre = QuantMode_t::QF322B8_PRE;
    fpQ.deqScalar = (uint64_t)(uint32_t)deqBits;

    int32_t acc = 0;
    int32_t F = 0;

    if (R > 0) {
        const int64_t t0 = (int64_t)GetSystemCycle();
        for (int32_t i = 0; i < R; ++i) {
            Mmad(l0c, l0a, l0b, mp);
            if (mode == 1) {
                GlobalTensor<float> gd;
                gd.SetGlobalBuffer(op + dbase + (i & 3) * kTile);
                SetFlag<HardEvent::M_FIX>(0);
                WaitFlag<HardEvent::M_FIX>(0);
                Fixpipe<float, float, CFG_ROW_MAJOR>(gd, l0c, fpF);
                PipeBarrier<PIPE_ALL>();
                F += 1;
            } else if (mode == 2) {
                GlobalTensor<int8_t> gq;
                gq.SetGlobalBuffer(reinterpret_cast<__gm__ int8_t *>(op + dbase + kI8Off +
                                                                     (i & 1) * 1024));
                SetFlag<HardEvent::M_FIX>(0);
                WaitFlag<HardEvent::M_FIX>(0);
                Fixpipe<int8_t, float, CFG_ROW_MAJOR>(gq, l0c, fpQ);
                PipeBarrier<PIPE_ALL>();
                F += 1;
            }
        }
        const int64_t t1 = (int64_t)GetSystemCycle();
        acc = (int32_t)(t1 - t0);
    }

    // L0C must hold A*B in EVERY mode: the SEM cells run with R = 0, so without
    // this one Mmad the trailing export would quantise uninitialised L0C (first
    // run returned q0=0 q1=-1 qL=0 -- garbage).  And FIXP must not read L0C while
    // CUBE writes it: that missing M->FIX edge is what aborted run 2 with
    // 507015 "L0C read/write conflict (fixp vs cube)".
    Mmad(l0c, l0a, l0b, mp);
    SetFlag<HardEvent::M_FIX>(0);
    WaitFlag<HardEvent::M_FIX>(0);
    PipeBarrier<PIPE_ALL>();

    // ---- trailing paired export, OUTSIDE the window, identical in every mode ----
    GlobalTensor<float> gf;
    gf.SetGlobalBuffer(op + dbase);
    Fixpipe<float, float, CFG_ROW_MAJOR>(gf, l0c, fpF);
    PipeBarrier<PIPE_ALL>();

    GlobalTensor<int8_t> gq;
    gq.SetGlobalBuffer(reinterpret_cast<__gm__ int8_t *>(op + dbase + kI8Off));
    Fixpipe<int8_t, float, CFG_ROW_MAJOR>(gq, l0c, fpQ);
    PipeBarrier<PIPE_ALL>();

    // telemetry
    go.SetValue(ob + 0, mode);
    go.SetValue(ob + 1, acc);        // dt in ticks (0 for mode 3)
    go.SetValue(ob + 2, F);          // exports inside the window
    go.SetValue(ob + 3, R);
    go.SetValue(ob + 4, n);
    go.SetValue(ob + 5, deqBits);
    go.SetValue(ob + 6, bid);
    go.SetValue(ob + 7, 1);          // ok
    go.SetValue(ob + 8, (int32_t)(gf.GetValue(0) * 100000.0f));   // semantic witness
    go.SetValue(ob + 9, (int32_t)gq.GetValue(0));
    go.SetValue(ob + 10, (int32_t)gq.GetValue(1));
    go.SetValue(ob + 11, (int32_t)gq.GetValue(T * T - 1));
    go.SetValue(ob + 12, (int32_t)GetBlockNum());
    go.SetValue(ob + 13, (int32_t)(gf.GetValue(T * T - 1) * 100000.0f));
    go.SetValue(ob + 14, K);
    go.SetValue(ob + 15, T);
}

}  // namespace

extern "C" __global__ __aicore__ void __KENTRY__(GM_ADDR a, GM_ADDR b, GM_ADDR par, GM_ADDR out,
                                                 GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);
    (void)workspace;
    REGISTER_TILING_DEFAULT(Q8Tiling);
    GET_TILING_DATA_WITH_STRUCT(Q8Tiling, td, tiling);

    if ASCEND_IS_AIV {
        __gm__ int32_t *o = reinterpret_cast<__gm__ int32_t *>(out);
        const int32_t sid = (int32_t)GetBlockIdx();
        o[400 + (sid & 63)] = 0x5A5A0000 + sid;
        return;
    }
    AicBody(td, a, b, par, out);
}
