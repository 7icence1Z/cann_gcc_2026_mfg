// fixpipe_k.cpp -- FixPipeBw: the AIC output-path (L0C -> GM through FixPipe)
// bandwidth rig.
//
// Question (lead 2026-11-21): what is the *effective* bandwidth of the cube (AIC
// Mmad) output path?  >= 2 TB/s => the GEMM `radius` arm
// (d2 = |x|^2 - 2x.q + |q|^2) is worth building; < 1 TB/s => cube is dead.
//
// ONE kernel, every arm chosen at run time from the `par` int32 GM tensor, so all
// arms pay the identical launch / entry / prologue and two arms differ only by
// their body.  Timing is in-kernel GetSystemCycle() (dav_c220 `MOV %0, SYS_CNT`),
// never the driver event pair (blind here) and never process wall (swamped by
// aclnn init).
//
//   par[0] = mode  0 = R x Mmad, no export
//                  1 = R x Mmad + Fixpipe(L0C -> GM) of a TxT f32 tile every S
//                  2 = Fixpipe(L0C -> GM) only, no Mmad (pure export reference)
//                  3 = empty (instrument floor / launch baseline)
//   par[1] = R     iterations of the body
//   par[2] = S     export one tile every S iterations (F = R / S tiles)
//   par[3] = K     Mmad reduction depth (16 / 32 / 64)
//   par[4] = T     tile edge; one exported tile is T x T f32
//   par[5] = cons  1 = consume the exported data inside the timed loop (scalar
//                  read-back of the GM tile into `acc`, folded to `out[6]`);
//                  0 = consumer removed.  This is the DCE control arm.
//
// Every mode also does ONE trailing Fixpipe + read-back AFTER the timed window:
// in mode 0 it is what keeps the whole Mmad chain + L0C live (nothing else would
// consume them), and being constant it cancels in every mode-vs-mode delta.
//
// Reading: dT10 = T(1) - T(0) and dT20 = T(2) - T(3) are two independent
// estimates of the same thing -- F Fixpipes of T*T*4 bytes, per AIC core, under
// full 20-core load.  They must agree; if they do not, the Mmad and the FixPipe
// overlap and the export is not the bottleneck, which is itself the answer.
//
// API provenance (do not "improve"): the cube surface below is copied from this
// repo's archived, really-compiled submission
//   refs/others/code/op_kernel/pinv_dsl_window.h   copy_gm_to_l1<float,M,N> /
//       copy_l1_to_l0a<float,M,K> / copy_l1_to_l0b<float,K,N> / mma<>() /
//       copy_l0c_to_gm<>()   (FixpipeParamsV220 + Fixpipe<T,U,CFG_ROW_MAJOR>
//       with a GlobalTensor destination -- the exact overload used here)
//   refs/others/code/op_kernel/pinv_dsl_block_atomic.h   AIC-only branch,
//       LocalTensor positions A1/A2/B2/CO1
//   refs/others/code/op_kernel/linalg_pinv.cpp:181        KERNEL_TYPE_MIX_AIC_1_2
#include "kernel_operator.h"
#include "fixpipe_tiling.h"

using namespace AscendC;

// The op wrapper generator (compiler/tikcpp/.../util/extract_host_stub.py
// `_generate_matmul_clear_source`) injects `matmul::clearWorkspace(workspace);`
// into EVERY MIX kernel, but CANN 9.2.1 declares it nowhere for a bare-intrinsic
// build (no Matmul API object in this TU).  One no-op overload, placed before the
// wrapper's body, makes the TU compile.
namespace matmul {
template <typename T>
__aicore__ inline void clearWorkspace(T)
{
}
}  // namespace matmul

namespace {

constexpr int32_t kOutRow   = 16;      // int32 slots per AIC block in `out`
constexpr int32_t kDataBase = 8192;    // float offset where exports land
constexpr int32_t kDataWin  = 16384;   // float window per block (64 KB)

// HF32 kill switch.  AGENTS asks for SetMadType(MatrixMadType::NORMAL) before
// Mmad, but in CANN 9.2.1 MatrixMadType only exists as a *host tiling* enum
// (asc/include/adv_api/matmul/matmul_tiling_base.h:159, a member of
// MatmulApiTiling); there is no kernel-side SetMadType.  The bare-Mmad switch is
// SetHF32Mode(HF32Mode::DISABLE) (asc/include/basic_api/kernel_operator_mm_intf.h:461),
// which is what the archived submission uses and what is called below.
#define FPBW_SET_MADTYPE() do {} while (0)

// ---- GM -> L1 (Nd2Nz), verbatim from copy_gm_to_l1<float,M,N> ----
// `rows`/`cols` are the GM matrix, `stride` its row pitch in elements.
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

// ---- L1 -> L0A, verbatim from copy_l1_to_l0a<float,M,K> ----
__aicore__ inline void LoadL1ToL0A(const LocalTensor<float> &l0a, const LocalTensor<float> &l1,
                                   int32_t rows, int32_t cols)
{
    const int32_t width = 32 / (int32_t)sizeof(float);   // 8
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

// ---- L1 -> L0B (transposed), verbatim from copy_l1_to_l0b<float,K,N> ----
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

__aicore__ inline void WriteRow(GlobalTensor<int32_t> go, int32_t ob, int32_t mode,
                                int32_t R, int32_t S, int32_t F, int32_t dt, int32_t t0,
                                int32_t acc, int32_t bytes, int32_t K, int32_t T,
                                int32_t t1, int32_t bid, int32_t cons, int32_t ok)
{
    go.SetValue(ob + 0, mode);
    go.SetValue(ob + 1, R);
    go.SetValue(ob + 2, S);
    go.SetValue(ob + 3, F);
    go.SetValue(ob + 4, dt);
    go.SetValue(ob + 5, t0);
    go.SetValue(ob + 6, acc);
    go.SetValue(ob + 7, bytes);
    go.SetValue(ob + 8, K);
    go.SetValue(ob + 9, T);
    go.SetValue(ob + 10, T);
    go.SetValue(ob + 11, t1);
    go.SetValue(ob + 12, bid);
    go.SetValue(ob + 13, cons);
    go.SetValue(ob + 14, ok);
    go.SetValue(ob + 15, 0);
}

__aicore__ inline void AicBody(const FixPipeTiling &td, GM_ADDR aGm, GM_ADDR bGm,
                               GM_ADDR parGm, GM_ADDR outGm)
{
    if (td.blockDim == 0u) { return; }
    __gm__ int32_t *pp = reinterpret_cast<__gm__ int32_t *>(parGm);
    const int32_t mode = pp[0];
    int32_t R = pp[1];
    int32_t S = pp[2];
    const int32_t K = (pp[3] >= 16 && pp[3] <= 64) ? (pp[3] & ~15) : 16;
    const int32_t T = (pp[4] >= 16 && pp[4] <= 64) ? (pp[4] & ~15) : 64;
    const int32_t cons = pp[5];

    GlobalTensor<float> ga;
    ga.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(aGm));
    GlobalTensor<float> gb;
    gb.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(bGm));
    GlobalTensor<int32_t> go;
    go.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t *>(outGm));

    const int32_t bid = (int32_t)GetBlockIdx();
    const int32_t ob = bid * kOutRow;
    if (R < 0) { R = 0; }
    if (S < 1) { S = 1; }
    int32_t acc = 0;

    // ---- mode 3: only an empty timed region => the instrument's own floor ----
    if (mode == 3 || R == 0) {
        const int64_t e0 = (int64_t)GetSystemCycle();
        acc = 1;
        const int64_t e1 = (int64_t)GetSystemCycle();
        WriteRow(go, ob, mode, R, S, 0, (int32_t)(e1 - e0), (int32_t)(e0 & 0x7fffffff), acc,
                 0, K, T, (int32_t)(e1 & 0x7fffffff), bid, cons, 1);
        return;
    }

    const int32_t F = R / S;
    const int32_t bytes = F * T * T * 4;
    const int32_t dbase = kDataBase + bid * kDataWin;
    __gm__ float *op = reinterpret_cast<__gm__ float *>(outGm);

    // addr is a BYTE offset, size is an element count (same convention as the
    // archived submission: a(A1,0,4096) / b(A1,16384,8192) puts b right after a).
    LocalTensor<float> l1a(TPosition::A1, 0, 4096);
    LocalTensor<float> l1b(TPosition::A1, 16384, 4096);
    LocalTensor<float> l0a(TPosition::A2, 0, 4096);
    LocalTensor<float> l0b(TPosition::B2, 0, 4096);
    LocalTensor<float> l0c(TPosition::CO1, 0, 4096);

    // one L1->L0 load per launch, outside the timed window, identical in 0/1/2
    LoadGmToL1(l1a, ga, T, K, K);
    LoadGmToL1(l1b, gb, K, T, T);
    SetFlag<HardEvent::MTE2_MTE1>(0);
    WaitFlag<HardEvent::MTE2_MTE1>(0);
    LoadL1ToL0A(l0a, l1a, T, K);
    LoadL1ToL0B(l0b, l1b, K, T);
    SetFlag<HardEvent::MTE1_M>(0);
    WaitFlag<HardEvent::MTE1_M>(0);
    PipeBarrier<PIPE_M>();
    FPBW_SET_MADTYPE();
    SetHF32Mode(HF32Mode::DISABLE);

    MmadParams mp;
    mp.m = T;
    mp.n = T;
    mp.k = K;

    FixpipeParamsV220 fp;
    fp.nSize = T;
    fp.mSize = T;
    fp.srcStride = T;
    fp.dstStride = T;
    fp.ndNum = 1;
    fp.srcNdStride = 0;
    fp.dstNdStride = 0;

    // ================= timed region =================
    const int64_t t0 = (int64_t)GetSystemCycle();
    for (int32_t i = 0; i < R; ++i) {
        if (mode != 2) {
            mp.cmatrixInitVal = ((i % S) == 0);
            Mmad(l0c, l0a, l0b, mp);
        }
        if (((i + 1) % S) == 0) {
            GlobalTensor<float> gd;
            gd.SetGlobalBuffer(op + dbase + (i & 3) * 4096);
            if (mode == 1 || mode == 2) {
                if (mode == 1) {
                    SetFlag<HardEvent::M_FIX>(0);
                    WaitFlag<HardEvent::M_FIX>(0);
                }
                Fixpipe<float, float, CFG_ROW_MAJOR>(gd, l0c, fp);
            }
            PipeBarrier<PIPE_ALL>();
            if (cons != 0) {
                acc = acc * 31 + (int32_t)gd.GetValue(0);
            }
        }
    }
    const int64_t t1 = (int64_t)GetSystemCycle();
    // ================================================

    // ---- trailing export + read-back, OUTSIDE the window, identical in all
    //      modes: in mode 0 it is what consumes the Mmad chain and L0C ----
    GlobalTensor<float> ge;
    ge.SetGlobalBuffer(op + dbase + 4 * 4096);
    Fixpipe<float, float, CFG_ROW_MAJOR>(ge, l0c, fp);
    PipeBarrier<PIPE_ALL>();
    acc = acc * 31 + (int32_t)ge.GetValue(0) + (int32_t)ge.GetValue(T * T - 1);

    const int64_t dt = t1 - t0;
    WriteRow(go, ob, mode, R, S, F, (int32_t)dt, (int32_t)(t0 & 0x7fffffff), acc, bytes, K, T,
             (int32_t)(t1 & 0x7fffffff), bid, cons, (dt < 0 ? -1 : 1));
    // semantic witness: the first element of the trailing export, scaled x1e5 so
    // that a real f32 payload cannot truncate to 0.  A zero here would mean the
    // FixPipe call did nothing and every tick number above is meaningless.
    go.SetValue(ob + 15, (int32_t)(ge.GetValue(0) * 100000.0f));
}

}  // namespace

extern "C" __global__ __aicore__ void fix_pipe_bw(GM_ADDR a, GM_ADDR b, GM_ADDR par,
                                                 GM_ADDR out, GM_ADDR workspace,
                                                 GM_ADDR tiling)
{
    // Whole-TU level, literal: a KERNEL_TASK_TYPE(key, ...) form is silently
    // ignored on this toolchain.  MIX 1:2 => blockDim counts AI Cores, so
    // blockDim=20 launches 20 AIC + 40 AIV.
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);
    (void)workspace;
    REGISTER_TILING_DEFAULT(FixPipeTiling);
    GET_TILING_DATA_WITH_STRUCT(FixPipeTiling, td, tiling);

    if ASCEND_IS_AIV {
        // Handshake only: no wait on any AIC flag (guaranteed TLE) and no SyncAll
        // (ws is 0, SyncAll needs a framework GM workspace).  Stamp and return;
        // the AIC side keeps running.  Mirror of linalg_pinv.cpp's early return.
        __gm__ int32_t *o = reinterpret_cast<__gm__ int32_t *>(out);
        const int32_t sid = (int32_t)GetBlockIdx();
        o[400 + (sid & 63)] = 0x5A5A0000 + sid;
        return;
    }
    AicBody(td, a, b, par, out);
}
