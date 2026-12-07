#include <iostream>
#include <gtest/gtest.h>
#include "infershape_context_faker.h"
#include "infershape_case_executor.h"

namespace BatchNorm3DUT {
using namespace std;
using namespace ge;
using namespace gert;
static const std::string OP_NAME = "BatchNorm3D";

struct BatchNorm3DInferShapeTestParam {
    std::string caseName;
    std::initializer_list<int64_t> xShape;
    ge::DataType xDtype;
    std::initializer_list<int64_t> scaleShape;
    std::initializer_list<int64_t> offsetShape;
    ge::graphStatus expectResult;
    std::vector<std::vector<int64_t>> expectOutputShapes;
};

static BatchNorm3DInferShapeTestParam testCases[] = {
    // 正常：y=x.shape，save_mean/save_variance={C}
    {"infershape_ok", {2, 32, 8, 8, 8}, ge::DT_FLOAT, {32}, {32}, ge::GRAPH_SUCCESS,
     {{2, 32, 8, 8, 8}, {32}, {32}}},
    // fp16 输入
    {"infershape_ok_fp16", {1, 4, 2, 2, 2}, ge::DT_FLOAT16, {4}, {4}, ge::GRAPH_SUCCESS,
     {{1, 4, 2, 2, 2}, {4}, {4}}},
    // C=1 边界
    {"infershape_c1", {3, 1, 5, 5, 5}, ge::DT_FLOAT, {1}, {1}, ge::GRAPH_SUCCESS,
     {{3, 1, 5, 5, 5}, {1}, {1}}},
    // 非法：rank != 5
    {"infershape_bad_rank", {1, 4, 2, 2}, ge::DT_FLOAT, {4}, {4}, ge::GRAPH_FAILED, {}},
    // 非法：空 tensor
    {"infershape_empty", {1, 4, 2, 0, 2}, ge::DT_FLOAT, {4}, {4}, ge::GRAPH_FAILED, {}},
    // 非法：scale 长度 != C
    {"infershape_bad_scale", {1, 4, 2, 2, 2}, ge::DT_FLOAT, {5}, {4}, ge::GRAPH_FAILED, {}},
    // 非法：offset 长度 != C
    {"infershape_bad_offset", {1, 4, 2, 2, 2}, ge::DT_FLOAT, {4}, {8}, ge::GRAPH_FAILED, {}},
};

class BatchNorm3DInferShapeTest : public testing::TestWithParam<BatchNorm3DInferShapeTestParam> {
protected:
    static void SetUpTestCase() {
        std::cout << "BatchNorm3DInferShapeTest SetUp." << std::endl;
    }
    static void TearDownTestCase() {
        std::cout << "BatchNorm3DInferShapeTest TearDown." << std::endl;
    }
};

static void TestOneParamCase(const BatchNorm3DInferShapeTestParam &param)
{
    gert::StorageShape xShape = {param.xShape, param.xShape};
    gert::StorageShape scaleShape = {param.scaleShape, param.scaleShape};
    gert::StorageShape offsetShape = {param.offsetShape, param.offsetShape};
    std::vector<gert::InfershapeContextPara::TensorDescription> inputTensorDesc(
        {{xShape, param.xDtype, ge::FORMAT_ND},
         {scaleShape, ge::DT_FLOAT, ge::FORMAT_ND},
         {offsetShape, ge::DT_FLOAT, ge::FORMAT_ND}});
    // 输出 desc 只提供 dtype/format，shape 由算子推导（faker 侧 NodeOutputTd 只用 dtype/format）
    std::vector<gert::InfershapeContextPara::TensorDescription> outputTensorDesc(
        {{gert::StorageShape({}, {}), param.xDtype, ge::FORMAT_ND},
         {gert::StorageShape({}, {}), ge::DT_FLOAT, ge::FORMAT_ND},
         {gert::StorageShape({}, {}), ge::DT_FLOAT, ge::FORMAT_ND}});
    std::vector<gert::InfershapeContextPara::OpAttr> attrs;
    gert::InfershapeContextPara infershapeContextPara(OP_NAME, inputTensorDesc, outputTensorDesc, attrs);
    ExecuteTestCase(infershapeContextPara, param.expectResult, param.expectOutputShapes);
}

TEST_P(BatchNorm3DInferShapeTest, infershape_test)
{
    const BatchNorm3DInferShapeTestParam &param = GetParam();
    TestOneParamCase(param);
}

INSTANTIATE_TEST_SUITE_P(
    BatchNorm3DInferShapeTests,
    BatchNorm3DInferShapeTest,
    testing::ValuesIn(testCases));

}
