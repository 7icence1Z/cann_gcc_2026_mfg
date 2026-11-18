#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"
#include "../op_kernel/radius_tiling.h"
#include "../op_kernel/tiling_key_radius.h"

namespace {
constexpr int64_t PointLimit = 1000000;
constexpr int64_t SlotLimit = 4000000;

int64_t MaxNeighbors(const gert::RuntimeAttrs *attrs) {
    const auto *k = attrs ? attrs->GetInt(1) : nullptr;
    return k ? *k : 32;
}

bool FitsOutput(int64_t m, int64_t k) {
    return m > 0 && m <= PointLimit && k >= 0 && k <= SlotLimit / m;
}

bool Matrix(const gert::StorageShape *input) {
    return input && input->GetStorageShape().GetDimNum() == 2;
}

int64_t BatchCount(const gert::StorageShape *ptr) {
    if (!ptr || ptr->GetStorageShape().GetDimNum() != 1) {
        return 0;
    }
    const int64_t len = ptr->GetStorageShape().GetDim(0);
    return len > 1 && len - 1 <= UINT32_MAX ? len - 1 : 0;
}
}

namespace ge {
static graphStatus InferShape(gert::InferShapeContext *ctx) {
    const auto *y = ctx->GetInputShape(1);
    auto *out = ctx->GetOutputShape(0);
    const int64_t k = MaxNeighbors(ctx->GetAttrs());
    if (!y || !out || y->GetDimNum() != 2 || !FitsOutput(y->GetDim(0), k)) {
        return GRAPH_FAILED;
    }
    out->SetDimNum(2);
    out->SetDim(0, 2);
    out->SetDim(1, y->GetDim(0) * k);
    return GRAPH_SUCCESS;
}

static graphStatus InferDataType(gert::InferDataTypeContext *ctx) {
    ctx->SetOutputDataType(0, DT_INT64);
    return GRAPH_SUCCESS;
}
}

namespace optiling {
static ge::graphStatus TilingFunc(gert::TilingContext *ctx) {
    const auto *xs = ctx->GetInputShape(0);
    const auto *ys = ctx->GetInputShape(1);
    const auto *os = ctx->GetOutputShape(0);
    const auto *xd = ctx->GetInputDesc(0);
    const auto *yd = ctx->GetInputDesc(1);
    const int64_t bx = BatchCount(ctx->GetInputShape(2));
    const int64_t by = BatchCount(ctx->GetInputShape(3));
    if (!Matrix(xs) || !Matrix(ys) || !Matrix(os) || !xd || !yd || bx == 0 || by == 0) {
        return ge::GRAPH_FAILED;
    }

    const auto &x = xs->GetStorageShape();
    const auto &y = ys->GetStorageShape();
    const auto &out = os->GetStorageShape();
    const auto *attrs = ctx->GetAttrs();
    const auto *r = attrs ? attrs->GetFloat(0) : nullptr;
    const auto *ignore = attrs ? attrs->GetBool(2) : nullptr;
    const int64_t n = x.GetDim(0), m = y.GetDim(0), d = x.GetDim(1);
    const int64_t k = MaxNeighbors(attrs);
    const float radius = r ? *r : 1.0f;
    const auto type = xd->GetDataType();
    if (n < 1 || n > PointLimit || !FitsOutput(m, k) || (d != 2 && d != 3) ||
        y.GetDim(1) != d || out.GetDim(0) != 2 || out.GetDim(1) != m * k ||
        !(radius >= 0.0f) || (type != ge::DT_FLOAT && type != ge::DT_FLOAT16) ||
        type != yd->GetDataType()) {
        return ge::GRAPH_FAILED;
    }

    auto *data = ctx->GetTilingData<RadiusTilingData>();
    auto *workspace = ctx->GetWorkspaceSizes(1);
    if (!data || !workspace) {
        return ge::GRAPH_FAILED;
    }
    uint32_t tile = 1;
    while ((k * tile) % 8 != 0) {
        tile *= 2;
    }
    const int64_t slots = m * k;
    const int64_t bySlots = slots / RadiusSplitSlotsPerBlock;
    const int64_t byQueries = m / RadiusSplitQueriesPerBlock;
    const int64_t splitBlocks = bySlots < byQueries ? bySlots : byQueries;
    const int64_t parallelTiles = k > 0 && m % tile == 0 ? m / tile : splitBlocks;
    auto platform = platform_ascendc::PlatformAscendC(ctx->GetPlatformInfo());
    const int64_t available = platform.GetCoreNumAiv();
    const int64_t blocks = available < parallelTiles ? available : parallelTiles;
    *data = {radius, static_cast<uint32_t>(n), static_cast<uint32_t>(m),
             static_cast<uint32_t>(bx), static_cast<uint32_t>(by), static_cast<uint32_t>(k),
             (static_cast<uint32_t>(d) << 1) | (ignore && *ignore ? 1u : 0u), tile};
    uint32_t DT_X = static_cast<uint32_t>(type);
    ASCENDC_TPL_SEL_PARAM(ctx, DT_X);
    ctx->SetBlockDim(static_cast<uint32_t>(blocks > 0 ? blocks : 1));
    workspace[0] = 0;
    return ge::GRAPH_SUCCESS;
}
}

namespace ops {
class Radius : public OpDef {
public:
    explicit Radius(const char *name) : OpDef(name) {
        this->Input("x").ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT, ge::DT_FLOAT16}).Format({ge::FORMAT_ND, ge::FORMAT_ND});
        this->Input("y").ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT, ge::DT_FLOAT16}).Format({ge::FORMAT_ND, ge::FORMAT_ND});
        this->Input("ptr_x").ParamType(REQUIRED)
            .DataType({ge::DT_INT64, ge::DT_INT64}).Format({ge::FORMAT_ND, ge::FORMAT_ND});
        this->Input("ptr_y").ParamType(REQUIRED)
            .DataType({ge::DT_INT64, ge::DT_INT64}).Format({ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("out").ParamType(REQUIRED)
            .DataType({ge::DT_INT64, ge::DT_INT64}).Format({ge::FORMAT_ND, ge::FORMAT_ND});
        this->Attr("r").AttrType(OPTIONAL).Float(1.0);
        this->Attr("max_num_neighbors").AttrType(OPTIONAL).Int(32);
        this->Attr("ignore_same_index").AttrType(OPTIONAL).Bool();
        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
        this->AICore().SetTiling(optiling::TilingFunc).AddConfig("ascend910b");
    }
};
OP_ADD(Radius);
}
