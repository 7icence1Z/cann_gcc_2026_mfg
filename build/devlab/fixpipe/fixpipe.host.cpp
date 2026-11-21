// fixpipe host: shapes -> tiling.  No attrs at all: the kernel reads its whole
// configuration from the `par` int32 input tensor, so the generated aclnn
// signature stays (a, b, par, out) and no arm depends on attr inference.
#include <cstdint>
#include <sys/types.h>
#include "register/op_def_registry.h"
#include "tiling/tiling_api.h"
#include "fixpipe_tiling.h"

namespace optiling {

// 20 AI Cores.  Under KERNEL_TYPE_MIX_AIC_1_2 blockDim counts AI Cores, so this
// launches 20 AIC + 40 AIV; the AIV half only stamps and returns.
static constexpr uint32_t kBlockDim = 20u;

static ge::graphStatus TilingFunc(gert::TilingContext *context)
{
    const gert::StorageShape *sa = context->GetInputShape(0);
    if (sa == nullptr) { return ge::GRAPH_FAILED; }

    FixPipeTiling *t = context->GetTilingData<FixPipeTiling>();
    t->blockDim = kBlockDim;
    t->pad = 0u;
    context->SetBlockDim(kBlockDim);
    size_t *ws = context->GetWorkspaceSizes(1);
    ws[0] = 0;                       // no SyncAll, no library API => no system ws
    return ge::GRAPH_SUCCESS;
}
}  // namespace optiling

namespace ge {
static ge::graphStatus InferShape(gert::InferShapeContext *context)
{
    gert::Shape *out = context->GetOutputShape(0);
    out->SetDimNum(1);
    // 16 int32 of telemetry per AIC block + a 20 x 64 KB DMA window for mode 2.
    out->SetDim(0, 344064);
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
class FixPipeBw : public OpDef {
public:
    explicit FixPipeBw(const char *name) : OpDef(name)
    {
        this->Input("a").ParamType(REQUIRED).DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND});
        this->Input("b").ParamType(REQUIRED).DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND});
        this->Input("par").ParamType(REQUIRED).DataType({ge::DT_INT32})
            .Format({ge::FORMAT_ND});
        this->Output("out").ParamType(REQUIRED).DataType({ge::DT_INT32})
            .Format({ge::FORMAT_ND});
        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
        this->AICore().SetTiling(optiling::TilingFunc).AddConfig("ascend910b");
    }
};
OP_ADD(FixPipeBw);
}  // namespace ops
