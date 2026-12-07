#include "kernel_operator.h"
#include "radius_tiling.h"
#include "tiling_key_radius.h"

using namespace AscendC;

namespace {
__aicore__ inline int64_t FirstBatch(__gm__ const int64_t *ends, int64_t batches, int64_t query) {
    int64_t lo = 0;
    int64_t hi = batches;
    while (lo < hi) {
        const int64_t mid = lo + (hi - lo) / 2;
        if (ends[mid + 1] <= query) {
            lo = mid + 1;
        } else {
            hi = mid;
        }
    }
    return lo;
}

template <typename T, int D>
__aicore__ inline bool WithinRadius(__gm__ const T *point, const float *query, float radiusSquared) {
    const float dx = static_cast<float>(point[0]) - query[0];
    // Separate FP32 operations preserve the inclusive comparison at the boundary.
    const volatile float xx = dx * dx;
    if (xx > radiusSquared) {
        return false;
    }
    const float dy = static_cast<float>(point[1]) - query[1];
    const volatile float yy = dy * dy;
    const volatile float xy = xx + yy;
    if (D == 2) {
        return xy <= radiusSquared;
    }
    const float dz = static_cast<float>(point[2]) - query[2];
    const volatile float zz = dz * dz;
    return xy + zz <= radiusSquared;
}

template <typename T, int D>
__aicore__ inline void Scan(__gm__ const T *x, __gm__ const T *y, __gm__ const int64_t *px,
                           __gm__ const int64_t *py, __gm__ int64_t *out,
                           const RadiusTilingData &td, int64_t first, int64_t last) {
    const int64_t k = td.neighbors;
    __gm__ int64_t *referenceRow = out + static_cast<int64_t>(td.queryCount) * k;
    const float radiusSquared = td.radius * td.radius;
    int64_t batch = FirstBatch(py, td.queryBatches, first);
    for (int64_t q = first; q < last;) {
        const bool hasQueryBatch = batch < td.queryBatches;
        const int64_t batchEnd = hasQueryBatch ? py[batch + 1] : last;
        const int64_t stop = batchEnd < last ? batchEnd : last;
        if (stop <= q) {
            ++batch;
            continue;
        }
        int64_t left = 0;
        int64_t right = 0;
        if (td.radius > 0.0f && hasQueryBatch && batch < td.referenceBatches) {
            left = px[batch];
            right = px[batch + 1];
            if (left < 0 || right > td.referenceCount || left > right) {
                left = right = 0;
            }
        }

        for (; q < stop; ++q) {
            const int64_t offset = q * k;
            int64_t count = 0;
            if (left < right) {
                const float query[3] = {static_cast<float>(y[q * D]),
                                        static_cast<float>(y[q * D + 1]),
                                        D == 3 ? static_cast<float>(y[q * D + 2]) : 0.0f};
                const int64_t skip = td.excludeDiagonal ? q : -1;
                for (int64_t j = left; j < right; ++j) {
                    if (j != skip && WithinRadius<T, D>(x + j * D, query, radiusSquared)) {
                        out[offset + count] = q;
                        referenceRow[offset + count] = j;
                        if (++count == k) {
                            break;
                        }
                    }
                }
            }
            for (; count < k; ++count) {
                out[offset + count] = -1;
                referenceRow[offset + count] = -1;
            }
        }
        ++batch;
    }
}
}

template <typename DT_X>
__global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
                                 GM_ADDR workspace, GM_ADDR tiling) {
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    (void)workspace;
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, td, tiling);
    const int64_t blocks = GetBlockNum();
    const int64_t block = GetBlockIdx();
    if (blocks <= 0 || block < 0 || block >= blocks || td.neighbors == 0) {
        return;
    }
    int64_t first = 0;
    int64_t last = td.queryCount;
    // Scalar stores write back a full cache line. Both output rows must align before splitting work.
    // shortcut: use one writer on unaligned output until a cache-safe parallel store is verified on device.
    const int64_t grain = td.queriesPerGroup;
    if (blocks > 1 && td.queryCount % grain == 0 &&
        reinterpret_cast<uint64_t>(out) % RadiusCacheLineBytes == 0) {
        const int64_t groups = td.queryCount / grain;
        first = (groups * block / blocks) * grain;
        last = (groups * (block + 1) / blocks) * grain;
    } else if (block != 0) {
        return;
    }
    if (first == last) {
        return;
    }
    auto *points = reinterpret_cast<__gm__ const DT_X *>(x);
    auto *queries = reinterpret_cast<__gm__ const DT_X *>(y);
    auto *px = reinterpret_cast<__gm__ const int64_t *>(ptr_x);
    auto *py = reinterpret_cast<__gm__ const int64_t *>(ptr_y);
    auto *indices = reinterpret_cast<__gm__ int64_t *>(out);
    if (td.dimension == 2) {
        Scan<DT_X, 2>(points, queries, px, py, indices, td, first, last);
    } else {
        Scan<DT_X, 3>(points, queries, px, py, indices, td, first, last);
    }
    GlobalTensor<int64_t> output;
    output.SetGlobalBuffer(indices);
    DataCacheCleanAndInvalid<int64_t, CacheLine::ENTIRE_DATA_CACHE, DcciDst::CACHELINE_OUT>(output);
}
