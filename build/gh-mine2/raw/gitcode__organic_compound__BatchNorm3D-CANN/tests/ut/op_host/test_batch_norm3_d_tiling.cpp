#include <iostream>
#include <gtest/gtest.h>
#include "tiling_context_faker.h"
#include "tiling_case_executor.h"
#include "batch_norm3_d_tiling_data.h"

namespace BatchNorm3DUT {
using namespace std;
using namespace ge;
using namespace gert;
static const std::string OP_NAME = "BatchNorm3D";

struct BatchNorm3DTestParam {
    std::string caseName;
    std::initializer_list<int64_t> xShape;
    ge::DataType xDtype;
    ge::Format xFormat;
    std::initializer_list<int64_t> scaleShape;
    ge::DataType scaleDtype;
    ge::Format scaleFormat;
    std::initializer_list<int64_t> offsetShape;
    ge::DataType offsetDtype;
    ge::Format offsetFormat;
    std::initializer_list<int64_t> yShape;
    ge::DataType yDtype;
    ge::Format yFormat;
    std::initializer_list<int64_t> save_meanShape;
    ge::DataType save_meanDtype;
    ge::Format save_meanFormat;
    std::initializer_list<int64_t> save_varianceShape;
    ge::DataType save_varianceDtype;
    ge::Format save_varianceFormat;
    std::string socVersion;
    ge::graphStatus status;
    uint64_t expectTilingKey;
    std::string expectTilingData;
    std::vector<size_t> expectWorkspaces;
    uint64_t maxAIVNum;
    uint64_t ubSize;
    uint64_t tilingDataMaxSize;
    bool withEpsilonAttr;  // false: 不传 epsilon 属性（验证 OPTIONAL 兜底）
    float epsilon;
};

// 期望值基于当前 tiling 实现（faker 环境：AIV=64, UB=262144）：
//   ubFactor(fp32) = min((262144*70/100-1024)/24 对齐64, DHW) = min(7552, DHW)
//   ubFactor(fp16) = min((262144*70/100-1024)/20 对齐64, DHW) = min(9088, DHW)
//   blockDim = min(64, C)；channelsPerCore = ceil(C/blockDim)
//   TilingData 字段序：n c d h w dhw nStride s ubFactor channelsPerCore blockDim epsBits
//   eps=1e-5f 的 int64 位型 = 925353388；eps=1e-7f = 869711765
static BatchNorm3DTestParam testCases[] = {
    // 小规模 fp32（现有模板用例，覆盖方差为 0 的 shape 配置）
    {"batch_norm3_d_fp32_small", {1, 4, 2, 2, 2}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {1, 4, 2, 2, 2}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, "Ascend910B", ge::GRAPH_SUCCESS, 1UL, "1 4 2 2 2 8 32 8 8 1 4 925353388 ", {0}, 64, 262144, 4096, true, 1e-05f},
    // fp16，C=3 < 核数，DHW=15 非 16 倍数（fp16 30B 非 32B 对齐），极小 epsilon
    {"batch_norm3_d_fp16_tiny", {2, 3, 1, 3, 5}, ge::DT_FLOAT16, ge::FORMAT_ND, {3}, ge::DT_FLOAT, ge::FORMAT_ND, {3}, ge::DT_FLOAT, ge::FORMAT_ND, {2, 3, 1, 3, 5}, ge::DT_FLOAT16, ge::FORMAT_ND, {3}, ge::DT_FLOAT, ge::FORMAT_ND, {3}, ge::DT_FLOAT, ge::FORMAT_ND, "Ascend910B", ge::GRAPH_SUCCESS, 0UL, "2 3 1 3 5 15 45 30 15 1 3 869711765 ", {0}, 64, 262144, 4096, true, 1e-07f},
    // 中等规模 fp32
    {"batch_norm3_d_fp32_mid", {2, 32, 8, 8, 8}, ge::DT_FLOAT, ge::FORMAT_ND, {32}, ge::DT_FLOAT, ge::FORMAT_ND, {32}, ge::DT_FLOAT, ge::FORMAT_ND, {2, 32, 8, 8, 8}, ge::DT_FLOAT, ge::FORMAT_ND, {32}, ge::DT_FLOAT, ge::FORMAT_ND, {32}, ge::DT_FLOAT, ge::FORMAT_ND, "Ascend910B", ge::GRAPH_SUCCESS, 1UL, "2 32 8 8 8 512 16384 1024 512 1 32 925353388 ", {0}, 64, 262144, 4096, true, 1e-05f},
    // C=100 > 核数 64：C 不被核数整除，channelsPerCore=2
    {"batch_norm3_d_fp32_c100", {4, 100, 2, 2, 2}, ge::DT_FLOAT, ge::FORMAT_ND, {100}, ge::DT_FLOAT, ge::FORMAT_ND, {100}, ge::DT_FLOAT, ge::FORMAT_ND, {4, 100, 2, 2, 2}, ge::DT_FLOAT, ge::FORMAT_ND, {100}, ge::DT_FLOAT, ge::FORMAT_ND, {100}, ge::DT_FLOAT, ge::FORMAT_ND, "Ascend910B", ge::GRAPH_SUCCESS, 1UL, "4 100 2 2 2 8 800 32 8 2 64 925353388 ", {0}, 64, 262144, 4096, true, 1e-05f},
    // fp16 中等规模
    {"batch_norm3_d_fp16_mid", {2, 32, 8, 8, 8}, ge::DT_FLOAT16, ge::FORMAT_ND, {32}, ge::DT_FLOAT, ge::FORMAT_ND, {32}, ge::DT_FLOAT, ge::FORMAT_ND, {2, 32, 8, 8, 8}, ge::DT_FLOAT16, ge::FORMAT_ND, {32}, ge::DT_FLOAT, ge::FORMAT_ND, {32}, ge::DT_FLOAT, ge::FORMAT_ND, "Ascend910B", ge::GRAPH_SUCCESS, 0UL, "2 32 8 8 8 512 16384 1024 512 1 32 925353388 ", {0}, 64, 262144, 4096, true, 1e-05f},
    // 不传 epsilon 属性：验证 OPTIONAL 兜底 1e-5（期望与 fp32_small 相同）
    {"batch_norm3_d_no_eps_attr", {1, 4, 2, 2, 2}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {1, 4, 2, 2, 2}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, "Ascend910B", ge::GRAPH_SUCCESS, 1UL, "1 4 2 2 2 8 32 8 8 1 4 925353388 ", {0}, 64, 262144, 4096, false, 0.0f},
    // 非法：scale 长度 != C
    {"batch_norm3_d_bad_scale", {1, 4, 2, 2, 2}, ge::DT_FLOAT, ge::FORMAT_ND, {5}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {1, 4, 2, 2, 2}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, "Ascend910B", ge::GRAPH_FAILED, 0UL, "EMPTY_EXPECT_TILING_DATA", {0}, 64, 262144, 4096, true, 1e-05f},
    // 非法：x 不是 5 维
    {"batch_norm3_d_bad_rank", {1, 4, 2, 2}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {1, 4, 2, 2, 2}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, "Ascend910B", ge::GRAPH_FAILED, 0UL, "EMPTY_EXPECT_TILING_DATA", {0}, 64, 262144, 4096, true, 1e-05f},
    // 非法：空 tensor（W=0）
    {"batch_norm3_d_empty", {1, 4, 2, 2, 0}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {1, 4, 2, 2, 2}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, "Ascend910B", ge::GRAPH_FAILED, 0UL, "EMPTY_EXPECT_TILING_DATA", {0}, 64, 262144, 4096, true, 1e-05f},
    // 非法：负 epsilon
    {"batch_norm3_d_neg_eps", {1, 4, 2, 2, 2}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {1, 4, 2, 2, 2}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, {4}, ge::DT_FLOAT, ge::FORMAT_ND, "Ascend910B", ge::GRAPH_FAILED, 0UL, "EMPTY_EXPECT_TILING_DATA", {0}, 64, 262144, 4096, true, -1e-05f},
};

class BatchNorm3DTilingTest : public testing::TestWithParam<BatchNorm3DTestParam> {
protected:
    static void SetUpTestCase() {
        std::cout << "BatchNorm3DTilingTest SetUp." << std::endl;
    }
    static void TearDownTestCase() {
        std::cout << "BatchNorm3DTilingTest TearDown." << std::endl;
    }
};

struct BatchNorm3DCompileInfo {} compileInfo;

static void TestOneParamCase(const BatchNorm3DTestParam &param)
{
    gert::StorageShape xShape = {param.xShape, param.xShape};
    gert::StorageShape scaleShape = {param.scaleShape, param.scaleShape};
    gert::StorageShape offsetShape = {param.offsetShape, param.offsetShape};
    gert::StorageShape yShape = {param.yShape, param.yShape};
    gert::StorageShape save_meanShape = {param.save_meanShape, param.save_meanShape};
    gert::StorageShape save_varianceShape = {param.save_varianceShape, param.save_varianceShape};
    std::vector<gert::TilingContextPara::TensorDescription> inputTensorDesc_(
        {{xShape, param.xDtype, param.xFormat},
        {scaleShape, param.scaleDtype, param.scaleFormat},
        {offsetShape, param.offsetDtype, param.offsetFormat}});
    std::vector<gert::TilingContextPara::TensorDescription> outputTensorDesc_(
        {{yShape, param.yDtype, param.yFormat},
        {save_meanShape, param.save_meanDtype, param.save_meanFormat},
        {save_varianceShape, param.save_varianceDtype, param.save_varianceFormat}});
    std::vector<gert::TilingContextPara::OpAttr> attrs_;
    if (param.withEpsilonAttr) {
        attrs_.push_back(gert::TilingContextPara::OpAttr("epsilon", Ops::Math::AnyValue::CreateFrom<float>(param.epsilon)));
    }
    gert::TilingContextPara tilingContextPara(
        OP_NAME,
        inputTensorDesc_,
        outputTensorDesc_,
        attrs_,
        &compileInfo,
        param.maxAIVNum,
        param.ubSize,
        param.tilingDataMaxSize);
    ExecuteTestCase(tilingContextPara, param.status, param.expectTilingKey,
                    param.expectTilingData, param.expectWorkspaces);
}

TEST_P(BatchNorm3DTilingTest, tiling_test)
{
    const BatchNorm3DTestParam &param = GetParam();
    TestOneParamCase(param);
}

INSTANTIATE_TEST_SUITE_P(
    BatchNorm3DTilingTests,
    BatchNorm3DTilingTest,
    testing::ValuesIn(testCases));

}
