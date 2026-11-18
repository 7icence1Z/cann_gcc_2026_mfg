#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"
#include "../op_kernel/radius_tiling.h"
#include "../op_kernel/tiling_key_radius.h"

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
    int64_t groups = 1;
    if (neighbors != 0) {
        if (m % queriesPerGroup == 0) {
            groups = m / queriesPerGroup;
        } else {
            const int64_t bySlots = m * neighbors / RadiusSlotsPerSplitBlock;
            const int64_t byQueries = m / RadiusQueriesPerSplitBlock;
            const int64_t splitLimit = bySlots < byQueries ? bySlots : byQueries;
            groups = splitLimit > 0 ? splitLimit : 1;
        }
    }
    const uint32_t blocks = static_cast<uint32_t>(cores < 1 ? 1 : (cores < groups ? cores : groups));
    context->SetBlockDim(blocks);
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
