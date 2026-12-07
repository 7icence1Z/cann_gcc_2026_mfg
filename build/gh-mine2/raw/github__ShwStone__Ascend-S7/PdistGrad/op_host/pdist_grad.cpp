
#include "pdist_grad_tiling.h"
#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"

constexpr int64_t BLOCK_SIZE(64);
constexpr int64_t PRESERVED_UB(0);

namespace optiling {
static ge::graphStatus TilingFunc(gert::TilingContext *context) {

    PdistGradTilingData       tiling;
    const gert::StorageShape *input_shape_ptr = context->GetInputShape(1);
    auto                      input_shape     = input_shape_ptr->GetStorageShape();

    float p = *(context->GetAttrs()->GetFloat(0));
    tiling.set_p(p);

    int32_t vector_count  = input_shape.GetDim(0);
    int32_t vector_length = input_shape.GetDim(1);

    auto ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());

    // uint64_t ub_size;
    // ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ub_size);
    // ub_size -= PRESERVED_UB;

    // int32_t core_num = ascendcPlatform.GetCoreNum();
    int core_num = 40;
    // int count = (vector_length > 4096) ? 1 : 4;
    while (core_num * 4 < vector_count) core_num += 40;

    tiling.set_vector_length(vector_length);
    tiling.set_vector_count(vector_count);

    context->SetBlockDim(std::min(core_num, vector_count));
    tiling.SaveToBuffer(context->GetRawTilingData()->GetData(),
                        context->GetRawTilingData()->GetCapacity());
    context->GetRawTilingData()->SetDataSize(tiling.GetDataSize());

    return ge::GRAPH_SUCCESS;
}
} // namespace optiling

namespace ge {
static ge::graphStatus InferShape(gert::InferShapeContext *context) {
    const gert::Shape *x1_shape = context->GetInputShape(0);
    gert::Shape       *y_shape  = context->GetOutputShape(0);
    *y_shape                    = *x1_shape;
    return GRAPH_SUCCESS;
}
static ge::graphStatus InferDataType(gert::InferDataTypeContext *context) {
    const auto inputDataType = context->GetInputDataType(0);
    context->SetOutputDataType(0, inputDataType);
    return ge::GRAPH_SUCCESS;
}
} // namespace ge

namespace ops {
class PdistGrad : public OpDef {
  public:
    explicit PdistGrad(const char *name) : OpDef(name) {
        this->Input("grad")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND});
        this->Input("input")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND});
        this->Input("pdist")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND});
        this->Output("out")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND});
        this->Attr("p").Float();

        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);

        this->AICore().SetTiling(optiling::TilingFunc);
        // this->AICore().AddConfig("ascend310b");
        this->AICore().AddConfig("ascend910b");
    }
};

OP_ADD(PdistGrad);
} // namespace ops
