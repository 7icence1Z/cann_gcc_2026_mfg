"""Exercise the submitted host and kernel sources with a CPU SDK stub."""

import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "ops/radius/v210-statement"
sys.path.insert(0, str(ROOT / "tools"))
import contract_oracle as ref


STUB = r"""
#include <algorithm>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include <limits>
#include <vector>
#define __aicore__
#define __global__
#define __gm__
#define REGISTER_TILING_DEFAULT(T)
#define GET_TILING_DATA_WITH_STRUCT(T, name, ptr) const T &name = *reinterpret_cast<const T *>(ptr)
#define KERNEL_TASK_TYPE_DEFAULT(T)
#define ASCENDC_TPL_SEL_PARAM(ctx, dtype) (ctx)->key = (dtype)
#define OP_ADD(T)
using GM_ADDR = uint8_t *;
static int blockId, blockCount;
static uint64_t pointTests, indexedPoints;
namespace AscendC {
int GetBlockIdx() { return blockId; }
int GetBlockNum() { return blockCount; }
enum class CacheLine { ENTIRE_DATA_CACHE };
enum class DcciDst { CACHELINE_OUT };
template <typename T> struct GlobalTensor {
    void SetGlobalBuffer(T *) {}
};
template <typename T, CacheLine mode, DcciDst dst>
void DataCacheCleanAndInvalid(const GlobalTensor<T> &) {}
}
namespace ge {
enum graphStatus { GRAPH_SUCCESS, GRAPH_FAILED };
enum DataType { DT_FLOAT, DT_FLOAT16, DT_INT64 };
enum Format { FORMAT_ND };
}
namespace gert {
struct Shape {
    std::vector<int64_t> dims;
    size_t GetDimNum() const { return dims.size(); }
    int64_t GetDim(size_t i) const { return dims.at(i); }
    void SetDimNum(size_t i) { dims.resize(i); }
    void SetDim(size_t i, int64_t v) { dims.at(i) = v; }
};
struct StorageShape {
    Shape shape;
    const Shape &GetStorageShape() const { return shape; }
};
struct RuntimeAttrs {
    float radius;
    int64_t k;
    bool exclude, present = true;
    const float *GetFloat(int i) const { assert(i == 0); return present ? &radius : nullptr; }
    const int64_t *GetInt(int i) const { assert(i == 1); return present ? &k : nullptr; }
    const bool *GetBool(int i) const { assert(i == 2); return present ? &exclude : nullptr; }
};
struct InferShapeContext {
    Shape y, out;
    const RuntimeAttrs *attrs;
    const Shape *GetInputShape(int i) const { assert(i == 1); return &y; }
    Shape *GetOutputShape(int i) { assert(i == 0); return &out; }
    const RuntimeAttrs *GetAttrs() const { return attrs; }
};
struct InferDataTypeContext {
    ge::DataType dtype = ge::DT_FLOAT;
    void SetOutputDataType(int i, ge::DataType value) { assert(i == 0); dtype = value; }
};
struct Desc {
    ge::DataType dtype;
    ge::DataType GetDataType() const { return dtype; }
};
struct TilingContext {
    StorageShape inputs[4], out;
    Desc descs[2];
    const RuntimeAttrs *attrs;
    void *tiling;
    size_t ws = 99;
    uint32_t blocks = 0, key = 99;
    const StorageShape *GetInputShape(int i) const { return inputs + i; }
    const StorageShape *GetOutputShape(int i) const { assert(i == 0); return &out; }
    const Desc *GetInputDesc(int i) const { return descs + i; }
    const RuntimeAttrs *GetAttrs() const { return attrs; }
    template <typename T> T *GetTilingData() { return static_cast<T *>(tiling); }
    size_t *GetWorkspaceSizes(int i) { assert(i == 1); return &ws; }
    int GetPlatformInfo() const { return 40; }
    void SetBlockDim(uint32_t value) { blocks = value; }
};
}
namespace platform_ascendc {
struct PlatformAscendC {
    explicit PlatformAscendC(int n) : cores(n) {}
    int GetCoreNumAiv() { return cores; }
    int cores;
};
}
"""

DRIVER = r"""
struct HCase {
    int id, d, k, m, n, bx, by, fp16, exclude, same;
    float r;
    const void *x, *y;
    const int64_t *px, *py;
};
__ARRAYS__
static const HCase cases[] = {
__CASES__
};
template <typename T>
void Run(const HCase &c, const RadiusTilingData &td, int blocks, bool fromHost = false) {
    const int64_t elements = 2LL * c.m * c.k;
    constexpr int64_t virgin = 424242;
    std::vector<T> x(c.n * c.d), y(c.m * c.d);
    std::memcpy(x.data(), c.x, x.size() * sizeof(T));
    std::memcpy(y.data(), c.y, y.size() * sizeof(T));
    std::vector<int64_t> expected;
    int alignedWriters = 0;
    int minWriters = std::numeric_limits<int>::max();
    uint64_t alignedTests = 0, alignedIndexed = 0;
    for (int skew = 0; skew < 8; ++skew) {
        pointTests = indexedPoints = 0;
        std::vector<int64_t> out(elements + 32, virgin);
        const uintptr_t aligned = (reinterpret_cast<uintptr_t>(out.data() + 8) + 63) & ~uintptr_t{63};
        const auto begin = reinterpret_cast<int64_t *>(aligned) - out.data() + skew;
        std::vector<int> owners(out.size() / 8 + 2, -1);
        std::vector<int64_t> result(elements, virgin);
        int writers = 0;
        blockCount = blocks;
        for (blockId = blocks - 1; blockId >= 0; --blockId) {
            std::fill(out.begin(), out.end(), virgin);
            radius<T>((GM_ADDR)x.data(), (GM_ADDR)y.data(), (GM_ADDR)c.px, (GM_ADDR)c.py,
                      (GM_ADDR)(out.data() + begin), nullptr, (GM_ADDR)&td);
            const uintptr_t firstLine = reinterpret_cast<uintptr_t>(out.data()) / 64;
            bool wrote = false;
            for (size_t i = 0; i < out.size(); ++i) {
                if (out[i] == virgin) { continue; }
                assert(i >= begin && i < begin + elements && result[i - begin] == virgin);
                const size_t line = reinterpret_cast<uintptr_t>(out.data() + i) / 64 - firstLine;
                assert(owners[line] < 0 || owners[line] == blockId);
                owners[line] = blockId;
                result[i - begin] = out[i];
                wrote = true;
            }
            writers += wrote;
        }
        assert(std::find(result.begin(), result.end(), virgin) == result.end());
        minWriters = std::min(minWriters, writers);
        if (skew == 0) {
            expected = result;
            alignedWriters = writers;
            alignedTests = pointTests;
            alignedIndexed = indexedPoints;
        } else {
            assert(expected == result);
        }
    }
    std::printf("%d %d %d %d %llu %llu", c.id, fromHost ? 0 : blocks, alignedWriters, minWriters,
                static_cast<unsigned long long>(alignedTests), static_cast<unsigned long long>(alignedIndexed));
    for (int64_t value : expected) {
        std::printf(" %lld", static_cast<long long>(value));
    }
    std::printf("\n");
}

template <typename Data>
uint32_t CheckTiling(const Data &td, const HCase &c) {
    if constexpr (sizeof(Data) == 32) {
        static_assert(offsetof(Data, radius) == 0 && offsetof(Data, xPoints) == 4 &&
                      offsetof(Data, yPoints) == 8 && offsetof(Data, xBatches) == 12 &&
                      offsetof(Data, yBatches) == 16 && offsetof(Data, limit) == 20 &&
                      offsetof(Data, pointMode) == 24 && offsetof(Data, queryTile) == 28);
        assert(td.radius == c.r && td.xPoints == c.n && td.yPoints == c.m);
        assert(td.xBatches == c.bx && td.yBatches == c.by && td.limit == c.k);
        assert(td.pointMode == static_cast<uint32_t>((c.d << 1) | c.exclude));
        return td.queryTile;
    } else {
        static_assert(sizeof(Data) == 36 && offsetof(Data, referenceCount) == 0 &&
                      offsetof(Data, queryCount) == 4 && offsetof(Data, dimension) == 8 &&
                      offsetof(Data, neighbors) == 12 && offsetof(Data, referenceBatches) == 16 &&
                      offsetof(Data, queryBatches) == 20 && offsetof(Data, excludeDiagonal) == 24 &&
                      offsetof(Data, queriesPerGroup) == 28 && offsetof(Data, radius) == 32);
        assert(td.referenceCount == c.n && td.queryCount == c.m && td.dimension == c.d);
        assert(td.neighbors == c.k && td.referenceBatches == c.bx && td.queryBatches == c.by);
        assert(td.excludeDiagonal == c.exclude && td.radius == c.r);
        return td.queriesPerGroup;
    }
}

int main() {
    gert::InferDataTypeContext dtype;
    assert(ge::InferDataType(&dtype) == ge::GRAPH_SUCCESS && dtype.dtype == ge::DT_INT64);
    const gert::RuntimeAttrs defaults{1, 0, false, false};
    gert::InferShapeContext limit{{{1, 2}}, {}, &defaults};
    assert(ge::InferShape(&limit) == ge::GRAPH_SUCCESS && limit.out.dims[1] == 32);
    limit.attrs = nullptr;
    assert(ge::InferShape(&limit) == ge::GRAPH_SUCCESS && limit.out.dims[1] == 32);
    gert::RuntimeAttrs edge{1, 4000000, false};
    limit.attrs = &edge;
    assert(ge::InferShape(&limit) == ge::GRAPH_SUCCESS && limit.out.dims[1] == 4000000);
    ++edge.k;
    assert(ge::InferShape(&limit) == ge::GRAPH_FAILED);
    for (const HCase &c : cases) {
        gert::RuntimeAttrs attrs{c.r, c.k, c.exclude != 0};
        gert::InferShapeContext shape{{{c.m, c.d}}, {}, &attrs};
        assert(ge::InferShape(&shape) == ge::GRAPH_SUCCESS);
        assert((shape.out.dims == std::vector<int64_t>{2, static_cast<int64_t>(c.m) * c.k}));
        const auto type = c.fp16 ? ge::DT_FLOAT16 : ge::DT_FLOAT;
        RadiusTilingData td{};
        gert::TilingContext tiling{{{{{c.n, c.d}}}, {{{c.m, c.d}}}, {{{c.bx+1}}}, {{{c.by+1}}}},
                                   {shape.out}, {{type}, {type}}, &attrs, &td};
        assert(optiling::TilingFunc(&tiling) == ge::GRAPH_SUCCESS);
        assert(tiling.ws == 0 && tiling.key == static_cast<uint32_t>(type));
        const auto tile = CheckTiling(td, c);
        assert(tile > 0 && tile <= 8 && (c.k * tile) % 8 == 0);
        const auto hostBlocks = tiling.blocks;
        assert(tiling.blocks >= 1 && tiling.blocks <= static_cast<uint32_t>(std::min(40, c.m)));
        if (c.k != 0 && (c.m * c.k) % 8 == 0) {
            assert(tiling.blocks > 1 || c.m == tile);
        } else if (c.m * c.k < 128) {
            assert(tiling.blocks == 1);
        }
        ++tiling.out.shape.dims[1];
        assert(optiling::TilingFunc(&tiling) == ge::GRAPH_FAILED);
        --tiling.out.shape.dims[1];
        tiling.descs[1].dtype = c.fp16 ? ge::DT_FLOAT : ge::DT_FLOAT16;
        assert(optiling::TilingFunc(&tiling) == ge::GRAPH_FAILED);
        for (int bn : {1, 3, 7, 20, 40}) {
            if (c.fp16) { Run<_Float16>(c, td, bn); }
            else { Run<float>(c, td, bn); }
        }
        if (c.fp16) { Run<_Float16>(c, td, hostBlocks, true); }
        else { Run<float>(c, td, hostBlocks, true); }
    }
}
"""


def fixtures():
    cases = [c for c in ref.build_cases() if c["px"][-1] and c["py"][-1]]
    a, b = np.array([0x3E7EB74D, 0x3F77F41F], dtype=np.uint32).view(np.float32)
    cases += [
        ref.case("fusion_edge", 2, 1, 1, False, [0, 2], [0, 1], [(a, b), (0, 0)], [(0, 0)]),
        ref.case("one_x_batch_two_y", 2, 2, 1, False, [0, 1], [0, 1, 2],
                 [(0, 0)], [(0, 0), (0, 0)]),
        ref.case("fp16_subnormal", 2, 1, 2**-25, False, [0, 2], [0, 1],
                 [(2**-24, 0), (0, 0)], [(0, 0)], fp16=1),
    ]
    for tail in range(1, 8):
        m = 256 + tail
        cases.append(ref.case(f"row_seam_{tail}", 2, 1, 1, True,
                              [0, 3, 3, 7], [0, m // 2, m // 2, m],
                              [(0, 0)] * 7, [(0, 0)] * (m - 6) + [(4, 4)] * 6))
    for k, m in [(3, 43), (5, 65), (129, 9), (129, 1)]:
        cases.append(ref.case(f"query_split_{m}_{k}", 3, k, 1, True, [0, 131], [0, m],
                              [(0, 0, 0)] * 131, [(0, 0, 0)] * m, fp16=k == 5))
    rng = np.random.default_rng(210)
    for trial in range(128):
        n, m, d = int(rng.integers(1, 80)), int(rng.integers(1, 38)), 2 + trial % 2
        px = [0, *sorted(int(v) for v in rng.integers(0, n + 1, trial % 5)), n]
        py = [0, *sorted(int(v) for v in rng.integers(0, m + 1, trial % 4)), m]
        x = (rng.integers(-16, 17, (n, d)) / 8).tolist()
        y = (rng.integers(-16, 17, (m, d)) / 8).tolist()
        cases.append(ref.case(f"seed210_{trial}", d, [0, 1, 4, 12][trial % 4],
                              [0.0, 0.7, 1.0, 1.3][trial % 4], trial % 3 == 0,
                              px, py, x, y, fp16=trial % 3 == 1))
    clusters = [(j // 32 * 8, j % 2) for j in range(1024)]
    queries = [(-100, 0) if i % 8 == 0 else (224, 1) for i in range(320)]
    cases.append(ref.case("bounds_sparse_clustered", 2, 12, 1, False,
                          [0, 1024], [0, 320], clusters, queries))
    cases.append(ref.case("bounds_dense", 2, 12, 1, False,
                          [0, 1024], [0, 320], [(0, 0)] * 1024, [(0, 0)] * 320))
    x = (rng.integers(-32, 33, (1034, 3)) / 4).tolist()
    y = (rng.integers(-34, 35, (120, 3)) / 4).tolist()
    cases.append(ref.case("bounds_interleaved_batches", 3, 8, 0.5, True,
                          [0, 513, 513, 1034], [0, 40, 80, 120], x, y, fp16=1))
    cases.append(ref.case("bounds_underflow", 2, 3, 1e-30, False,
                          [0, 513], [0, 32], [(0, 0)] * 510 + [(1, 0)] * 3,
                          [(2, 0)] + [(1, 0)] * 31))
    sparse = [(100, 100)] * 1024
    for j in (15, 32, 511, 512, 767, 1023):
        sparse[j] = (1, 0)
    cases.append(ref.case("bounds_first_k_across_boxes", 2, 4, 1, False,
                          [0, 1024], [0, 16], sparse, [(-5, -5)] + [(0, 0)] * 15))
    return cases


def run_kernel(kernel, cases, writer_counts=None, bounds_stats=None, flat_only=False,
               min_writer_counts=None):
    arrays, table = ref.cpp_arrays(cases)
    files = (kernel.with_name("radius_tiling.h"), kernel.parent.parent / "op_host/radius.cpp", kernel)
    code = ["\n".join(line for line in path.read_text(encoding="utf-8").splitlines()
                      if not line.startswith(("#include", "#pragma once"))) for path in files]
    # Registration binds SDK callbacks. Invoke the real callback bodies directly under the stub.
    code[1] = code[1].split("\nnamespace ops {", 1)[0]
    if bounds_stats is not None:
        accept = "const auto *p = x + j * D;"
        build = "int64_t index = 0;\n        for (int64_t start = left;"
        assert code[2].count(accept) == code[2].count(build) == 1
        code[2] = code[2].replace(accept, "++pointTests;\n        " + accept)
        code[2] = code[2].replace(build, "indexedPoints += right - left;\n        " + build)
        if flat_only:
            assert code[2].count("MinimumIndexedPoints = 512") == 1
            code[2] = code[2].replace("MinimumIndexedPoints = 512", "MinimumIndexedPoints = 1000001")
    with TemporaryDirectory(prefix="radius-v210-") as directory:
        source = Path(directory) / "suite.cpp"
        executable = Path(directory) / "suite.exe"
        source.write_text("\n".join([STUB, *code, DRIVER.replace("__ARRAYS__", arrays)
                                      .replace("__CASES__", table)]), encoding="utf-8")
        subprocess.run(["g++", "-std=c++17", "-O2", "-ffp-contract=fast",
                        str(source), "-o", str(executable)], check=True)
        rows = subprocess.check_output([str(executable)], text=True).splitlines()
    outputs = {}
    for row in rows:
        case_id, blocks, writers, min_writers, point_tests, indexed, *out = map(int, row.split())
        assert 0 <= case_id < len(cases) and blocks in (0, 1, 3, 7, 20, 40)
        assert (case_id, blocks) not in outputs
        outputs[case_id, blocks] = np.asarray(out, dtype=np.int64).reshape(2, -1)
        if writer_counts is not None:
            writer_counts[case_id, blocks] = writers
        if min_writer_counts is not None:
            min_writer_counts[case_id, blocks] = min_writers
        if bounds_stats is not None:
            bounds_stats[case_id, blocks] = (point_tests, indexed)
    assert len(outputs) == 6 * len(cases)
    return outputs


def compare_matrix(kernel, cell):
    import cell_diff
    import ref_api

    names = [cell] if cell else ref_api.MATRIX_NAMES
    if any(name not in ref_api.MATRIX_BY_NAME for name in names):
        print(f"未知格名: {cell}")
        return 2
    cases = [ref_api.Case(ref_api.gen_case(seed=9000 + i, **kw))
             for i, kw in enumerate(cell_diff.PLAN)]
    inputs = [dict(D=c.d, K=c.k, r=float(c.r), ign=int(c.ignore_same), fp16=int(c.dtype == "f16"),
                   px=c.px, py=c.py, x=c.x, y=c.y, same_xy=False) for c in cases]
    outputs = run_kernel(kernel, inputs)
    exact = []
    for name in names:
        misses = 0
        for i, case in enumerate(cases):
            want = ref_api.golden(case, name)
            for blocks in (0, 1, 3, 7, 20, 40):
                got = outputs[i, blocks]
                assert got.shape == want.shape, (i, blocks, got.shape, want.shape)
                misses += int(np.count_nonzero(got != want))
        print(f"{name}: {misses} 个元素不一致")
        if misses == 0:
            exact.append(name)
    if exact:
        print("实现语义 = " + "、".join(exact))
    return 0 if exact else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel", type=Path, default=BUNDLE / "op_kernel/radius.cpp")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--all", action="store_true")
    mode.add_argument("--cell")
    mode.add_argument("--strict-on-implemented", action="store_true")
    mode.add_argument("--baseline", type=Path, help="Compare full entries and report aligned writer counts.")
    mode.add_argument("--measure-bounds", action="store_true", help="Compare point tests with forced flat scanning.")
    args = parser.parse_args()
    if args.cell is not None or args.strict_on_implemented:
        return compare_matrix(args.kernel, args.cell)

    cases = fixtures()
    if args.measure_bounds:
        cases = [case for case in cases if case["name"].startswith("bounds_")]
        stats, flat_stats = {}, {}
        out = run_kernel(args.kernel, cases, bounds_stats=stats)
        flat = run_kernel(args.kernel, cases, bounds_stats=flat_stats, flat_only=True)
        assert all(np.array_equal(out[key], value) for key, value in flat.items())
        assert all(indexed == 0 for _, indexed in flat_stats.values())
        for i, case in enumerate(cases):
            for blocks in (1, 0):
                key = (i, blocks)
                print(f"{case['name']} ({'host' if blocks == 0 else 'one'}): "
                      f"point tests {flat_stats[key][0]} -> {stats[key][0]}, "
                      f"{stats[key][1]} indexed points")
        assert stats[0, 0][0] + stats[0, 0][1] < flat_stats[0, 0][0]
        assert stats[1, 0] == flat_stats[1, 0]
        return 0
    writers = {}
    outputs = run_kernel(args.kernel, cases, writers if args.baseline else None)
    if args.baseline:
        before_writers = {}
        before = run_kernel(args.baseline, cases, before_writers)
        differences = sum(not np.array_equal(got, before[key]) for key, got in outputs.items())
        print(f"{len(outputs)} baseline/candidate configurations, {differences} with differing output.")
        for i, case in enumerate(cases):
            if case["name"].startswith(("row_seam_", "query_split_")):
                print(f"{case['name']}: {before_writers[i, 0]} -> {writers[i, 0]} aligned writers")
        return 1 if differences else 0

    expected = [ref.oracle_vec(c).reshape(2, -1) if c["name"].startswith("bounds_")
                else ref.oracle(c, "batch", "global").reshape(2, -1) for c in cases]
    failures = [(cases[i]["name"], blocks) for (i, blocks), got in outputs.items()
                if not np.array_equal(got, expected[i])]
    print(f"{len(outputs)} 用例, {len(failures)} 处不一致（{len(cases)} 组输入，各跑 5 种固定核数和 host 选核、8 种对齐）")
    if failures:
        print(f"首批失败 (case, blocks): {failures[:5]}")
    print("Host shape, dtype, defaults, max slots, output mismatch, workspace, and canaries passed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
