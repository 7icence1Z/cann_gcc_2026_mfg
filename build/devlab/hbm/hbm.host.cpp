// hbm host: shapes -> tiling.  No attrs: the kernel reads its whole configuration
// from the `par` int32 input, so the aclnn signature stays (par, buf, out).
#include <cstdint>
#include <sys/types.h>
#include "register/op_def_registry.h"
#include "tiling/tiling_api.h"
#include "hbm_tiling.h"

namespace optiling {

// AIV-only kernel => blockDim counts AIV blocks.  910B3 has 20 AI Cores with
// 2 vector units each => 40 AIV.  The kernel reports GetBlockNum() so the run
// proves whether 40 was actually launched.
static constexpr uint32_t kBlockDim = 40u;

static ge::graphStatus TilingFunc(gert::TilingContext *context)
{
    const gert::StorageShape *sp = context->GetInputShape(0);
    if (sp == nullptr) { return ge::GRAPH_FAILED; }

    HbmTiling *t = context->GetTilingData<HbmTiling>();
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
    out->SetDim(0, 4096);        // 64 blocks x 16 int32 telemetry slots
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
class HbmStream : public OpDef {
public:
    explicit HbmStream(const char *name) : OpDef(name)
    {
        this->Input("par").ParamType(REQUIRED).DataType({ge::DT_INT32})
            .Format({ge::FORMAT_ND});
        this->Input("buf").ParamType(REQUIRED).DataType({ge::DT_INT32})
            .Format({ge::FORMAT_ND});
        this->Output("out").ParamType(REQUIRED).DataType({ge::DT_INT32})
            .Format({ge::FORMAT_ND});
        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
        this->AICore().SetTiling(optiling::TilingFunc).AddConfig("ascend910b");
    }
};
OP_ADD(HbmStream);
}  // namespace ops
