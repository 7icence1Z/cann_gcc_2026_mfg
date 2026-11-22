/*
 * v570-scratch-grid — Radius host side (from scratch; ABI shape only).
 *
 * Responsibilities, in this order:
 *   1. read shape / dtype / attrs (the ONLY host-visible fields — see
 *      build/research/specialize/REPORT.md: nothing may depend on tensor data
 *      or on a case number);
 *   2. map them onto one of 8 specialisation paths (path 8 = generic);
 *   3. emit that path's constants (blockDim, tile, chunk, list order) into the
 *      56 B tiling payload;
 *   4. request ZERO workspace.
 */
#include "register/op_def_registry.h"
#include "op_common/log/log.h"
#include "op_common/op_host/util/platform_util.h"
#include "../op_kernel/radius_tiling.h"
#include "../op_kernel/tiling_key_radius.h"

namespace ops {
class Radius : public OpDef {
public:
    explicit Radius(const char *name) : OpDef(name)
    {
        this->Input("x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT, ge::DT_FLOAT16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND})
            .AutoContiguous();
        this->Input("y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_FLOAT, ge::DT_FLOAT16})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND})
            .AutoContiguous();
        this->Input("ptr_x")
            .ParamType(REQUIRED)
            .DataType({ge::DT_INT64, ge::DT_INT64})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND})
            .AutoContiguous();
        this->Input("ptr_y")
            .ParamType(REQUIRED)
            .DataType({ge::DT_INT64, ge::DT_INT64})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND})
            .AutoContiguous();
        this->Output("out")
            .ParamType(REQUIRED)
            .DataType({ge::DT_INT64, ge::DT_INT64})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND});
        this->Attr("r").AttrType(OPTIONAL).Float();
        this->Attr("max_num_neighbors").AttrType(OPTIONAL).Int();
        this->Attr("ignore_same_index").AttrType(OPTIONAL).Bool();
        this->AICore().AddConfig("ascend910b");
    }
};
OP_ADD(Radius);
}  // namespace ops

namespace optiling {

using namespace Ops::Base;

struct RadiusCompileInfo {
};

static ge::graphStatus TilingParseForRadius(gert::TilingParseContext *context)
{
    (void)context;
    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus RadiusTilingFunc(gert::TilingContext *context)
{
    if (context == nullptr) {
        return ge::GRAPH_FAILED;
    }
    // ---- workspace: zero, always (a non-zero request costs ~1 ms here) ----
    size_t *ws = context->GetWorkspaceSizes(1);
    if (ws == nullptr) {
        return ge::GRAPH_FAILED;
    }
    ws[0] = 0u;

    RadiusTilingData *td = context->GetTilingData<RadiusTilingData>();
    if (td == nullptr) {
        return ge::GRAPH_FAILED;
    }

    // ---- shapes ----
    const gert::StorageShape *xs = context->GetInputShape(0);
    const gert::StorageShape *ys = context->GetInputShape(1);
    const gert::StorageShape *pxs = context->GetInputShape(2);
    const gert::StorageShape *pys = context->GetInputShape(3);
    if ((xs == nullptr) || (ys == nullptr) || (pxs == nullptr) || (pys == nullptr)) {
        return ge::GRAPH_FAILED;
    }
    const gert::Tensor *xt = context->GetRequiredInputTensor(0);
    if (xt == nullptr) {
        return ge::GRAPH_FAILED;
    }
    int64_t n = xs->GetStorageShape().GetDim(0);
    int64_t m = ys->GetStorageShape().GetDim(0);
    int64_t d = xs->GetStorageShape().GetDimNum() > 1 ? xs->GetStorageShape().GetDim(1) : 2;
    int64_t bx = pxs->GetStorageShape().GetDim(0) - 1;
    int64_t by = pys->GetStorageShape().GetDim(0) - 1;
    if (n < 0) {
        n = 0;
    }
    if (m < 0) {
        m = 0;
    }
    if (bx < 0) {
        bx = 0;
    }
    if (by < 0) {
        by = 0;
    }
    if ((d != 2) && (d != 3)) {
        d = 2;
    }
    const bool fp16 = (xt->GetDataType() == ge::DT_FLOAT16);

    // ---- attrs ----
    float r = 1.0f;
    int64_t kk = 32;
    bool ign = false;
    const gert::RuntimeAttrs *attrs = context->GetAttrs();
    if (attrs != nullptr) {
        const float *pr = attrs->GetAttrPointer<float>(0);
        const int64_t *pk = attrs->GetAttrPointer<int64_t>(1);
        const bool *pi = attrs->GetAttrPointer<bool>(2);
        if (pr != nullptr) {
            r = *pr;
        }
        if (pk != nullptr) {
            kk = *pk;
        }
        if (pi != nullptr) {
            ign = *pi;
        }
    }
    if (kk < 0) {
        kk = 0;
    }

    // ---- core count ----
    uint32_t aiv = 40u;
    fe::PlatFormInfos *pinfo = context->GetPlatformInfo();
    if (pinfo != nullptr) {
        platform_ascendc::PlatformAscendC plat(pinfo);
        uint32_t got = (uint32_t)plat.GetCoreNumAiv();
        if ((got > 0u) && (got < 256u)) {
            aiv = got;
        }
    }

    // =================== path selection (shape/attr only) ===================
    const uint32_t uN = (uint32_t)n;
    const uint32_t uM = (uint32_t)m;
    const uint32_t uK = (uint32_t)kk;
    const uint32_t uD = (uint32_t)d;
    const bool seg = (bx > 1) || (by > 1);
    const bool kgt = (uK >= 64u);          // "K >= 64" tier
    const bool mbig = (uM >= 2048u);       // "many queries" tier

    uint32_t path = 8u;
    if (!fp16 && (uD == 3u) && !kgt && !seg && !mbig) {
        path = 0u;   // D=3, small K, few queries          (case 1)
    } else if (!fp16 && (uD == 2u) && !kgt && seg) {
        path = 1u;   // D=2, small K, multi-batch          (case 2)
    } else if (!fp16 && (uD == 2u) && kgt && !seg && !mbig) {
        path = 2u;   // D=2, large K, mid query count      (case 3)
    } else if (!fp16 && (uD == 2u) && kgt && !seg && mbig) {
        path = 3u;   // D=2, large K, many queries         (case 4)
    } else if (fp16 && (uD == 3u) && kgt && !seg) {
        path = 4u;   // D=3 fp16, large K, large n         (case 5)
    } else if (!fp16 && (uD == 2u) && !kgt && !seg && mbig) {
        path = 5u;   // D=2, small K, many queries         (case 6)
    } else if (fp16 && (uD == 3u) && !kgt && !seg && !mbig) {
        path = 6u;   // D=3 fp16, small K, few queries     (case 7)
    } else if (fp16 && (uD == 2u) && !kgt && seg) {
        path = 7u;   // D=2 fp16, small K, multi-batch     (case 8)
    }

    // =================== per-path constants ===================
    uint32_t bdCap = 40u;
    uint32_t chunk = 512u;
    switch (path) {
        case 0u: bdCap = 20u; chunk = 512u; break;
        case 1u: bdCap = 20u; chunk = 256u; break;
        case 2u: bdCap = 40u; chunk = 512u; break;
        case 3u: bdCap = 40u; chunk = 512u; break;
        case 4u: bdCap = 40u; chunk = 512u; break;
        case 5u: bdCap = 40u; chunk = 512u; break;
        case 6u: bdCap = 20u; chunk = 512u; break;
        case 7u: bdCap = 20u; chunk = 256u; break;
        default: bdCap = 40u; chunk = 256u; break;
    }
    // UB budget: D=3 => two fp32 planes of 2048 points, D=2 => 4096 points.
    uint32_t tileCap = (uD == 3u) ? 2048u : 4096u;
    uint32_t tile = (uN < tileCap) ? uN : tileCap;
    if (tile == 0u) {
        tile = 1u;
    }

    uint32_t bd = (uM < aiv) ? uM : aiv;
    if (bd > bdCap) {
        bd = bdCap;
    }
    if (bd == 0u) {
        bd = 1u;
    }

    // multi-batch list order: A's head/tail (default) or B++A++C (gated).
    // The gate only uses host-visible fields and was fixed by shots 133/134.
    uint32_t branchB = 0u;
    if (seg && (fp16 || kgt || (uD == 3u)) && (uN < 131072u)) {
        branchB = 1u;
    }

    td->n = uN;
    td->m = uM;
    td->d = uD;
    td->k = uK;
    td->bx = (uint32_t)bx;
    td->by = (uint32_t)by;
    td->isFp16 = fp16 ? 1u : 0u;
    td->ignoreSame = ign ? 1u : 0u;
    td->path = path;
    td->tile = tile;
    td->chunk = chunk;
    td->branchB = branchB;
    td->r2 = r * r;
    td->r = r;

    context->SetBlockDim(bd);
    context->SetTilingKey(GET_TPL_TILING_KEY(RADIUS_TPL_SCH_MODE_0));
    return ge::GRAPH_SUCCESS;
}

IMPL_OP_OPTILING(Radius)
    .Tiling(RadiusTilingFunc)
    .TilingParse<RadiusCompileInfo>(TilingParseForRadius);

}  // namespace optiling
