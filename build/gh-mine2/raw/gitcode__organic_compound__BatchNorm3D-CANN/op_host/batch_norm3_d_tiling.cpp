/*!
 * \file batch_norm3_d_tiling.cpp
 * \brief BatchNorm3D 算子 Tiling 实现
 *
 * 方案（correctness baseline）：
 *   - 只沿 C 切分：每核独占一组通道，一个通道的统计只在一核内完成
 *     （无 workspace、无跨核同步、无原子加）
 *   - 统计算法：中心化两遍（与 numpy golden 同构）——见 docs/implementation_plan.md
 *   - 全程 int64 计算 shape 乘积，规避 int32 溢出
 */

#include "register/op_def_registry.h"
#include "op_common/log/log.h"
#include "op_common/op_host/util/math_util.h"
#include "op_common/op_host/util/platform_util.h"
#include "../op_kernel/batch_norm3_d_tiling_data.h"
#include "../op_kernel/batch_norm3_d_tiling_key.h"

namespace optiling {

using Ops::Base::CeilDiv;

constexpr uint32_t WS_SYS_SIZE = 0U;
constexpr float EPS_DEFAULT = 1e-5f;
// UB 预算（与 kernel 侧 buffer 清单保持一致）：
//   fp32: in 队列 2*4B + out 队列 2*4B + sqBuf 4B + accBuf 4B = 24 B/元素
//   fp16: in 队列 2*2B + out 队列 2*2B + workF32 4B + sqBuf 4B + accBuf 4B = 20 B/元素
//   另留 1KB 给 mathBuf(512B)/框架开销
constexpr int64_t PER_ELEM_UB_FP32 = 24;
constexpr int64_t PER_ELEM_UB_FP16 = 20;
constexpr int64_t UB_MISC_RESERVED = 1024;
constexpr int64_t UB_BUDGET_PERCENT = 70;  // 只用 UB 的 70%，留 30% 余量
constexpr int64_t VECTOR_ELEM_ALIGN = 64;  // 256B/4B，vector 指令单 repeat 元素数

static ge::graphStatus GetPlatformInfo(gert::TilingContext* context, uint64_t& ubSize, int64_t& coreNum)
{
    fe::PlatFormInfos* platformInfoPtr = context->GetPlatformInfo();
    OP_CHECK_NULL_WITH_CONTEXT(context, platformInfoPtr);
    auto ascendcPlatform = platform_ascendc::PlatformAscendC(platformInfoPtr);
    coreNum = ascendcPlatform.GetCoreNumAiv();
    OP_CHECK_IF(coreNum == 0, OP_LOGE(context, "coreNum is 0"), return ge::GRAPH_FAILED);
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ubSize);
    OP_CHECK_IF(ubSize == 0, OP_LOGE(context, "ubSize is 0"), return ge::GRAPH_FAILED);
    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus GetWorkspaceSize(gert::TilingContext* context)
{
    size_t* currentWorkspace = context->GetWorkspaceSizes(1);
    OP_CHECK_NULL_WITH_CONTEXT(context, currentWorkspace);
    currentWorkspace[0] = WS_SYS_SIZE;
    return ge::GRAPH_SUCCESS;
}

// 校验输入 shape 并取出 NCDHW 各维（非法输入返回 GRAPH_FAILED）
static ge::graphStatus ParseAndCheckShapes(gert::TilingContext* context, int64_t& n, int64_t& c, int64_t& d,
                                           int64_t& h, int64_t& w)
{
    const gert::StorageShape* xShape = context->GetInputShape(0);
    const gert::StorageShape* scaleShape = context->GetInputShape(1);
    const gert::StorageShape* offsetShape = context->GetInputShape(2);
    OP_CHECK_NULL_WITH_CONTEXT(context, xShape);
    OP_CHECK_NULL_WITH_CONTEXT(context, scaleShape);
    OP_CHECK_NULL_WITH_CONTEXT(context, offsetShape);

    const gert::Shape& xOrig = xShape->GetOriginShape();
    const gert::Shape& scaleOrig = scaleShape->GetOriginShape();
    const gert::Shape& offsetOrig = offsetShape->GetOriginShape();
    if (xOrig.GetDimNum() != 5) {
        OP_LOGE(context, "x must be 5D NCDHW, got dimNum=%zu", xOrig.GetDimNum());
        return ge::GRAPH_FAILED;
    }
    n = xOrig.GetDim(0);
    c = xOrig.GetDim(1);
    d = xOrig.GetDim(2);
    h = xOrig.GetDim(3);
    w = xOrig.GetDim(4);
    if (n <= 0 || c <= 0 || d <= 0 || h <= 0 || w <= 0) {
        OP_LOGE(context, "empty tensor not supported: shape=[%lld,%lld,%lld,%lld,%lld]",
                static_cast<long long>(n), static_cast<long long>(c), static_cast<long long>(d),
                static_cast<long long>(h), static_cast<long long>(w));
        return ge::GRAPH_FAILED;
    }
    if (scaleOrig.GetDimNum() != 1 || scaleOrig.GetDim(0) != c) {
        OP_LOGE(context, "scale shape must be [C]=[%lld]", static_cast<long long>(c));
        return ge::GRAPH_FAILED;
    }
    if (offsetOrig.GetDimNum() != 1 || offsetOrig.GetDim(0) != c) {
        OP_LOGE(context, "offset shape must be [C]=[%lld]", static_cast<long long>(c));
        return ge::GRAPH_FAILED;
    }
    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus BatchNorm3DTilingFunc(gert::TilingContext* context)
{
    uint64_t ubSize;
    int64_t coreNum;
    OP_CHECK_IF(
        GetPlatformInfo(context, ubSize, coreNum) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "GetPlatformInfo error"),
        return ge::GRAPH_FAILED);

    OP_CHECK_IF(
        GetWorkspaceSize(context) != ge::GRAPH_SUCCESS,
        OP_LOGE(context, "GetWorkspaceSize error"),
        return ge::GRAPH_FAILED);

    BatchNorm3DTilingData* tiling = context->GetTilingData<BatchNorm3DTilingData>();
    OP_CHECK_NULL_WITH_CONTEXT(context, tiling);

    int64_t n, c, d, h, w;
    OP_CHECK_IF(ParseAndCheckShapes(context, n, c, d, h, w) != ge::GRAPH_SUCCESS,
                OP_LOGE(context, "shape check failed"), return ge::GRAPH_FAILED);

    // dtype 白名单：fp16 -> mode 0(half 实例)，fp32 -> mode 1(float 实例)，其余拒绝
    uint64_t tilingKey;
    bool isFp16 = false;
    auto inputDesc = context->GetInputDesc(0);
    OP_CHECK_NULL_WITH_CONTEXT(context, inputDesc);
    if (inputDesc->GetDataType() == ge::DT_FLOAT16) {
        tilingKey = GET_TPL_TILING_KEY(BATCHNORM3D_TPL_SCH_MODE_0);
        isFp16 = true;
    } else if (inputDesc->GetDataType() == ge::DT_FLOAT) {
        tilingKey = GET_TPL_TILING_KEY(BATCHNORM3D_TPL_SCH_MODE_1);
    } else {
        OP_LOGE(context, "unsupported x dtype %d, only float16/float32 supported",
                static_cast<int>(inputDesc->GetDataType()));
        return ge::GRAPH_FAILED;
    }

    // epsilon 属性：OPTIONAL，判空兜底 1e-5；负值非法
    float eps = EPS_DEFAULT;
    const auto* attrs = context->GetAttrs();
    if (attrs != nullptr) {
        const float* epsPtr = attrs->GetAttrPointer<float>(0);
        if (epsPtr != nullptr) {
            eps = *epsPtr;
        }
    }
    if (eps < 0.0f) {
        OP_LOGE(context, "epsilon must be >= 0, got %f", eps);
        return ge::GRAPH_FAILED;
    }

    // 全程 int64 计算 shape 派生量（S 最大可达 4096*1024^3 ~ 4.4e12，int32 会溢出）
    int64_t dhw = d * h * w;
    int64_t nStride = c * dhw;
    int64_t s = n * dhw;

    // 按 C 切核：blockDim = min(AIV 核数, C)，块划分保证每通道恰好被一个核处理
    int64_t blockDim = coreNum < c ? coreNum : c;
    if (blockDim < 1) {
        blockDim = 1;
    }
    int64_t channelsPerCore = CeilDiv(c, blockDim);

    // ubFactor 预算：按 dtype 反算，64 元素对齐，clamp 到 [1, DHW]
    int64_t perElem = isFp16 ? PER_ELEM_UB_FP16 : PER_ELEM_UB_FP32;
    int64_t availBytes = static_cast<int64_t>(ubSize) * UB_BUDGET_PERCENT / 100 - UB_MISC_RESERVED;
    if (availBytes < perElem * VECTOR_ELEM_ALIGN) {
        availBytes = perElem * VECTOR_ELEM_ALIGN;  // 保底：至少容纳 64 元素一块
    }
    int64_t ubFactor = availBytes / perElem;
    ubFactor = (ubFactor / VECTOR_ELEM_ALIGN) * VECTOR_ELEM_ALIGN;
    if (ubFactor < 1) {
        ubFactor = 1;
    }
    if (ubFactor > dhw) {
        ubFactor = dhw;
    }

    tiling->n = n;
    tiling->c = c;
    tiling->d = d;
    tiling->h = h;
    tiling->w = w;
    tiling->dhw = dhw;
    tiling->nStride = nStride;
    tiling->s = s;
    tiling->ubFactor = ubFactor;
    tiling->channelsPerCore = channelsPerCore;
    tiling->blockDim = blockDim;
    tiling->eps = eps;
    tiling->pad = 0.0f;

    context->SetBlockDim(static_cast<uint32_t>(blockDim));
    context->SetTilingKey(tilingKey);
    return ge::GRAPH_SUCCESS;
}

static ge::graphStatus TilingParseForBatchNorm3D([[maybe_unused]] gert::TilingParseContext* context)
{
    return ge::GRAPH_SUCCESS;
}

struct BatchNorm3DCompileInfo {};

IMPL_OP_OPTILING(BatchNorm3D).Tiling(BatchNorm3DTilingFunc).TilingParse<BatchNorm3DCompileInfo>(TilingParseForBatchNorm3D);

} // namespace optiling
