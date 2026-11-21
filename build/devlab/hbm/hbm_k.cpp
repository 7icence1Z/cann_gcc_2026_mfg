// hbm_k.cpp -- HbmStream: kernel-side HBM streaming bandwidth.
//
// Question (lead 2026-11-21, revised): the Fixpipe rig measured 1228-1570 B/tick
// with the whole 1.28 MB working set L2-resident.  That number CANNOT price c4,
// whose middle tensor is 598 MB.  We need the GM (HBM) streaming rate measured
// from INSIDE the kernel, at >= 512 MB, with a DCE control arm.
//
// ONE kernel, every arm selected at run time from the `par` int32 input:
//
//   par[0] = mode   0 = UB -> GM write only
//                   1 = write then read back the same slice (round trip)
//                   2 = loop skeleton only, NO DMA (DCE / overhead control)
//                   3 = GM -> UB read, folded every chunk (live consumer)
//                   4 = GM -> UB read, consumer removed (read DCE control)
//   par[1] = totalBytes  bytes to move across ALL blocks; per-block slice is
//                        totalBytes / GetBlockNum() computed at RUN time so the
//                        real traffic is independent of the launched block count.
//   par[2] = chunkBytes  one DMA per chunk
//   par[3] = reserved
//
// Instrument: in-kernel GetSystemCycle() only (SYS_CNT).  The timed window is
// opened after the UB prologue and closed after an explicit MTE barrier, so the
// number is "ticks until the last DMA retired", not "ticks until the last issue".
//
// The write target is an INPUT tensor (`buf`): InferShape cannot size a 1 GiB
// output, but the caller already knows the input shape, and GM memory is GM
// memory.  Nothing else reads `buf`.
#include "kernel_operator.h"
#include "hbm_tiling.h"

using namespace AscendC;

namespace {

constexpr int32_t kRow = 16;          // int32 telemetry slots per block
constexpr int32_t kUbBytes = 65536;   // UB staging buffer, >= largest chunk

__aicore__ inline int64_t Cyc()
{
    return (int64_t)GetSystemCycle();
}

__aicore__ inline void Body(const HbmTiling &td, GM_ADDR parGm, GM_ADDR bufGm, GM_ADDR outGm)
{
    (void)td;
    __gm__ int32_t *pp = reinterpret_cast<__gm__ int32_t *>(parGm);
    const int32_t mode = pp[0];
    const int64_t totalBytes = (int64_t)pp[1];
    const int32_t chunkBytes = pp[2];

    const int32_t bid = (int32_t)GetBlockIdx();
    const int32_t nb = (int32_t)GetBlockNum();

    GlobalTensor<int32_t> go;
    go.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t *>(outGm));
    const int32_t ob = (bid & 63) * kRow;
    for (int32_t i = 0; i < kRow; ++i) {
        go.SetValue(ob + i, 0);
    }
    go.SetValue(ob + 6, bid);
    go.SetValue(ob + 2, nb);
    go.SetValue(ob + 8, mode);

    GlobalTensor<int32_t> gb;
    gb.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t *>(bufGm));

    TPipe pipe;
    TBuf<TPosition::VECCALC> ubBuf;
    pipe.InitBuffer(ubBuf, kUbBytes);
    LocalTensor<int32_t> ub = ubBuf.Get<int32_t>();

    const int32_t chunkElems = chunkBytes / 4;
    const int64_t perCore = (nb > 0) ? (totalBytes / (int64_t)nb) : 0;
    const int64_t nChunk = (chunkBytes > 0) ? (perCore / (int64_t)chunkBytes) : 0;
    const int64_t base = (int64_t)bid * perCore / 4;   // element offset

    // Prologue (outside the window): make UB a known, non-zero pattern.
    if (chunkElems > 0 && chunkElems <= kUbBytes / 4) {
        Duplicate(ub, (int32_t)0x3F800000, chunkElems);
    }
    PipeBarrier<PIPE_ALL>();

    int64_t wsum = 0;
    const int64_t t0 = Cyc();
    if (mode == 0 || mode == 1) {
        for (int64_t k = 0; k < nChunk; ++k) {
            DataCopy(gb[base + k * chunkElems], ub, (uint32_t)chunkElems);
        }
        SetFlag<HardEvent::MTE3_V>(0);
        WaitFlag<HardEvent::MTE3_V>(0);
    }
    if (mode == 1 || mode == 3 || mode == 4) {
        for (int64_t k = 0; k < nChunk; ++k) {
            DataCopy(ub, gb[base + k * chunkElems], (uint32_t)chunkElems);
            if (mode != 4) {
                wsum += (int64_t)ub.GetValue((int32_t)(k & 7));
            }
        }
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
    }
    if (mode == 2) {
        // No DMA at all: same loop trip count, one cheap live consumer per trip.
        for (int64_t k = 0; k < nChunk; ++k) {
            wsum += (int64_t)ub.GetValue((int32_t)(k & 7));
        }
    }
    const int64_t t1 = Cyc();

    const int64_t dt = t1 - t0;
    go.SetValue(ob + 0, (int32_t)dt);
    go.SetValue(ob + 1, 1);                       // ok flag
    go.SetValue(ob + 3, chunkBytes);
    go.SetValue(ob + 4, (int32_t)(perCore & 0x7FFFFFFF));
    go.SetValue(ob + 5, (int32_t)(wsum & 0x7FFFFFFF));
    go.SetValue(ob + 7, (int32_t)nChunk);
    go.SetValue(ob + 9, (int32_t)(nb * perCore & 0x7FFFFFFF));
}

}  // namespace

extern "C" __global__ __aicore__ void hbm_stream(
    GM_ADDR par, GM_ADDR buf, GM_ADDR out, GM_ADDR workspace, GM_ADDR tiling)
{
    // AIV-only: blockDim counts AIV blocks (910B3 => 40 for 20 AI Cores).
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    (void)workspace;
    REGISTER_TILING_DEFAULT(HbmTiling);
    GET_TILING_DATA_WITH_STRUCT(HbmTiling, td, tiling);
    Body(td, par, buf, out);
}
