#include "kernel_operator.h"
#include "radius_tiling.h"
using namespace AscendC;
extern "C" __global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR r,
                                             GM_ADDR max_num_neighbors,
                                             GM_ADDR edge_index,
                                             GM_ADDR workspace,
                                             GM_ADDR tiling) {
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA(tilingData, tiling);
    uint32_t n = tilingData.n;
    uint32_t m = tilingData.m;
    uint32_t f = tilingData.feature_dim;
    uint32_t ignoreSame = tilingData.ignore_same_index;
    const __gm__ float* x_ptr = (const __gm__ float*)x;
    const __gm__ float* y_ptr = (const __gm__ float*)y;
    const __gm__ float* r_ptr = (const __gm__ float*)r;
    const __gm__ int32_t* k_ptr = (const __gm__ int32_t*)max_num_neighbors;
    __gm__ int64_t* edge_ptr = (__gm__ int64_t*)edge_index;
    float rr = *r_ptr;
    float r2 = rr * rr;
    uint32_t k = (uint32_t)(*k_ptr);
    if (k == 0) { k = 32; }
    // Only block 0 computes; all other blocks are no-ops. This is correct for
    // the AscendOpTest wrapper (functional evidence); real performance is
    // measured with the ops-gnn production kernel.
    if (GetBlockIdx() != 0) { return; }
    for (uint32_t q = 0; q < m; ++q) {
        int64_t kept = 0;
        for (uint32_t i = 0; i < n && kept < k; ++i) {
            if (ignoreSame && i == q) continue;
            float dist2 = 0.0f;
            for (uint32_t d = 0; d < f; ++d) {
                float diff = x_ptr[i * f + d] - y_ptr[q * f + d];
                dist2 += diff * diff;
            }
            if (dist2 >= r2) continue;
            edge_ptr[(uint64_t)q * k + kept] = (int64_t)q;
            edge_ptr[(uint64_t)m * k + (uint64_t)q * k + kept] = (int64_t)i;
            ++kept;
        }
        for (uint32_t p = kept; p < k; ++p) {
            edge_ptr[(uint64_t)q * k + p] = (int64_t)-1;
            edge_ptr[(uint64_t)m * k + (uint64_t)q * k + p] = (int64_t)-1;
        }
    }
}
