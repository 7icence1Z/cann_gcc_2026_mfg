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

        // 数据类型 ⇒ tiling key（DT_X 一维，见 tiling_key_radius.h）。
        ge::DataType dtype_x = context->GetInputDesc(0)->GetDataType();
        uint32_t DT_X = static_cast<uint32_t>(dtype_x);

        // 属性：三个都是 OPTIONAL，取不到时必须给默认值（题面默认 r=1.0 / K=32 / false）
        const gert::RuntimeAttrs *attrs = context->GetAttrs();
        const float *attr_r = (attrs != nullptr) ? attrs->GetFloat(0) : nullptr;
        const int64_t *attr_k = (attrs != nullptr) ? attrs->GetInt(1) : nullptr;
        const bool *attr_ign = (attrs != nullptr) ? attrs->GetBool(2) : nullptr;
        float r = (attr_r != nullptr) ? *attr_r : 1.0f;
        int64_t k = (attr_k != nullptr) ? *attr_k : 32;
        bool ignore_same = (attr_ign != nullptr) ? *attr_ign : false;
        if (k < 0) { k = 0; }

        const bool wide_axis = (n >= 8192) || ((m > 0) && (m * k >= 65536));
        const uint32_t SMALL_US = wide_axis ? 0u : 1u;

        const bool kW_h = ((k & 7) != 0);
        const bool f16d2 = (dtype_x == ge::DT_FLOAT16) && (d == 2);
        const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&
                                ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
                                (n >= 4096) && (n <= 16777216) &&
                                (m >= (kW_h ? 1024 : 512)) && (m <= 131072) &&
                                ((((f16d2 && (k >= 16)) || (k >= 32)) &&
                                  (k <= 2048) && ((k & 7) == 0)) ||
                                 ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&
                                  (k >= 9) && (k <= 31))) &&
                                (r > 0.0f) && (r * r <= 3.402823466e38f);
        const uint32_t USE_CSR = csr_shaped ? 1u : 0u;
        // 三轴顺序必须与 tiling_key_radius.h 的 ARGS_DECL 顺序、kernel `radius<DT_X, SMALL_US, USE_CSR>`
        // 的模板参数顺序**逐字一致**（框架按位置配对）。
        ASCENDC_TPL_SEL_PARAM(context, DT_X, SMALL_US, USE_CSR);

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

        tiling->spin = 0u;

        uint32_t qblk = 0u;
        const bool single_batch = (bx <= 1 && by <= 1);
        if (single_batch) {
            if (dtype_x == ge::DT_FLOAT16) {
                qblk = (d >= 3) ? 2u : 8u;
            } else {
                qblk = (k >= 64) ? 4u : 8u;
            }
        }
        tiling->qblk = qblk;

        // 查询是唯一的并行轴 ⇒ 核数不超过查询数；查询为 0 时也要开 1 个核（框架要求 >= 1）
        int32_t block_dim = num_cores_aiv;
        if (m > 0 && m < static_cast<int64_t>(block_dim)) {
            block_dim = static_cast<int32_t>(m);
        }
        int32_t cap = wide_axis ? block_dim : 20;
        if (!wide_axis) {
            const int64_t halfm = ((m > 0) ? (m + 1) : 1) / 2;   // = ceil(m/2)，m=0 保 1
            cap = (halfm < 20) ? (int32_t)halfm : 20;
            if (cap < 1) { cap = 1; }
            if ((m > 0) && (cap > 0)) {
                const int64_t nq0  = (m + cap - 1) / cap;      // = ceil(m/cap)
                const int64_t bstar = (m + nq0 - 1) / nq0;     // = ceil(m/nq0) ⇒ ceil(m/bstar) == nq0
                if ((bstar > 0) && (bstar < (int64_t)cap)) { cap = (int32_t)bstar; }
            }
        // [v2121] 回滚 v2115/v2119 thin0/thin1 成本模型降 B（T30 c1 6.853 -> 8.407 us 退化），保留 v2098 bstar
        }
        if (!wide_axis && (bx <= 1) && (by <= 1) && (m >= 64) && (m < 128) && (cap > 12)) { cap = 12; }
        if (cap < block_dim) { block_dim = cap; }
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
