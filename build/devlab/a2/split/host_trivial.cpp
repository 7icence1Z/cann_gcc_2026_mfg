// host_trivial.cpp -- 诊断双胞胎：**只把 TilingFunc 换成硬编码常数**（c1 格：m=75 K=32 n=1025 D=3
// fp32, 单批 ptr=[0,n]/[0,m]），用来把 aclnnRadiusGetWorkspaceSize 的 39 µs 拆成
//   「我们的 tiling 工作（平台查询 + 4 个 shape 读 + attr 解析 + 分支）」 vs 「aclnn 包装本身」。
//
// 非卖品：常数是钉死在这个格上的，语义正确仅对这一格成立。op def / kernel 一字未动。
#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"

#include "../op_kernel/radius_tiling.h"
#include "../op_kernel/tiling_key_radius.h"

namespace optiling {
    static ge::graphStatus TilingFunc(gert::TilingContext *context) {
        RadiusTilingData *tiling = context->GetTilingData<RadiusTilingData>();
        tiling->n = 1025u;
        tiling->m = 75u;
        tiling->d = 3u;
        tiling->k = 32u;
        tiling->bx = 1u;
        tiling->by = 1u;
        tiling->isFp16 = 0u;
        tiling->ignoreSame = 0u;
        tiling->r = 0.5f;
        tiling->r2 = 0.25f;
        tiling->spin = 0u;
        tiling->qblk = 0u;
        uint32_t DT_X = static_cast<uint32_t>(ge::DT_FLOAT);
        ASCENDC_TPL_SEL_PARAM(context, DT_X);
        context->SetBlockDim(40);
        size_t *currentWorkspace = context->GetWorkspaceSizes(1);
        currentWorkspace[0] = 0;
        return ge::GRAPH_SUCCESS;
    }
}  // namespace optiling

namespace ge {
    static graphStatus InferShape(gert::InferShapeContext *context) {
        return GRAPH_SUCCESS;
    }
    static graphStatus InferDataType(gert::InferDataTypeContext *context) {
        return ge::GRAPH_SUCCESS;
    }
}  // namespace ge

namespace ops {
    class Radius : public OpDef {
    public:
        explicit Radius(const char *name) : OpDef(name) {
            this->Input("x")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT, ge::DT_FLOAT16})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND});
            this->Input("y")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT, ge::DT_FLOAT16})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND});
            this->Input("ptr_x")
                .ParamType(REQUIRED)
                .DataType({ge::DT_INT64, ge::DT_INT64})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND});
            this->Input("ptr_y")
                .ParamType(REQUIRED)
                .DataType({ge::DT_INT64, ge::DT_INT64})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND});
            this->Output("out")
                .ParamType(REQUIRED)
                .DataType({ge::DT_INT64, ge::DT_INT64})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND});
            this->Attr("r").AttrType(OPTIONAL).Float(1.0);
            this->Attr("max_num_neighbors").AttrType(OPTIONAL).Int(32);
            this->Attr("ignore_same_index").AttrType(OPTIONAL).Bool();
            this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
            this->AICore()
                .SetTiling(optiling::TilingFunc)
                .AddConfig("ascend910b");
        }
    };
    OP_ADD(Radius);
}
