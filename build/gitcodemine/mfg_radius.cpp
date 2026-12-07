#include "kernel_operator.h"
#include "radius_tiling.h"
#include "tiling_key_radius.h"

namespace {
using namespace AscendC;

constexpr uint32_t kTile = 512;
constexpr uint32_t kRepeat = 64;

template <typename I>
__aicore__ inline I Min(I a, I b)
{
    return a < b ? a : b;
}

template <HardEvent Event>
__aicore__ inline void Sync()
{
    const auto id = GetTPipePtr()->FetchEventID(Event);
    SetFlag<Event>(id);
    WaitFlag<Event>(id);
}

template <typename T, uint32_t D>
class KernelRadius {
public:
    __aicore__ inline void Run(GM_ADDR x, GM_ADDR y, GM_ADDR ptrX, GM_ADDR ptrY, GM_ADDR out,
        const RadiusTilingData &data)
    {
        x_.SetGlobalBuffer(reinterpret_cast<__gm__ T *>(x));
        y_.SetGlobalBuffer(reinterpret_cast<__gm__ T *>(y));
        ptrX_.SetGlobalBuffer(reinterpret_cast<__gm__ int64_t *>(ptrX));
        ptrY_.SetGlobalBuffer(reinterpret_cast<__gm__ int64_t *>(ptrY));
        out_.SetGlobalBuffer(reinterpret_cast<__gm__ int64_t *>(out));
        slots_ = data.queries * data.neighbors;
        pipe_.InitBuffer(queryOut_, kTile * sizeof(int64_t));
        pipe_.InitBuffer(refOut_, kTile * sizeof(int64_t));

        const uint32_t block = GetBlockIdx();
        const uint32_t groupsBefore = block * data.groupsPerCore + Min(block, data.extraGroups);
        const uint32_t groups = data.groupsPerCore + (block < data.extraGroups);
        const uint32_t first = groupsBefore * data.rowsPerGroup;
        const uint32_t end = Min((groupsBefore + groups) * data.rowsPerGroup, data.queries);
        if (data.zeroRadius) {
            Pad(first * data.neighbors, (end - first) * data.neighbors);
            return;
        }
        InitSearch();
        uint64_t batch = FindBatch(first, data.batchY);
        uint32_t next = static_cast<uint32_t>(ptrY_.GetValue(batch + 1));
        uint32_t lo = 0;
        uint32_t hi = 0;
        for (uint32_t row = first; row < end; ++row) {
            while (row >= next) {
                ++batch;
                next = static_cast<uint32_t>(ptrY_.GetValue(batch + 1));
            }
            if (row == first || row == static_cast<uint32_t>(ptrY_.GetValue(batch))) {
                lo = batch < data.batchX ? static_cast<uint32_t>(ptrX_.GetValue(batch)) : 0;
                hi = batch < data.batchX ? static_cast<uint32_t>(ptrX_.GetValue(batch + 1)) : 0;
            }
            Query(row, lo, hi, data);
        }
    }

private:
    __aicore__ inline uint64_t FindBatch(uint32_t row, uint64_t batches)
    {
        uint64_t lo = 0;
        uint64_t hi = batches;
        while (lo + 1 < hi) {
            const uint64_t mid = lo + (hi - lo) / 2;
            if (ptrY_.GetValue(mid) <= row) {
                lo = mid;
            } else {
                hi = mid;
            }
        }
        return lo;
    }

    __aicore__ inline void InitSearch()
    {
        pipe_.InitBuffer(raw_, kTile * D * sizeof(T));
        if constexpr (sizeof(T) != sizeof(float)) {
            pipe_.InitBuffer(converted_, kTile * D * sizeof(float));
        }
        pipe_.InitBuffer(axes_, kTile * D * sizeof(float));
        pipe_.InitBuffer(delta_, kTile * D * sizeof(float));
        pipe_.InitBuffer(ids_, kTile * sizeof(int32_t));
        pipe_.InitBuffer(offsets_, kTile * sizeof(int32_t));
        pipe_.InitBuffer(packed_, kTile * sizeof(int32_t));
        pipe_.InitBuffer(bits_, kTile / 8);
        CreateVecIndex(ids_.Get<int32_t>(), int32_t(0), kTile);
        PipeBarrier<PIPE_V>();
        Muls(offsets_.Get<int32_t>(), ids_.Get<int32_t>(), int32_t(D * sizeof(float)), kTile);
    }

    __aicore__ inline void Load(uint32_t start, uint32_t count)
    {
        if (cachedStart_ == start && cachedCount_ == count) {
            return;
        }
        auto raw = raw_.Get<T>();
        Sync<HardEvent::V_MTE2>();
        DataCopyPad(raw, x_[start * D], {1, uint32_t(count * D * sizeof(T)), 0, 0, 0},
            DataCopyPadExtParams<T>{false, 0, 0, 0});
        Sync<HardEvent::MTE2_V>();
        LocalTensor<float> ref;
        if constexpr (sizeof(T) == sizeof(float)) {
            ref = raw.template ReinterpretCast<float>();
        } else {
            ref = converted_.Get<float>();
            Cast(ref, raw, RoundMode::CAST_NONE, count * D);
        }
        auto axes = axes_.Get<float>();
        if (count % kRepeat != 0) {
            const uint32_t tail = count / kRepeat * kRepeat;
#pragma unroll
            for (uint32_t a = 0; a < D; ++a) {
                Duplicate(axes[a * kTile + tail], 0.0f, kRepeat);
            }
        }
        PipeBarrier<PIPE_V>();
#pragma unroll
        for (uint32_t a = 0; a < D; ++a) {
            Gather(axes[a * kTile], ref, offsets_.Get<uint32_t>(), a * sizeof(float), count);
        }
        cachedStart_ = start;
        cachedCount_ = count;
    }

    __aicore__ inline uint64_t Select(uint32_t count, const float (&q)[D], float radiusSquared)
    {
        const uint32_t lanes = (count + kRepeat - 1) / kRepeat * kRepeat;
        auto axes = axes_.Get<float>();
        auto d = delta_.Get<float>();
        PipeBarrier<PIPE_V>();
#pragma unroll
        for (uint32_t a = 0; a < D; ++a) {
            Adds(d[a * lanes], axes[a * kTile], -q[a], lanes);
        }
        PipeBarrier<PIPE_V>();
        Mul(d, d, d, D * lanes);
#pragma unroll
        for (uint32_t a = 1; a < D; ++a) {
            PipeBarrier<PIPE_V>();
            Add(d, d, d[a * lanes], lanes);
        }
        PipeBarrier<PIPE_V>();
        CompareScalar(bits_.Get<uint8_t>(), d, radiusSquared, CMPMODE::LE, lanes);
        PipeBarrier<PIPE_V>();
        uint64_t hits = 0;
        GatherMask(packed_.Get<int32_t>(), ids_.Get<int32_t>(), bits_.Get<uint32_t>(),
            true, count, {1, 1, 8, 1}, hits);
        return hits;
    }

    __aicore__ inline void Write(uint32_t offset, uint32_t count)
    {
        const DataCopyExtParams copy{1, uint32_t(count * sizeof(int64_t)), 0, 0, 0};
        Sync<HardEvent::S_V>();
        Sync<HardEvent::V_MTE3>();
        DataCopyPad(out_[offset], queryOut_.Get<int64_t>(), copy);
        DataCopyPad(out_[slots_ + offset], refOut_.Get<int64_t>(), copy);
        Sync<HardEvent::MTE3_V>();
    }

    __aicore__ inline void Pad(uint32_t offset, uint32_t count)
    {
        if (count == 0) {
            return;
        }
        const uint32_t fill = Min(count, kTile);
        Duplicate(queryOut_.Get<int32_t>(), int32_t(-1), 2 * fill);
        Duplicate(refOut_.Get<int32_t>(), int32_t(-1), 2 * fill);
        while (count != 0) {
            const uint32_t length = Min(count, kTile);
            Write(offset, length);
            offset += length;
            count -= length;
        }
    }

    __aicore__ inline void Query(uint32_t row, uint32_t lo, uint32_t hi, const RadiusTilingData &data)
    {
        const uint32_t output = row * data.neighbors;
        auto qout = queryOut_.Get<int64_t>();
        auto xout = refOut_.Get<int64_t>();
        uint32_t written = 0;
        uint32_t buffered = 0;
        float q[D];
#pragma unroll
        for (uint32_t a = 0; a < D; ++a) {
            q[a] = static_cast<float>(y_.GetValue(row * D + a));
        }
        Sync<HardEvent::S_V>();
        for (uint32_t tile = lo; tile < hi && written + buffered < data.neighbors; tile += kTile) {
            const uint32_t count = Min(kTile, hi - tile);
            Load(tile, count);
            const uint32_t hits = static_cast<uint32_t>(Select(count, q, data.radiusSquared));
            if (hits == 0) {
                continue;
            }
            Sync<HardEvent::V_S>();
            auto ids = packed_.Get<int32_t>();
            for (uint32_t i = 0; i < hits && written + buffered < data.neighbors; ++i) {
                const uint32_t index = tile + ids.GetValue(i);
                if (data.ignoreSame && index == row) {
                    continue;
                }
                qout.SetValue(buffered, static_cast<int64_t>(row));
                xout.SetValue(buffered, static_cast<int64_t>(index));
                ++buffered;
                if (buffered == kTile) {
                    Write(output + written, buffered);
                    written += buffered;
                    buffered = 0;
                }
            }
        }
        if (written + buffered < data.neighbors && buffered != 0) {
            const uint32_t fill = Min(kTile, data.neighbors - written);
            // Preserve gathered indices and use scalar stores for the remainder
            // of the first output tile, which may begin at an unaligned slot.
            for (uint32_t i = buffered; i < fill; ++i) {
                qout.SetValue(i, int64_t(-1));
                xout.SetValue(i, int64_t(-1));
            }
            buffered = fill;
        }
        if (buffered != 0) {
            Write(output + written, buffered);
            written += buffered;
        }
        Pad(output + written, data.neighbors - written);
    }

    TPipe pipe_;
    TBuf<TPosition::VECCALC> raw_, converted_, axes_, delta_, ids_, offsets_, packed_, bits_;
    TBuf<TPosition::VECCALC> queryOut_, refOut_;
    GlobalTensor<T> x_, y_;
    GlobalTensor<int64_t> ptrX_, ptrY_, out_;
    uint32_t slots_ = 0;
    uint32_t cachedStart_ = 0;
    uint32_t cachedCount_ = 0;
};
}

template <typename DT_X>
__global__ __aicore__ void radius(GM_ADDR x, GM_ADDR y, GM_ADDR ptrX, GM_ADDR ptrY, GM_ADDR out,
    GM_ADDR workspace, GM_ADDR tiling)
{
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, data, tiling);
    if (data.dimensions == 2) {
        KernelRadius<DT_X, 2> op;
        op.Run(x, y, ptrX, ptrY, out, data);
    } else {
        KernelRadius<DT_X, 3> op;
        op.Run(x, y, ptrX, ptrY, out, data);
    }
}
