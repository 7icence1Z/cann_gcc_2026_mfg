
#include "register/op_def_registry.h"
#include "softplus_tiling.h"
#include "tiling/platform/platform_ascendc.h"
#include <cstdio>
#include <cstdlib>

constexpr uint64_t PRESERVE_UB(0);
constexpr uint64_t BLOCK_SIZE(64);
constexpr int      MANUAL_BUFFER_NUM(2);

namespace optiling {
static ge::graphStatus TilingFunc(gert::TilingContext *context) {

    SoftplusTilingData        tiling;
    const gert::StorageShape *x1_shape = context->GetInputShape(0);

    int32_t total_length = 1;
    for (int i = 0; i < x1_shape->GetStorageShape().GetDimNum(); i++)
        total_length *= x1_shape->GetStorageShape().GetDim(i);

    float beta = *(context->GetAttrs()->GetFloat(0));
    tiling.set_beta(beta);

    const ge::DataType data_type      = context->GetInputTensor(0)->GetDataType();
    int64_t            data_type_size = ge::GetSizeByDataType(data_type);

    auto     ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    uint64_t ub_size;
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ub_size);
    ub_size -= PRESERVE_UB;

    int64_t ub_per_length[ge::DataType::DT_MAX];

    ub_per_length[ge::DataType::DT_FLOAT]   = (4 * 2 * MANUAL_BUFFER_NUM);
    ub_per_length[ge::DataType::DT_FLOAT16] = (2 * 2 * MANUAL_BUFFER_NUM);
    ub_per_length[ge::DataType::DT_BF16]    = (4 * 2 * MANUAL_BUFFER_NUM);

    int64_t length_per_block = BLOCK_SIZE / data_type_size;
    int64_t total_block      = (total_length + length_per_block - 1) / length_per_block;
    int64_t ub_per_block     = length_per_block * ub_per_length[data_type];
    int64_t tile_block       = ub_size / ub_per_block;

    tiling.set_tile_length(tile_block * length_per_block);
    tiling.set_length(total_block * length_per_block);

    context->SetBlockDim(1);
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

    *y_shape = *x1_shape;
    return GRAPH_SUCCESS;
}
static ge::graphStatus InferDataType(gert::InferDataTypeContext *context) {
    const auto inputDataType = context->GetInputDataType(0);
    context->SetOutputDataType(0, inputDataType);
    return ge::GRAPH_SUCCESS;
}
} // namespace ge

namespace ops {
class Softplus : public OpDef {
  public:
    explicit Softplus(const char *name) : OpDef(name) {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_BF16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Output("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT16, ge::DT_FLOAT, ge::DT_BF16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
        this->Attr("beta").AttrType(OPTIONAL).Float(1);
        this->Attr("threshold").AttrType(OPTIONAL).Float(20);

        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);

        this->AICore().SetTiling(optiling::TilingFunc);
        this->AICore().AddConfig("ascend310b");
    }
};

OP_ADD(Softplus);
} // namespace ops
