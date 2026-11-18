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

struct SlotSlice {
    int64_t begin0, end0;
    int64_t begin1, end1;
};

template <bool Clipped>
__aicore__ inline void StorePair(__gm__ int64_t *row0, __gm__ int64_t *row1, int64_t slot,
                                int64_t query, int64_t reference, const SlotSlice &slice) {
    if (!Clipped || (slot >= slice.begin0 && slot < slice.end0)) {
        row0[slot] = query;
    }
    if (!Clipped || (slot >= slice.begin1 && slot < slice.end1)) {
        row1[slot] = reference;
    }
}

template <typename T, int D, bool Clipped = false>
__aicore__ inline void Scan(__gm__ const T *x, __gm__ const T *y, __gm__ const int64_t *px,
                           __gm__ const int64_t *py, __gm__ int64_t *out,
                           const RadiusTilingData &td, int64_t first, int64_t last,
                           const SlotSlice &slice = {}) {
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
                        StorePair<Clipped>(out, referenceRow, offset + count, q, j, slice);
                        if (++count == k) {
                            break;
                        }
                    }
                }
            }
            for (; count < k; ++count) {
                StorePair<Clipped>(out, referenceRow, offset + count, -1, -1, slice);
            }
        }
        ++batch;
    }
}

template <typename T, int D>
__aicore__ inline void ScanSplit(__gm__ const T *x, __gm__ const T *y, __gm__ const int64_t *px,
                                __gm__ const int64_t *py, __gm__ int64_t *out,
                                const RadiusTilingData &td, int64_t block, int64_t blocks,
                                int64_t slots, int64_t tail) {
    const int64_t alignedEnd = slots - tail;
    const int64_t cutBegin = (slots * block / blocks) / RadiusSlotsPerCacheLine * RadiusSlotsPerCacheLine;
    const bool last = block + 1 == blocks;
    const int64_t cutEnd = last ? alignedEnd :
                           (slots * (block + 1) / blocks) / RadiusSlotsPerCacheLine * RadiusSlotsPerCacheLine;
    // Shift interior row-1 cuts so their physical addresses are aligned too.
    const SlotSlice slice{cutBegin, cutEnd, block == 0 ? 0 : cutBegin - tail,
                         last ? slots : cutEnd - tail};
    const int64_t limit = last ? slots : cutEnd;
    const int64_t k = td.neighbors;
    Scan<T, D, true>(x, y, px, py, out, td, slice.begin1 / k, (limit + k - 1) / k, slice);
    if (block == 0) {
        // The shared line at the row seam belongs to the block writing the start of row 1.
        const SlotSlice seam{alignedEnd, slots, 0, 0};
        Scan<T, D, true>(x, y, px, py, out, td, alignedEnd / k, td.queryCount, seam);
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
    const int64_t slots = static_cast<int64_t>(td.queryCount) * td.neighbors;
    const int64_t tail = slots % RadiusSlotsPerCacheLine;
    const bool aligned = reinterpret_cast<uint64_t>(out) % RadiusCacheLineBytes == 0;
    const int64_t bySlots = slots / RadiusSlotsPerSplitBlock;
    const int64_t byQueries = td.queryCount / RadiusQueriesPerSplitBlock;
    const int64_t splitLimit = bySlots < byQueries ? bySlots : byQueries;
    const int64_t splitBlocks = blocks < splitLimit ? blocks : splitLimit;
    const bool split = aligned && tail != 0 && splitBlocks > 1;
    const int64_t grain = td.queriesPerGroup;
    if (split) {
        if (block >= splitBlocks) {
            return;
        }
    } else if (blocks > 1 && tail == 0 && aligned) {
        const int64_t groups = td.queryCount / grain;
        first = (groups * block / blocks) * grain;
        last = (groups * (block + 1) / blocks) * grain;
    // shortcut: keep a single writer on unaligned base addresses until their edge lines are partitioned.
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
    if (split) {
        if (td.dimension == 2) {
            ScanSplit<DT_X, 2>(points, queries, px, py, indices, td, block, splitBlocks, slots, tail);
        } else {
            ScanSplit<DT_X, 3>(points, queries, px, py, indices, td, block, splitBlocks, slots, tail);
        }
    } else if (td.dimension == 2) {
        Scan<DT_X, 2>(points, queries, px, py, indices, td, first, last);
    } else {
        Scan<DT_X, 3>(points, queries, px, py, indices, td, first, last);
    }
    GlobalTensor<int64_t> output;
    output.SetGlobalBuffer(indices);
    DataCacheCleanAndInvalid<int64_t, CacheLine::ENTIRE_DATA_CACHE, DcciDst::CACHELINE_OUT>(output);
}
