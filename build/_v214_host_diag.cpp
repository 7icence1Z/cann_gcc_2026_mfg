
#include <algorithm>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <initializer_list>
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



constexpr uint32_t RadiusCacheLineBytes = 64;
constexpr uint32_t RadiusSlotsPerCacheLine = RadiusCacheLineBytes / sizeof(int64_t);

struct RadiusTilingData {
    uint32_t referenceCount;
    uint32_t queryCount;
    uint32_t dimension;
    uint32_t neighbors;
    uint32_t referenceBatches;
    uint32_t queryBatches;
    uint32_t excludeDiagonal;
    uint32_t queriesPerGroup;
    float radius;
};

namespace {
constexpr int64_t MaxPoints = 1000000;
constexpr int64_t MaxSlots = 4000000;

int64_t NeighborLimit(const gert::RuntimeAttrs *attrs) {
    const auto *value = attrs ? attrs->GetInt(1) : nullptr;
    return value ? *value : 32;
}

bool ValidOutput(int64_t queries, int64_t neighbors) {
    return queries >= 1 && queries <= MaxPoints &&
           neighbors >= 0 && neighbors <= MaxSlots / queries;
}
}

namespace ge {
static graphStatus InferShape(gert::InferShapeContext *context) {
    const auto *y = context->GetInputShape(1);
    auto *out = context->GetOutputShape(0);
    if (!y || !out || y->GetDimNum() != 2) {
        return GRAPH_FAILED;
    }
    const int64_t queries = y->GetDim(0);
    const int64_t neighbors = NeighborLimit(context->GetAttrs());
    if (!ValidOutput(queries, neighbors)) {
        return GRAPH_FAILED;
    }
    out->SetDimNum(2);
    out->SetDim(0, 2);
    out->SetDim(1, queries * neighbors);
    return GRAPH_SUCCESS;
}

static graphStatus InferDataType(gert::InferDataTypeContext *context) {
    context->SetOutputDataType(0, DT_INT64);
    return GRAPH_SUCCESS;
}
}

namespace optiling {
static ge::graphStatus TilingFunc(gert::TilingContext *context) {
    const auto *xInput = context->GetInputShape(0);
    const auto *yInput = context->GetInputShape(1);
    const auto *pxInput = context->GetInputShape(2);
    const auto *pyInput = context->GetInputShape(3);
    const auto *outShape = context->GetOutputShape(0);
    const auto *xDesc = context->GetInputDesc(0);
    const auto *yDesc = context->GetInputDesc(1);
    if (!xInput || !yInput || !pxInput || !pyInput || !outShape || !xDesc || !yDesc) {
        return ge::GRAPH_FAILED;
    }
    const auto &x = xInput->GetStorageShape();
    const auto &y = yInput->GetStorageShape();
    const auto &px = pxInput->GetStorageShape();
    const auto &py = pyInput->GetStorageShape();
    const auto &out = outShape->GetStorageShape();
    if (x.GetDimNum() != 2 || y.GetDimNum() != 2 ||
        px.GetDimNum() != 1 || py.GetDimNum() != 1 || out.GetDimNum() != 2) {
        return ge::GRAPH_FAILED;
    }
    const int64_t n = x.GetDim(0);
    const int64_t m = y.GetDim(0);
    const int64_t d = x.GetDim(1);
    const int64_t rx = px.GetDim(0);
    const int64_t ry = py.GetDim(0);
    const auto *attrs = context->GetAttrs();
    const int64_t neighbors = NeighborLimit(attrs);
    const auto *r = attrs ? attrs->GetFloat(0) : nullptr;
    const auto *exclude = attrs ? attrs->GetBool(2) : nullptr;
    const float radius = r ? *r : 1.0f;
    const auto dtype = xDesc->GetDataType();
    if (n < 1 || n > MaxPoints || !ValidOutput(m, neighbors) ||
        (d != 2 && d != 3) || y.GetDim(1) != d ||
        rx < 2 || rx - 1 > UINT32_MAX || ry < 2 || ry - 1 > UINT32_MAX ||
        !(radius >= 0.0f) || (dtype != ge::DT_FLOAT && dtype != ge::DT_FLOAT16) ||
        yDesc->GetDataType() != dtype || out.GetDim(0) != 2 || out.GetDim(1) != m * neighbors) {
        return ge::GRAPH_FAILED;
    }

    auto *data = context->GetTilingData<RadiusTilingData>();
    auto *workspace = context->GetWorkspaceSizes(1);
    if (!data || !workspace) {
        return ge::GRAPH_FAILED;
    }
    uint32_t queriesPerGroup = 1;
    while (neighbors * queriesPerGroup % RadiusSlotsPerCacheLine != 0) {
        queriesPerGroup *= 2;
    }
    *data = {static_cast<uint32_t>(n), static_cast<uint32_t>(m), static_cast<uint32_t>(d),
             static_cast<uint32_t>(neighbors), static_cast<uint32_t>(rx - 1),
             static_cast<uint32_t>(ry - 1), exclude && *exclude ? 1u : 0u, queriesPerGroup, radius};
    uint32_t DT_X = static_cast<uint32_t>(dtype);
    ASCENDC_TPL_SEL_PARAM(context, DT_X);
    auto platform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    const int64_t cores = platform.GetCoreNumAiv();
    const int64_t groups = (neighbors != 0 && m % queriesPerGroup == 0) ? m / queriesPerGroup : 1;
    const uint32_t blocks = static_cast<uint32_t>(cores < 1 ? 1 : (cores < groups ? cores : groups));
    context->SetBlockDim(blocks);
    workspace[0] = 0;
    return ge::GRAPH_SUCCESS;
}
}


int main(){
    gert::RuntimeAttrs attrs{1.0f, 32, false, false};
    gert::InferShapeContext ctx{{{3, 2}}, {}, &attrs};
    auto s1 = ge::InferShape(&ctx);
    std::printf("InferShape status=%d dimnum=%zu", (int)s1, ctx.out.dims.size());
    for (auto v : ctx.out.dims) std::printf(" %lld", (long long)v);
    std::printf("\n");
    gert::InferDataTypeContext dt;
    auto s2 = ge::InferDataType(&dt);
    std::printf("InferDataType status=%d dtype=%d\n", (int)s2, (int)dt.dtype);
    RadiusTilingData td{};
    gert::TilingContext tiling{{{{{6, 2}}}, {{{3, 2}}}, {{{2}}}, {{{2}}}}, {ctx.out},
                               {{ge::DT_FLOAT}, {ge::DT_FLOAT}}, &attrs, &td};
    auto s3 = optiling::TilingFunc(&tiling);
    std::printf("TilingFunc status=%d (0=SUCCESS 1=FAILED)\n", (int)s3);
    return 0;
}
