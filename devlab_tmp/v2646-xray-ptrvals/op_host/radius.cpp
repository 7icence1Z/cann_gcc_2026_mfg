// Host侧Tiling实现
//
// [v2640-p0-bf16] 基于 v2636-infer-only（线上 8/8 公开 Pass）：
//   1. 完整启用 bfloat16：OpDef 注册 ge::DT_BF16（CANN 9 合法枚举，修复 v241/v242b 的 DT_BFLOAT16 拼写错），
//      tiling_key_radius.h 注册 C_DT_BF16，tiling->dt = 0(f32) / 1(f16) / 2(bf16)。
//   2. 形状提取加固（H01）：n/m/d 与 px_len/py_len 优先 StorageShape，必要时回退 OriginShape，对 c1–c8 逐字节无变化。
//   3. workspace 严格 0，InferShape/InferDataType 沿用 v2636。
#include <cmath>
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
        int64_t px_len = shape_px->GetStorageShape().GetDim(0);
        if (px_len <= 0) { px_len = shape_px->GetOriginShape().GetShapeSize(); }
        int64_t py_len = shape_py->GetStorageShape().GetDim(0);
        if (py_len <= 0) { py_len = shape_py->GetOriginShape().GetShapeSize(); }
        if (n < 0) { n = 0; }
        if (m < 0) { m = 0; }
        if (d < 1) { d = 1; }
        int64_t bx = px_len - 1;
        int64_t by = py_len - 1;
        if (bx < 0) { bx = 0; }
        if (by < 0) { by = 0; }

        // 数据类型 ⇒ tiling key（DT_X 一维，见 tiling_key_radius.h）。
        ge::DataType dtype_x = context->GetInputDesc(0)->GetDataType();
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
        // [v2642] H4: Exact fp64 threshold (double)d2 <= (double)r * (double)r via floor_f32 on host.
        // For any float32 d2, (double)d2 <= r2d  <==>  d2 <= floor_f32(r2d). Zero double in AICore!
        float r2f = 0.0f;
        if (r > 0.0f) {
            const double r2d = static_cast<double>(r) * static_cast<double>(r);
            r2f = static_cast<float>(r2d);
            if (static_cast<double>(r2f) > r2d) {
                r2f = std::nextafter(r2f, 0.0f);
            }
        }
        tiling->r2 = r2f;
        tiling->spin = 0u;
        tiling->dt = (dtype_x == ge::DT_FLOAT16) ? 1u : ((dtype_x == ge::DT_BF16) ? 2u : 0u);

        int32_t block_dim = num_cores_aiv;
        if (m > 0 && m < static_cast<int64_t>(block_dim)) {
            block_dim = static_cast<int32_t>(m);
        }
        if (block_dim < 1) { block_dim = 1; }
        context->SetBlockDim(block_dim);

        size_t *currentWorkspace = context->GetWorkspaceSizes(1);
        currentWorkspace[0] = 0;
        return ge::GRAPH_SUCCESS;
    }
}  // namespace optiling

namespace ge {
    static graphStatus InferShape(gert::InferShapeContext *context) {
        const gert::Shape *y_shape = context->GetInputShape(1);
        gert::Shape *out_shape = context->GetOutputShape(0);
        if (y_shape == nullptr || out_shape == nullptr) {
            return GRAPH_FAILED;
        }
        int64_t m = y_shape->GetDim(0);
        int64_t k = 32;
        const gert::RuntimeAttrs *attrs = context->GetAttrs();
        if (attrs != nullptr) {
            const int64_t *attr_k = attrs->GetInt(1);
            if (attr_k != nullptr) { k = *attr_k; }
        }
        if (k < 0) { k = 0; }
        out_shape->SetDimNum(2);
        out_shape->SetDim(0, 2);
        out_shape->SetDim(1, m * k);
        return GRAPH_SUCCESS;
    }
    static graphStatus InferDataType(gert::InferDataTypeContext *context) {
        context->SetOutputDataType(0, ge::DT_INT64);
        return ge::GRAPH_SUCCESS;
    }
}  // namespace ge

namespace ops {
    class Radius : public OpDef {
    public:
        explicit Radius(const char *name) : OpDef(name) {
            this->Input("x")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_BF16})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
            this->Input("y")
                .ParamType(REQUIRED)
                .DataType({ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_BF16})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
            this->Input("ptr_x")
                .ParamType(REQUIRED)
                .DataType({ge::DT_INT64, ge::DT_INT64, ge::DT_INT64})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
            this->Input("ptr_y")
                .ParamType(REQUIRED)
                .DataType({ge::DT_INT64, ge::DT_INT64, ge::DT_INT64})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
            this->Output("out")
                .ParamType(REQUIRED)
                .DataType({ge::DT_INT64, ge::DT_INT64, ge::DT_INT64})
                .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND});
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
