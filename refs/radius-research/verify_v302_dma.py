"""Check the real v302 kernel under an asynchronous UB-to-GM copy model."""

from search_tp2_host_chain import entry, fixtures, ref, run


TARGET = entry.ROOT / "ops/radius/v302-multibatch-dma"
BASE = entry.ROOT / "ops/radius/v301-pair-batch-gate"

STUB_DMA = r"""
namespace AscendC {
enum class HardEvent { S_MTE3, MTE3_S };
enum class TPosition { VECOUT };
struct DmaMove {
    int64_t *destination;
    const int64_t *source;
    size_t count;
};
static std::vector<DmaMove> pending;
static bool signaled = false;
static bool canCopy = false;
static uint32_t copied = 0;

template <typename T> struct LocalTensor {
    T *base = nullptr;
    size_t index = 0, size = 0;
    LocalTensor operator[](size_t i) const { return {base, index + i, size}; }
    void SetValue(size_t i, T value) {
        assert(pending.empty() && index + i < size);
        base[index + i] = value;
    }
};
template<TPosition P> struct TBuf {
    std::vector<int64_t> data;
    template<typename T> LocalTensor<T> Get() { return {data.data(), 0, data.size()}; }
};
struct TPipe {
    template<TPosition P> bool InitBuffer(TBuf<P> &buf, uint32_t bytes) {
        assert(bytes % 32 == 0);
        buf.data.resize(bytes / sizeof(int64_t));
        return true;
    }
    int32_t FetchEventID(HardEvent event) { return static_cast<int32_t>(event); }
    ~TPipe() { assert(pending.empty() && !canCopy && !signaled); }
};
template<HardEvent E> void SetFlag(int32_t id) {
    assert(id == static_cast<int32_t>(E) && !signaled);
    signaled = true;
}
template<HardEvent E> void WaitFlag(int32_t id) {
    assert(id == static_cast<int32_t>(E) && signaled);
    signaled = false;
    if constexpr (E == HardEvent::S_MTE3) {
        assert(!canCopy && pending.empty());
        canCopy = true;
    } else {
        assert(canCopy && pending.size() == 2);
        for (auto &move : pending) {
            for (size_t i = 0; i < move.count; ++i) {
                assert(move.destination[i] == 424242);
                move.destination[i] = move.source[i];
            }
            copied += move.count;
        }
        pending.clear();
        canCopy = false;
    }
}
struct DataCopyExtParams {
    uint16_t blockCount;
    uint32_t blockLen, srcStride, dstStride, rsv;
};
void DataCopyPad(const GlobalTensor<int64_t> &dst, const LocalTensor<int64_t> &src,
                 const DataCopyExtParams &params) {
    assert(canCopy && params.blockCount == 1 && params.srcStride == 0 && params.dstStride == 0);
    const size_t count = params.blockLen / sizeof(int64_t);
    assert(src.index % 4 == 0 && count > 0 && count <= 256 && src.index + count <= src.size);
    pending.push_back({dst.ptr, src.base + src.index, count});
}
}
"""

CHECK_LAUNCH = r"""
        const auto assigned = (c.M * (bid + 1) / bn) - (c.M * bid / bn);
        const auto expectedCopies = (c.bx > 1 || c.by > 1) ? 2 * c.K * assigned : 0;
        assert(AscendC::copied == expectedCopies);
        AscendC::copied = 0;
"""


def main():
    for name in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
        assert (BASE / name).read_bytes() == (TARGET / name).read_bytes(), name
    cases = list(fixtures())
    for k in (1, 7, 255, 256, 257, 785):
        for d in (2, 3):
            for fp16 in (0, 1):
                for r in (0.0, 2.0):
                    points = [(0,) * d] * 15
                    cases.append(ref.case("dma_tail", d, k, r, True, [0, 7, 7, 15],
                                          [0, 4, 10, 15], points, points, fp16=fp16))
    stub = entry.STUB.replace("    void SetGlobalBuffer(T *) {}",
                              "    T *ptr = nullptr;\n"
                              "    void SetGlobalBuffer(T *p) { ptr = p; }\n"
                              "    GlobalTensor operator[](size_t i) const { return {ptr + i}; }")
    old, old_meta, old_rejected = run(cases, len(cases), package=BASE)
    new, new_meta, new_rejected = run(cases, len(cases), package=TARGET,
                                      host_stub=stub + STUB_DMA, launch_check=CHECK_LAUNCH)
    assert not old_rejected and not new_rejected and old_meta == new_meta
    assert old == new and len(new) == 4 * len(cases)
    expected = [ref.oracle(c).tolist() for c in cases]
    for (i, bn), got in new.items():
        assert got["out"] == expected[i] and not got["CAN"] and not got["UNW"], (i, bn)
    single = 4 * sum(len(c["px"]) == len(c["py"]) == 2 for c in cases)
    print(f"{len(new)} executions correct: {len(new) - single} use DMA, {single} use the original scalar path")
    print("Copy ownership, full coverage, partial tile lengths and UB reuse checked")


if __name__ == "__main__":
    main()
