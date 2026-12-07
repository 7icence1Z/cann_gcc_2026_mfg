#include "kernel_operator.h"
#include "radius_tiling.h"
#include "tiling_key_radius.h"

using namespace AscendC;

namespace {
constexpr int64_t BoxCount = 32;
constexpr int64_t MinimumIndexedPoints = 512;
constexpr int64_t MinimumRemainingQueries = 4;
constexpr uint64_t CacheLineBytes = 64;
constexpr int64_t LineSlots = CacheLineBytes / sizeof(int64_t);

struct OutputSlice {
    int64_t begin0, end0, begin1, end1;
};

__aicore__ inline int64_t LineCut(int64_t slot, int64_t skew) {
    return (slot + skew) / LineSlots * LineSlots - skew;
}

__aicore__ inline int64_t QueryBatch(__gm__ const int64_t *ptr, int64_t batches, int64_t query) {
    int64_t begin = 0, end = batches;
    while (begin < end) {
        const int64_t mid = (begin + end) / 2;
        if (ptr[mid + 1] > query) {
            end = mid;
        } else {
            begin = mid + 1;
        }
    }
    return begin;
}

template <int D>
__aicore__ inline float AddSquares(float xx, float dy, float dz) {
    const volatile float yy = dy * dy;
    const volatile float xy = xx + yy;
    if (D == 2) {
        return xy;
    }
    const volatile float zz = dz * dz;
    return xy + zz;
}

template <int D>
struct Bounds {
    float low[D];
    float high[D];

    __aicore__ inline bool Misses(const float (&q)[D], float radius2) const {
        float delta[D];
        for (int axis = 0; axis < D; ++axis) {
            const float v = q[axis];
            delta[axis] = v < low[axis] ? low[axis] - v : (v > high[axis] ? high[axis] - v : 0.0f);
        }
        // Same FP32 operation order as point testing, applied to smaller magnitudes.
        const volatile float xx = delta[0] * delta[0];
        return AddSquares<D>(xx, delta[1], D == 3 ? delta[2] : 0.0f) > radius2;
    }
};

template <typename T, int D, bool Clipped>
struct BatchSearch {
    __gm__ const T *x;
    __gm__ const T *y;
    __gm__ int64_t *outQuery;
    __gm__ int64_t *outRef;
    uint32_t k;
    bool ignoreSelf;
    float radius2;
    OutputSlice slice;

    __aicore__ inline void BuildBounds(int64_t left, int64_t right, int64_t width, Bounds<D> *boxes) {
        int64_t index = 0;
        for (int64_t start = left; start < right; start += width) {
            auto &box = boxes[index++];
            for (int axis = 0; axis < D; ++axis) {
                box.low[axis] = box.high[axis] = static_cast<float>(x[start * D + axis]);
            }
            const int64_t end = start + width < right ? start + width : right;
            for (int64_t j = start + 1; j < end; ++j) {
                for (int axis = 0; axis < D; ++axis) {
                    const float value = static_cast<float>(x[j * D + axis]);
                    if (value < box.low[axis]) {
                        box.low[axis] = value;
                    }
                    if (value > box.high[axis]) {
                        box.high[axis] = value;
                    }
                }
            }
        }
    }

    __aicore__ inline void Store(int64_t slot, int64_t i, int64_t j) {
        if (!Clipped || (slot >= slice.begin0 && slot < slice.end0)) {
            outQuery[slot] = i;
        }
        if (!Clipped || (slot >= slice.begin1 && slot < slice.end1)) {
            outRef[slot] = j;
        }
    }

    __aicore__ inline void Pad(int64_t start, int64_t end) {
        for (int64_t slot = start; slot < end; ++slot) {
            Store(slot, -1, -1);
        }
    }

    __aicore__ inline bool Accept(int64_t j, const float (&q)[D]) const {
        const auto *p = x + j * D;
        const float dx = static_cast<float>(p[0]) - q[0];
        const volatile float xx = dx * dx;
        if (xx > radius2) {
            return false;
        }
        const float dy = static_cast<float>(p[1]) - q[1];
        const float dz = D == 3 ? static_cast<float>(p[2]) - q[2] : 0.0f;
        return AddSquares<D>(xx, dy, dz) <= radius2;
    }

    template <bool Indexed>
    __aicore__ inline int64_t Search(int64_t i, int64_t left, int64_t right, int64_t width,
                                    const Bounds<D> *boxes) {
        float query[D];
        for (int axis = 0; axis < D; ++axis) {
            query[axis] = static_cast<float>(y[i * D + axis]);
        }
        const int64_t start = i * k;
        const int64_t self = ignoreSelf ? i : -1;
        int64_t found = 0;
        int64_t index = 0;
        for (int64_t from = left; from < right; from += width) {
            if (Indexed && boxes[index++].Misses(query, radius2)) {
                continue;
            }
            const int64_t end = from + width < right ? from + width : right;
            for (int64_t j = from; j < end; ++j) {
                if (j != self && Accept(j, query)) {
                    const int64_t slot = start + found;
                    Store(slot, i, j);
                    if (++found == k) {
                        return found;
                    }
                }
            }
        }
        Pad(start + found, start + k);
        return found;
    }

    __aicore__ inline void Run(int64_t first, int64_t last, int64_t left, int64_t right) {
        const int64_t count = right - left;
        if (count == 0) {
            Pad(first * k, last * k);
            return;
        }
        while (first < last) {
            const int64_t hits = Search<false>(first++, left, right, count, nullptr);
            if (count >= MinimumIndexedPoints && last - first >= MinimumRemainingQueries && hits < k) {
                break;
            }
        }
        if (first == last) {
            return;
        }
        Bounds<D> boxes[BoxCount];
        const int64_t width = (count + BoxCount - 1) / BoxCount;
        BuildBounds(left, right, width, boxes);
        for (; first < last; ++first) {
            Search<true>(first, left, right, width, boxes);
        }
    }
};

template <typename T, int D, bool Clipped>
__aicore__ inline void RunBatches(GM_ADDR x, GM_ADDR y, __gm__ const int64_t *px,
                                 __gm__ const int64_t *py, __gm__ int64_t *out,
                                 const RadiusTilingData &td, int64_t first, int64_t last,
                                 const OutputSlice &slice = {}) {
    BatchSearch<T, D, Clipped> search{
        reinterpret_cast<__gm__ const T *>(x), reinterpret_cast<__gm__ const T *>(y),
        out, out + static_cast<int64_t>(td.yPoints) * td.limit,
        td.limit, (td.pointMode & 1u) != 0, td.radius * td.radius, slice};
    if (td.radius == 0.0f) {
        search.Pad(first * td.limit, last * td.limit);
        return;
    }
    if (first < py[0]) {
        const int64_t stop = py[0] < last ? py[0] : last;
        search.Pad(first * td.limit, stop * td.limit);
        first = stop;
        if (first == last) {
            return;
        }
    }
    int64_t batch = QueryBatch(py, td.yBatches, first);
    while (first < last && batch < td.yBatches) {
        const int64_t end = py[batch + 1];
        const int64_t stop = end < last ? end : last;
        if (first < stop) {
            int64_t left = 0, right = 0;
            if (batch < td.xBatches) {
                left = px[batch];
                right = px[batch + 1];
                if (left < 0 || right < left || right > td.xPoints) {
                    left = right = 0;
                }
            }
            search.Run(first, stop, left, right);
            first = stop;
        }
        ++batch;
    }
    search.Pad(first * td.limit, last * td.limit);
}

template <typename T, int D>
__aicore__ inline bool RunOutput(GM_ADDR x, GM_ADDR y, __gm__ const int64_t *px,
                                 __gm__ const int64_t *py, __gm__ int64_t *out,
                                 const RadiusTilingData &td, int64_t id, int64_t blocks,
                                 int64_t skew) {
    const int64_t m = td.yPoints, k = td.limit, slots = m * k;
    if (skew == 0 && slots % LineSlots == 0) {
        const int64_t groups = m / td.queryTile;
        const int64_t first = groups * id / blocks * td.queryTile;
        const int64_t last = groups * (id + 1) / blocks * td.queryTile;
        if (first == last) {
            return false;
        }
        RunBatches<T, D, false>(x, y, px, py, out, td, first, last);
        return true;
    }

    // Give each split enough output and queries to amortize rescanning boundary queries.
    const int64_t bySlots = slots / RadiusSplitSlotsPerBlock;
    const int64_t byQueries = m / RadiusSplitQueriesPerBlock;
    const int64_t splitLimit = bySlots < byQueries ? bySlots : byQueries;
    const int64_t active = blocks < splitLimit ? blocks : splitLimit;
    if (active <= 1) {
        if (id != 0) {
            return false;
        }
        RunBatches<T, D, false>(x, y, px, py, out, td, 0, m);
        return true;
    }
    if (id >= active) {
        return false;
    }

    const int64_t row1Skew = (skew + slots) % LineSlots;
    const int64_t seam = slots - row1Skew;
    const int64_t start = slots * id / active, stop = slots * (id + 1) / active;
    const bool isLast = id + 1 == active;
    const OutputSlice cut{
        id == 0 ? 0 : LineCut(start, skew), isLast ? seam : LineCut(stop, skew),
        id == 0 ? 0 : LineCut(start, row1Skew), isLast ? slots : LineCut(stop, row1Skew)};
    const int64_t first = cut.begin0 < cut.begin1 ? cut.begin0 : cut.begin1;
    const int64_t last = cut.end0 > cut.end1 ? cut.end0 : cut.end1;
    RunBatches<T, D, true>(x, y, px, py, out, td, first / k, (last + k - 1) / k, cut);
    if (id == 0 && seam != slots) {
        // One writer owns the physical line spanning the end of row 0 and the start of row 1.
        RunBatches<T, D, true>(x, y, px, py, out, td, seam / k, m, {seam, slots, 0, 0});
    }
    return true;
}
}

template <typename DT_X>
__global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptr_x, GM_ADDR ptr_y, GM_ADDR out,
                                 GM_ADDR workspace, GM_ADDR tiling) {
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, td, tiling);
    (void)workspace;
    const int64_t blocks = GetBlockNum(), id = GetBlockIdx();
    if (td.limit == 0 || blocks < 1 || id < 0 || id >= blocks) {
        return;
    }
    const int64_t skew = (reinterpret_cast<uint64_t>(out) % CacheLineBytes) / sizeof(int64_t);
    const auto *px = reinterpret_cast<__gm__ const int64_t *>(ptr_x);
    const auto *py = reinterpret_cast<__gm__ const int64_t *>(ptr_y);
    auto *indices = reinterpret_cast<__gm__ int64_t *>(out);
    const bool wrote = (td.pointMode >> 1) == 2
        ? RunOutput<DT_X, 2>(x, y, px, py, indices, td, id, blocks, skew)
        : RunOutput<DT_X, 3>(x, y, px, py, indices, td, id, blocks, skew);
    if (wrote) {
        GlobalTensor<int64_t> written;
        written.SetGlobalBuffer(indices);
        DataCacheCleanAndInvalid<int64_t, CacheLine::ENTIRE_DATA_CACHE, DcciDst::CACHELINE_OUT>(written);
    }
}
