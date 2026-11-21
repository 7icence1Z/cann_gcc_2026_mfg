// q8 host: fixed shapes, no attrs -- the kernel reads all config from `par`.
#include <cstdint>
#include <sys/types.h>
#include "register/op_def_registry.h"
#include "tiling/tiling_api.h"
#include "q8_tiling.h"

namespace optiling {
static constexpr uint32_t kBlockDim = 20u;   // 20 AI Cores => 20 AIC + 40 AIV

static ge::graphStatus TilingFunc(gert::TilingContext *context)
{
    if (context->GetInputShape(0) == nullptr) { return ge::GRAPH_FAILED; }
    Q8Tiling *t = context->GetTilingData<Q8Tiling>();
    t->blockDim = kBlockDim;
    t->pad = 0u;
    context->SetBlockDim(kBlockDim);
    size_t *ws = context->GetWorkspaceSizes(1);
    ws[0] = 0;
    return ge::GRAPH_SUCCESS;
}
}  // namespace optiling

namespace ge {
static ge::graphStatus InferShape(gert::InferShapeContext *context)
{
    gert::Shape *out = context->GetOutputShape(0);
    out->SetDimNum(1);
    out->SetDim(0, 344064);   // 8192 window base + 20 x 64 KB, same as the fixpipe rig
    return GRAPH_SUCCESS;
}
static ge::graphStatus InferDataType(gert::InferDataTypeContext *context)
{
    (void)context->GetInputDataType(0);
    context->SetOutputDataType(0, ge::DT_INT32);
    return GRAPH_SUCCESS;
}
}  // namespace ge

namespace ops {
class FixpipeQ8 : public OpDef {
public:
    explicit FixpipeQ8(const char *name) : OpDef(name)
    {
        this->Input("a").ParamType(REQUIRED).DataType({ge::DT_FLOAT}).Format({ge::FORMAT_ND});
        this->Input("b").ParamType(REQUIRED).DataType({ge::DT_FLOAT}).Format({ge::FORMAT_ND});
        this->Input("par").ParamType(REQUIRED).DataType({ge::DT_INT32}).Format({ge::FORMAT_ND});
        this->Output("out").ParamType(REQUIRED).DataType({ge::DT_INT32}).Format({ge::FORMAT_ND});
        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
        this->AICore().SetTiling(optiling::TilingFunc).AddConfig("ascend910b");
    }
};
OP_ADD(FixpipeQ8);
}  // namespace ops
