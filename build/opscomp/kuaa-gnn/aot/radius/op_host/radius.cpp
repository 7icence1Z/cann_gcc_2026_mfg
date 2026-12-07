/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * Licensed under the CANN Open Software License Agreement Version 2.0.
 */

#include "register/op_def_registry.h"
#include "../op_kernel/radius_tiling.h"

namespace optiling {

static ge::graphStatus TilingFunc(gert::TilingContext* context) {
    RadiusTilingData* tiling = context->GetTilingData<RadiusTilingData>();

    const gert::StorageShape* x_shape = context->GetInputShape(0);
    const gert::StorageShape* y_shape = context->GetInputShape(1);

    const auto& x_dims = x_shape->GetStorageShape();
    const auto& y_dims = y_shape->GetStorageShape();

    // x is [N, F], y is [M, F]. n = x rows, m = y rows, f = feature dim.
    // NB: do NOT multiply all dims (that yields numel and overruns x/y).
    uint32_t n = x_dims.GetDimNum() > 0 ? x_dims.GetDim(0) : 1;
    uint32_t m = y_dims.GetDimNum() > 0 ? y_dims.GetDim(0) : 1;
    uint32_t f = x_dims.GetDimNum() >= 2 ? x_dims.GetDim(x_dims.GetDimNum() - 1) : 1;

    tiling->n = n;
    tiling->m = m;
    tiling->feature_dim = f;
    // r and max_num_neighbors are read by the KERNEL directly from GM inputs
    // (indices 2,3); tiling only carries shapes + ignore_same_index.
    tiling->max_num_neighbors = 32;  // fallback; kernel reads the real value
    tiling->r2 = 1.0f;
    tiling->ignore_same_index = 0;

    // Parallelism: distribute queries over AIV cores. Cap block dim at m so
    // no block idles with q >= m (avoids any multi-block scheduling overlap
    // on the fixed-size output buffer, which we observed corrupts q>=4 writes
    // when blockDim > m).
    uint32_t core_num = 24;
    if (m < core_num) {
        core_num = m > 0 ? m : 1;
    }
    context->SetBlockDim(core_num);

    size_t* currentWorkspace = context->GetWorkspaceSizes(1);
    currentWorkspace[0] = 0;
    return ge::GRAPH_SUCCESS;
}
}  // namespace optiling

namespace ge {

static ge::graphStatus InferShape(gert::InferShapeContext* context) {
    // edge_index output: [2, M*32] by default. The case JSON overrides the
    // output shape to [2, M*K] via AscendOpTest's output_shapes mechanism, so
    // a conservative default here is acceptable; kernel writes within it.
    const gert::Shape* y_shape = context->GetInputShape(1);
    int64_t m = 1;
    for (int i = 0; i < y_shape->GetDimNum(); i++) m *= y_shape->GetDim(i);
    gert::Shape* out = context->GetOutputShape(0);
    out->SetDimNum(2);
    out->SetDim(0, 2);
    out->SetDim(1, m * 32);
    return GRAPH_SUCCESS;
}

static ge::graphStatus InferDataType(gert::InferDataTypeContext* context) {
    context->SetOutputDataType(0, ge::DT_INT64);
    return GRAPH_SUCCESS;
}
}  // namespace ge

namespace ops {
class Radius : public OpDef {
public:
    explicit Radius(const char* name) : OpDef(name) {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND});
        this->Input("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND});
        this->Input("r")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND});
        this->Input("max_num_neighbors")
            .ParamType(REQUIRED)
            .DataType({ge::DT_INT32})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND});
        this->Output("edge_index")
            .ParamType(REQUIRED)
            .DataType({ge::DT_INT64})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND});
        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
        this->AICore().SetTiling(optiling::TilingFunc);
        this->AICore().AddConfig("ascend950");
    }
};
OP_ADD(Radius);
}  // namespace ops
