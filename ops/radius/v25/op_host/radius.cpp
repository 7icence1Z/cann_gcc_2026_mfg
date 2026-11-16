// Host侧Tiling实现
//
// [v01] 设计约束（几乎全部来自 AGENTS.md §3/§5）：
//   1. workspace 严格 0 —— 本算子不需要任何跨核中转，一个字节都不申请。
//      （线上把 aclrtMalloc 计入算子耗时，实测 +920~1020 µs ⇒ 小用例直接归零）
//   2. host 侧**不读** ptr_x/ptr_y 的内容（那是一次 D2H 同步，µs 级用例会被它吃掉），
//      批边界一律在 kernel 里用 GM 标量读 + 二分找。
//   3. host 侧只做 shape/attr 解析 + 填 tiling 结构体，无循环、无动态分配。
//   4. blockDim = min(AIV 核数, 查询数)：查询是并行轴，多开的核纯属唤醒浪费。
#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"

#include "../op_kernel/radius_tiling.h"
#include "../op_kernel/tiling_key_radius.h"

namespace optiling {
    static ge::graphStatus TilingFunc(gert::TilingContext *context) {
        auto platform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
        int32_t num_cores_aiv = platform.GetCoreNumAiv();
        if (num_cores_aiv <= 0) {
            num_cores_aiv = 1;
        }

        const gert::StorageShape *shape_x = context->GetInputShape(0);
        const gert::StorageShape *shape_y = context->GetInputShape(1);
        const gert::StorageShape *shape_px = context->GetInputShape(2);
        const gert::StorageShape *shape_py = context->GetInputShape(3);
        if (shape_x == nullptr || shape_y == nullptr || shape_px == nullptr || shape_py == nullptr) {
            return ge::GRAPH_FAILED;
        }

        // x: (N, D)，y: (M, D)，ptr_x: (Rx)，ptr_y: (Ry)
        int64_t n = shape_x->GetStorageShape().GetDim(0);
        int64_t d = (shape_x->GetStorageShape().GetDimNum() > 1) ? shape_x->GetStorageShape().GetDim(1) : 1;
        int64_t m = shape_y->GetStorageShape().GetDim(0);
        int64_t bx = shape_px->GetStorageShape().GetDim(0) - 1;
        int64_t by = shape_py->GetStorageShape().GetDim(0) - 1;
        if (bx < 0) { bx = 0; }
        if (by < 0) { by = 0; }

        // [v25-H1] D 只有 {2,3} 两个合法值（权威规格）。这里显式夹住，保证：
        //   * kernel 的模板实例只有 <2,*>/<3,*> 四个，不会因为脏 shape 生成第 5 个实例；
        //   * D 被夹成 2 时，若真实行宽只有 1 个分量，越界读的是"下一点的第 0 分量"
        //     （仍在 N*D 缓冲区内，除最后一点外不会真越界）——**D∉{2,3} 属域外输入**，
        //     记录在此，不做静默"正确性承诺"。
        if (d < 2) { d = 2; }
        if (d > 3) { d = 3; }
        if (n < 0) { n = 0; }
        if (m < 0) { m = 0; }

        // 数据类型 ⇒ tiling key（DT_X 一维，见 tiling_key_radius.h）。
        const gert::TensorDesc *desc_x = context->GetInputDesc(0);
        if (desc_x == nullptr) {
            return ge::GRAPH_FAILED;
        }
        ge::DataType dtype_x = desc_x->GetDataType();
        uint32_t DT_X = static_cast<uint32_t>(dtype_x);
        ASCENDC_TPL_SEL_PARAM(context, DT_X);

        // 属性：三个都是 OPTIONAL，取不到时必须给默认值（题面默认 r=1.0 / K=32 / false）
        const gert::RuntimeAttrs *attrs = context->GetAttrs();
        const float *attr_r = (attrs != nullptr) ? attrs->GetFloat(0) : nullptr;
        const int64_t *attr_k = (attrs != nullptr) ? attrs->GetInt(1) : nullptr;
        const bool *attr_ign = (attrs != nullptr) ? attrs->GetBool(2) : nullptr;
        float r = (attr_r != nullptr) ? *attr_r : 1.0f;
        int64_t k = (attr_k != nullptr) ? *attr_k : 32;
        bool ignore_same = (attr_ign != nullptr) ? *attr_ign : false;
        if (k < 0) { k = 0; }

        RadiusTilingData *tiling = context->GetTilingData<RadiusTilingData>();
        tiling->n = static_cast<uint32_t>(n);
        tiling->m = static_cast<uint32_t>(m);
        tiling->d = static_cast<uint32_t>(d);
        tiling->k = static_cast<uint32_t>(k);
        tiling->bx = static_cast<uint32_t>(bx);
        tiling->by = static_cast<uint32_t>(by);
        tiling->isFp16 = (dtype_x == ge::DT_FLOAT16) ? 1u : 0u;
        tiling->ignoreSame = ignore_same ? 1u : 0u;
        tiling->r = r;
        // [v01-fix2] 必须用 "r > 0" 判据而不是 r*r：r 为负时 r*r > 0 会让 kernel 走进扫描分支
        //   并真的产生命中，而契约 C3 要求 r <= 0 一律无命中（题面：r = 0 时整段 (-1,-1)）。
        tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;

        // 查询是唯一的并行轴 ⇒ 核数不超过查询数；查询为 0 时也要开 1 个核（框架要求 >= 1）
        // [v25-H2] 边界逐值核对（num_cores_aiv = 40 时）：
        //   m = 0 ⇒ 1（没有查询，不必唤醒 40 个核，kernel 侧第一行就 return）
        //   m = 1 ⇒ 1     m = 39 ⇒ 39     m = 40 ⇒ 40     m = 41 ⇒ 40
        //   m > 40 ⇒ 40：每核 [m*bid/40, m*(bid+1)/40)，并集恰为 [0,m)，两两不重叠
        int32_t block_dim = num_cores_aiv;
        if (m <= 0) {
            block_dim = 1;
        } else if (m < static_cast<int64_t>(block_dim)) {
            block_dim = static_cast<int32_t>(m);
        }
        if (block_dim < 1) { block_dim = 1; }
        context->SetBlockDim(block_dim);

        // workspace 严格 0：本算子所有跨核通信为零，输出按查询定槽位、各核写各核的区间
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
