// ---------------------------------------------------------------------------
// v572-scratch-floor : host tiling
//
// 接口层 ABI（TilingFunc / InferShape / InferDataType / OpDef / 模板选择）与官方
// 模板逐字一致，未改一字。这里只做 shape/attr 解析 + 填 36 B 的 tiling。
//
// 三条 host 侧纪律：
//   ① **不读** ptr_x / ptr_y 的内容（一次 D2H 同步 +920~1020 µs，µs 级用例直接归零）；
//      批边界一律在 kernel 里用 GM 标量读 + 线性扫描。
//   ② workspace 严格为 0（本算子不需要任何跨核中转）。
//   ③ host 侧只有常数时间算术，无循环、无动态分配、无 tmp buffer。
// ---------------------------------------------------------------------------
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
        uint64_t ub_size = 0;
        platform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ub_size);

        // x: (N, D)  y: (M, D)  ptr_x: (Bx+1)  ptr_y: (By+1)
        const gert::StorageShape *sx = context->GetInputShape(0);
        const gert::StorageShape *sy = context->GetInputShape(1);
        const gert::StorageShape *spx = context->GetInputShape(2);
        const gert::StorageShape *spy = context->GetInputShape(3);
        if (sx == nullptr || sy == nullptr || spx == nullptr || spy == nullptr) {
            return ge::GRAPH_FAILED;
        }
        int64_t n = sx->GetStorageShape().GetDim(0);
        int64_t dd = (sx->GetStorageShape().GetDimNum() > 1) ? sx->GetStorageShape().GetDim(1) : 1;
        int64_t m = sy->GetStorageShape().GetDim(0);
        int64_t bx = spx->GetStorageShape().GetDim(0) - 1;
        int64_t by = spy->GetStorageShape().GetDim(0) - 1;
        if (bx < 0) {
            bx = 0;
        }
        if (by < 0) {
            by = 0;
        }

        // dtype -> tiling key（DT_X 一维，见 tiling_key_radius.h）
        ge::DataType dtype_x = context->GetInputDesc(0)->GetDataType();
        uint32_t DT_X = static_cast<uint32_t>(dtype_x);
        ASCENDC_TPL_SEL_PARAM(context, DT_X);

        // 属性：三个都是 OPTIONAL，取不到时用题面默认值（r=1.0 / K=32 / false）
        const gert::RuntimeAttrs *attrs = context->GetAttrs();
        const float *attr_r = (attrs != nullptr) ? attrs->GetFloat(0) : nullptr;
        const int64_t *attr_k = (attrs != nullptr) ? attrs->GetInt(1) : nullptr;
        const bool *attr_ign = (attrs != nullptr) ? attrs->GetBool(2) : nullptr;
        float r = (attr_r != nullptr) ? *attr_r : 1.0f;
        int64_t k = (attr_k != nullptr) ? *attr_k : 32;
        if (k < 0) {
            k = 0;
        }
        const bool ignore_same = (attr_ign != nullptr) ? *attr_ign : false;

        // blockDim = min(AIV 核数, 查询数)：查询是并行轴，多开的核属于纯唤醒浪费
        uint32_t bd = static_cast<uint32_t>(num_cores_aiv);
        if (m > 0 && static_cast<int64_t>(bd) > m) {
            bd = static_cast<uint32_t>(m);
        }
        if (bd == 0u) {
            bd = 1u;
        }

        // 每核查询数上界 -> y 缓存 / 计数器规模；再由 UB 预算反推一次能缓存多少点 x
        uint32_t qmax = (m > 0) ? static_cast<uint32_t>((m + bd - 1) / bd) : 1u;
        if (qmax == 0u) {
            qmax = 1u;
        }
        uint32_t qcap = (qmax < radius_plan::kQBlk) ? qmax : radius_plan::kQBlk;
        uint32_t ddk = 2u;
        if (dd == 3) {
            ddk = 3u;
        }
        uint32_t nu = (n > 0) ? static_cast<uint32_t>(n) : 1u;
        uint32_t cp = radius_plan::PickCp(nu, ddk, ub_size, qcap);

        RadiusTilingData *tiling = context->GetTilingData<RadiusTilingData>();
        tiling->n = (n > 0) ? static_cast<uint32_t>(n) : 0u;
        tiling->m = (m > 0) ? static_cast<uint32_t>(m) : 0u;
        tiling->k = static_cast<uint32_t>(k);
        tiling->dd = static_cast<uint32_t>(dd);
        tiling->bx = static_cast<uint32_t>(bx);
        tiling->by = static_cast<uint32_t>(by);
        tiling->ign = ignore_same ? 1u : 0u;
        tiling->cp = cp;
        // 题面 L271：r >= 0，且 r = 0 时该查询无命中（槽位全 (-1,-1)）
        //   ⇒ 用 r2 = -1 作为「零命中」哨兵，kernel 见到负数直接铺满 -1，
        //     与「r > 0 但 r*r 下溢成 0」严格区分开。
        tiling->r2 = (r > 0.0f) ? (r * r) : (-1.0f);

        context->SetBlockDim(bd);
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
        return GRAPH_SUCCESS;
    }
}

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
            this->AICore().SetTiling(optiling::TilingFunc).AddConfig("ascend910b");
        }
    };
    OP_ADD(Radius);
}  // namespace ops
