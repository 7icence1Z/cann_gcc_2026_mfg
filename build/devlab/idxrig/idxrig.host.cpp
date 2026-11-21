// idxrig host: shapes -> tiling.  No attrs at all: the kernel reads its
// mode/nq/iters from the `par` int32 input tensor, so the generated aclnn
// signature stays (x, xs, par, out) and nothing depends on attr inference.
#include <cstdint>
#include <sys/types.h>
#include "register/op_def_registry.h"
#include "tiling/tiling_api.h"
#include "idxrig_tiling.h"

namespace optiling {

static ge::graphStatus TilingFunc(gert::TilingContext *context)
{
    const gert::StorageShape *sx = context->GetInputShape(0);
    if (sx == nullptr) { return ge::GRAPH_FAILED; }
    const int64_t n = sx->GetStorageShape().GetDim(0);   // x is (n,2): rows are points

    IdxRigTiling *t = context->GetTilingData<IdxRigTiling>();
    t->n = static_cast<uint32_t>(n);
    t->nq = 0u;
    t->blockDim = 40u;
    t->pad = 0u;
    context->SetBlockDim(40);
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
    out->SetDim(0, 16);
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
class IdxRig : public OpDef {
public:
    explicit IdxRig(const char *name) : OpDef(name)
    {
        this->Input("x").ParamType(REQUIRED).DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND});
        this->Input("xs").ParamType(REQUIRED).DataType({ge::DT_FLOAT})
            .Format({ge::FORMAT_ND});
        this->Input("par").ParamType(REQUIRED).DataType({ge::DT_INT32})
            .Format({ge::FORMAT_ND});
        this->Output("out").ParamType(REQUIRED).DataType({ge::DT_INT32})
            .Format({ge::FORMAT_ND});
        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
        this->AICore().SetTiling(optiling::TilingFunc).AddConfig("ascend910b");
    }
};
OP_ADD(IdxRig);
}  // namespace ops
