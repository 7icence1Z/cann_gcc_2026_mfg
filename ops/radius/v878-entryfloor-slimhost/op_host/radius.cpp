// Host侧Tiling实现 —— [v878-entryfloor-slimhost] 探针：tiling 段砍到最小
//
// ⚠️ 这是探针，输出必定不正确，判题会 WA，**这是预期**。
//
// 内核与 `v878-entryfloor` **逐字节相同**（md5 见本包 NOTES），唯一变量就在本文件：
//   只留四件事 —— ① 选对 tiling key ② 填 tiling 结构体 ③ 开核 ④ workspace = 0
//   ⇒ (v878-entryfloor) − (本包) = **host tiling 的 CPU 成本**。
// 砍掉的（全部只算不用的活）：platform/GetCoreNumAiv、4× `GetInputShape` + 空指针判、
//   `GetStorageShape().GetDim()` 若干次、`GetInputDesc(0)->GetDataType()` 那次**保留**（tiling key 要用）、
//   三个 attr 的读与默认值、`r2` 的乘除、那个「计时尺子」的 mw/spin 计算（它算完**从不写回** tiling，
//   本来就是死代码，见 v870 host L78-108）、qblk 分档、wide_axis 分类与两次 clamp。
// 保留 `GetInputDesc(0)` 是**故意**的：tiling key 决定框架发哪个 kernel 变体，省了就不是"更省的同一件事"。
// blockDim 固定 20：与 `v878-entryfloor` 在用例 1 上的实际值一致（该格 m=75 ⇒ min(40,75)=40 ⇒ 钳到 20），
//   ⇒ 两个包的差异只剩 host CPU 那一项，块数不可混淆。
#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"

#include "../op_kernel/radius_tiling.h"
#include "../op_kernel/tiling_key_radius.h"

namespace optiling {
    static ge::graphStatus TilingFunc(gert::TilingContext *context) {
        ge::DataType dtype_x = context->GetInputDesc(0)->GetDataType();
        uint32_t DT_X = static_cast<uint32_t>(dtype_x);
        ASCENDC_TPL_SEL_PARAM(context, DT_X);

        RadiusTilingData *tiling = context->GetTilingData<RadiusTilingData>();
        tiling->n = 0u;
        tiling->m = 0u;
        tiling->d = 0u;
        tiling->k = 0u;
        tiling->bx = 0u;
        tiling->by = 0u;
        tiling->isFp16 = (dtype_x == ge::DT_FLOAT16) ? 1u : 0u;
        tiling->ignoreSame = 0u;
        tiling->r = 0.0f;
        tiling->r2 = 0.0f;
        tiling->spin = 0u;
        tiling->qblk = 0u;

        context->SetBlockDim(20);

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
}  // namespace ops
