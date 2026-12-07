// ===== bdprobe（**只用于测量，不是候选包**）：host 侧 =====
//
// 唯一职责：
//   ① 打印本机平台报告的核数（GetCoreNum / GetCoreNumAic / GetCoreNumAiv / GetCoreNumVector）；
//   ② 按环境变量 RADIUS_BD 指定的值调 SetBlockDim（缺省 = min(GetCoreNumAiv(), m)，
//      与生产 host 的 `block_dim = min(num_cores_aiv, m)` 完全一致）；
//   ③ 把「申请值」与「平台 AIV 值」经 tiling 带给内核（spin / qblk 两个字段复用）。
//
// 为什么用环境变量而不是两个包：一个包 + 一次安装就能扫任意 B，且**同一份 .so** ⇒
//   B=48 与 B=40 之间唯一的差别就是 SetBlockDim 的那个整数，没有别的可疑变量。
#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"

#include <cstdio>
#include <cstdlib>

#include "../op_kernel/radius_tiling.h"
#include "../op_kernel/tiling_key_radius.h"

namespace optiling {
    static ge::graphStatus TilingFunc(gert::TilingContext *context) {
        auto platform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
        int32_t aiv = static_cast<int32_t>(platform.GetCoreNumAiv());
        int32_t aic = static_cast<int32_t>(platform.GetCoreNumAic());
        int32_t all = static_cast<int32_t>(platform.GetCoreNum());
        int32_t vec = static_cast<int32_t>(platform.GetCoreNumVector());
        if (aiv <= 0) { aiv = 1; }

        const gert::StorageShape *shape_x = context->GetInputShape(0);
        const gert::StorageShape *shape_y = context->GetInputShape(1);
        const gert::StorageShape *shape_px = context->GetInputShape(2);
        const gert::StorageShape *shape_py = context->GetInputShape(3);
        if (shape_x == nullptr || shape_y == nullptr || shape_px == nullptr || shape_py == nullptr) {
            return ge::GRAPH_FAILED;
        }
        int64_t n = shape_x->GetStorageShape().GetDim(0);
        int64_t d = (shape_x->GetStorageShape().GetDimNum() > 1) ? shape_x->GetStorageShape().GetDim(1) : 1;
        int64_t m = shape_y->GetStorageShape().GetDim(0);
        int64_t bx = shape_px->GetStorageShape().GetDim(0) - 1;
        int64_t by = shape_py->GetStorageShape().GetDim(0) - 1;
        if (bx < 0) { bx = 0; }
        if (by < 0) { by = 0; }

        ge::DataType dtype_x = context->GetInputDesc(0)->GetDataType();
        uint32_t DT_X = static_cast<uint32_t>(dtype_x);
        ASCENDC_TPL_SEL_PARAM(context, DT_X);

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
        tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;

        // 申请值：RADIUS_BD 显式指定优先；否则与生产 host 同一条公式 min(AIV, m)
        int32_t block_dim = aiv;
        if (m > 0 && m < static_cast<int64_t>(block_dim)) {
            block_dim = static_cast<int32_t>(m);
        }
        const char *env = getenv("RADIUS_BD");
        if (env != nullptr && env[0] != '\0') {
            block_dim = atoi(env);
        }
        if (block_dim < 1) { block_dim = 1; }
        context->SetBlockDim(block_dim);

        tiling->spin = static_cast<uint32_t>(block_dim);          // 申请值 → 内核（out[62]）
        tiling->qblk = static_cast<uint32_t>(aiv < 0 ? 0 : aiv);   // 平台 AIV → 内核（out[63]）

        fprintf(stderr,
                "[BDPROBE] GetCoreNum=%d GetCoreNumAic=%d GetCoreNumAiv=%d GetCoreNumVector=%d "
                "GetSocVersion=%d | m=%lld n=%lld k=%lld | requested_bd=%d\n",
                all, aic, aiv, vec, static_cast<int>(platform.GetSocVersion()),
                static_cast<long long>(m), static_cast<long long>(n), static_cast<long long>(k),
                block_dim);
        fflush(stderr);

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
            this->Input("x").ParamType(REQUIRED).DataType({ge::DT_FLOAT, ge::DT_FLOAT16}).Format({ge::FORMAT_ND, ge::FORMAT_ND});
            this->Input("y").ParamType(REQUIRED).DataType({ge::DT_FLOAT, ge::DT_FLOAT16}).Format({ge::FORMAT_ND, ge::FORMAT_ND});
            this->Input("ptr_x").ParamType(REQUIRED).DataType({ge::DT_INT64, ge::DT_INT64}).Format({ge::FORMAT_ND, ge::FORMAT_ND});
            this->Input("ptr_y").ParamType(REQUIRED).DataType({ge::DT_INT64, ge::DT_INT64}).Format({ge::FORMAT_ND, ge::FORMAT_ND});
            this->Output("out").ParamType(REQUIRED).DataType({ge::DT_INT64, ge::DT_INT64}).Format({ge::FORMAT_ND, ge::FORMAT_ND});
            this->Attr("r").AttrType(OPTIONAL).Float(1.0);
            this->Attr("max_num_neighbors").AttrType(OPTIONAL).Int(32);
            this->Attr("ignore_same_index").AttrType(OPTIONAL).Bool();
            this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
            this->AICore().SetTiling(optiling::TilingFunc).AddConfig("ascend910b");
        }
    };
    OP_ADD(Radius);
}  // namespace ops
