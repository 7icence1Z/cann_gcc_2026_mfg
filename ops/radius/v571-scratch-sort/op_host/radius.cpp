/*!
 * \file radius.cpp
 * \brief v571-scratch-sort 的 host 侧：OpDef / InferShape / TilingFunc
 *
 * 只做接口与参数打包，算法全在 kernel。题面 IO（data/statements.md L261–L279）：
 *   in  : x(N,D) f32/f16, y(M,D) f32/f16, ptr_x(Rx) i64, ptr_y(Ry) i64
 *   out : out(2, M*K) i64  —— 单张量，「查询号行 ++ 点号行」两行连续存放
 *   attr: r(f32,1.0) / max_num_neighbors(i32,32) / ignore_same_index(bool,false)
 */
#include <cstdint>

#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"

#include "../op_kernel/radius_tiling.h"

namespace optiling {

constexpr uint32_t kMaxAiv = 40u;      // 910B3 AIV 核数上限（平台查询更权威，这里只作兜底）
constexpr uint32_t kDefaultK = 32u;

static ge::graphStatus TilingFunc(gert::TilingContext *context)
{
    RadiusTilingData *t = context->GetTilingData<RadiusTilingData>();
    if (t == nullptr) {
        return ge::GRAPH_FAILED;
    }

    // ---- 形状 ----
    auto xShape = context->GetInputShape(0);
    auto yShape = context->GetInputShape(1);
    auto pxShape = context->GetInputShape(2);
    auto pyShape = context->GetInputShape(3);
    if (xShape == nullptr || yShape == nullptr || pxShape == nullptr || pyShape == nullptr) {
        return ge::GRAPH_FAILED;
    }
    const int64_t n = xShape->GetStorageShape().GetDim(0);
    const int64_t d = xShape->GetStorageShape().GetDim(1);
    const int64_t m = yShape->GetStorageShape().GetDim(0);
    const int64_t rx = pxShape->GetStorageShape().GetDim(0);
    const int64_t ry = pyShape->GetStorageShape().GetDim(0);

    // ---- 属性 ----
    float r = 1.0f;
    int64_t k = static_cast<int64_t>(kDefaultK);
    bool ign = false;
    auto attrs = context->GetAttrs();
    if (attrs != nullptr) {
        const float *pr = attrs->GetAttrPointer<float>(0);
        const int64_t *pk = attrs->GetAttrPointer<int64_t>(1);
        const bool *pi = attrs->GetAttrPointer<bool>(2);
        if (pr != nullptr) { r = *pr; }
        if (pk != nullptr) { k = *pk; }
        if (pi != nullptr) { ign = *pi; }
    }
    if (k < 0) { k = 0; }

    // ---- dtype ----
    uint32_t isFp16 = 0u;
    if (context->GetInputDesc(0) != nullptr &&
        context->GetInputDesc(0)->GetDataType() == ge::DT_FLOAT16) {
        isFp16 = 1u;
    }

    const uint32_t bx = (rx > 0) ? static_cast<uint32_t>(rx - 1) : 0u;
    const uint32_t by = (ry > 0) ? static_cast<uint32_t>(ry - 1) : 0u;

    t->n = static_cast<uint32_t>(n > 0 ? n : 0);
    t->m = static_cast<uint32_t>(m > 0 ? m : 0);
    t->d = static_cast<uint32_t>(d > 0 ? d : 0);
    t->k = static_cast<uint32_t>(k);
    t->bx = bx;
    t->by = by;
    t->isFp16 = isFp16;
    t->ignoreSame = ign ? 1u : 0u;
    t->r = r;
    t->r2 = (r > 0.0f) ? (r * r) : 0.0f;

    // ---- 每格特化：核数 / 查询块宽 G / 点块宽 L ----
    // 依据（NOTES.md §3）：G 摊薄解交错的 D 次 Gather；L 只影响「造表一次」与「块内固定开销」的平衡。
    uint32_t cores = kMaxAiv;
    auto platform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    const uint32_t total = platform.GetCoreNumAiv();
    if (total > 0u && total < cores) { cores = total; }

    const uint64_t mm = static_cast<uint64_t>(t->m);
    uint32_t bn = static_cast<uint32_t>(mm < cores ? (mm == 0 ? 1u : mm) : cores);
    if (bn == 0u) { bn = 1u; }
    const uint32_t perCore = static_cast<uint32_t>((mm + bn - 1u) / bn);

    const bool seg = (bx > 1u) || (by > 1u);
    uint32_t g = 1u;
    if (!seg) {
        g = (perCore <= 1u) ? 1u : (perCore <= 4u) ? 4u : (perCore <= 8u) ? 8u : 16u;
    }

    uint32_t l = (perCore <= 2u) ? 128u : (perCore <= 8u) ? 256u : (perCore <= 32u) ? 512u : 1024u;
    const uint32_t nn = t->n;
    uint32_t nUp = (nn + 63u) & ~63u;
    if (nUp < 64u) { nUp = 64u; }
    if (l > nUp) { l = nUp; }
    if (l < 64u) { l = 64u; }

    t->gcap = g;
    t->chunk = l;
    t->rsv0 = 0u;
    t->rsv1 = 0u;

    context->SetBlockDim(bn);
    return ge::GRAPH_SUCCESS;
}

}  // namespace optiling

namespace ge {

static graphStatus InferShape(gert::InferShapeContext *context)
{
    auto yShape = context->GetInputShape(1);
    auto outShape = context->GetOutputShape(0);
    if (yShape == nullptr || outShape == nullptr) {
        return GRAPH_FAILED;
    }
    const int64_t m = yShape->GetStorageShape().GetDim(0);
    int64_t k = static_cast<int64_t>(kDefaultK);
    auto attrs = context->GetAttrs();
    if (attrs != nullptr) {
        const int64_t *pk = attrs->GetAttrPointer<int64_t>(1);
        if (pk != nullptr) { k = *pk; }
    }
    if (k < 0) { k = 0; }
    outShape->SetDimNum(2);
    outShape->SetDim(0, 2);
    outShape->SetDim(1, m * k);
    return GRAPH_SUCCESS;
}

static graphStatus InferDataType(gert::InferDataTypeContext *context)
{
    context->SetOutputDataType(0, ge::DT_INT64);
    return GRAPH_SUCCESS;
}

}  // namespace ge

namespace ops {
class Radius : public OpDef {
public:
    explicit Radius(const char *name) : OpDef(name)
    {
        this->Input("x").ParamType(REQUIRED).DataType({ge::DT_FLOAT, ge::DT_FLOAT16}).Format({ge::FORMAT_ND});
        this->Input("y").ParamType(REQUIRED).DataType({ge::DT_FLOAT, ge::DT_FLOAT16}).Format({ge::FORMAT_ND});
        this->Input("ptr_x").ParamType(REQUIRED).DataType({ge::DT_INT64}).Format({ge::FORMAT_ND});
        this->Input("ptr_y").ParamType(REQUIRED).DataType({ge::DT_INT64}).Format({ge::FORMAT_ND});
        this->Output("out").ParamType(REQUIRED).DataType({ge::DT_INT64}).Format({ge::FORMAT_ND});
        this->Attr("r").AttrType(OPTIONAL).Float(1.0);
        this->Attr("max_num_neighbors").AttrType(OPTIONAL).Int(static_cast<int64_t>(kDefaultK));
        this->Attr("ignore_same_index").AttrType(OPTIONAL).Bool(false);
        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);
        this->AICore().SetTiling(optiling::TilingFunc).AddConfig("ascend910b");
    }
};
OP_ADD(Radius);
}  // namespace ops
