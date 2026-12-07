/*!
 * \file batch_norm3_d_infershape.cpp
 * \brief BatchNorm3D 算子形状推导实现
 *
 * 输出：y = x.shape；save_mean = save_variance = {C}
 * 校验：x 必须 5 维 NCDHW、各维 > 0；scale/offset 长度必须等于 C
 */

#include "register/op_impl_registry.h"
#include "exe_graph/runtime/infer_shape_context.h"

using namespace ge;

namespace ops {

static ge::graphStatus InferShapeBatchNorm3D(gert::InferShapeContext* context)
{
    const gert::Shape* xShape = context->GetInputShape(0);
    const gert::Shape* scaleShape = context->GetInputShape(1);
    const gert::Shape* offsetShape = context->GetInputShape(2);
    if (xShape == nullptr || scaleShape == nullptr || offsetShape == nullptr) {
        return ge::GRAPH_FAILED;
    }

    if (xShape->GetDimNum() != 5) {
        return ge::GRAPH_FAILED;
    }
    int64_t c = xShape->GetDim(1);
    for (size_t i = 0; i < xShape->GetDimNum(); i++) {
        if (xShape->GetDim(i) <= 0) {
            return ge::GRAPH_FAILED;  // 不支持空 tensor
        }
    }
    if (scaleShape->GetDimNum() != 1 || scaleShape->GetDim(0) != c) {
        return ge::GRAPH_FAILED;
    }
    if (offsetShape->GetDimNum() != 1 || offsetShape->GetDim(0) != c) {
        return ge::GRAPH_FAILED;
    }

    // y: 与 x 同 shape
    gert::Shape* yShape = context->GetOutputShape(0);
    if (yShape == nullptr) {
        return ge::GRAPH_FAILED;
    }
    *yShape = *xShape;

    // save_mean / save_variance: {C}（即 scale/offset 的 shape，校验后二者均为 [C]）
    for (size_t i = 1; i < 3; i++) {
        gert::Shape* outShape = context->GetOutputShape(i);
        if (outShape == nullptr) {
            return ge::GRAPH_FAILED;
        }
        *outShape = *scaleShape;
    }
    return ge::GRAPH_SUCCESS;
}

IMPL_OP_INFERSHAPE(BatchNorm3D).InferShape(InferShapeBatchNorm3D);

} // namespace ops
