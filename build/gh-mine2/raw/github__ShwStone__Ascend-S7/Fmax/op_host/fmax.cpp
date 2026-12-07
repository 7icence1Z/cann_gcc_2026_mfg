
#include "fmax_tiling.h"
#include "register/op_def_registry.h"
#include "tiling/platform/platform_ascendc.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>

constexpr int64_t BLOCK_SIZE(64);
constexpr int64_t PRESERVED_UB(0);

#define CEIL(x, y)  (((x) + (y) - 1) / (y))
#define FLOOR(x, y) ((x) / (y))
#define RES(x, y)   (((x) - 1) % (y) + 1)

namespace optiling {
static ge::graphStatus TilingFunc(gert::TilingContext *context) {

    FmaxTilingData tiling;

    const gert::Shape input_shape = context->GetInputShape(0)->GetStorageShape();
    const gert::Shape other_shape = context->GetInputShape(1)->GetStorageShape();
    const gert::Shape out_shape   = context->GetOutputShape(0)->GetStorageShape();

    auto    ascendcPlatform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());
    int64_t core_num        = ascendcPlatform.GetCoreNum();
    if (core_num < 3) core_num = 3;

    const ge::DataType data_type      = context->GetInputTensor(0)->GetDataType();
    int64_t            data_type_size = ge::GetSizeByDataType(data_type);

    int input_num = input_shape.GetDimNum();
    int other_num = other_shape.GetDimNum();
    int out_num   = out_shape.GetDimNum();

    uint8_t pre_cast = 0xff;
    int64_t shape[2][MAX_SHAPE], throughput[2][2] = {{1, 1}, {1, 1}};
    int64_t len = 0, cnt[2] = {1, 1};

    for (int i = 0; i < MAX_SHAPE; i++) shape[0][i] = shape[1][i] = 1;
    for (int i = 0; i < MAX_SHAPE; i++) {
        int64_t input_dim = 1, other_dim = 1;
        uint8_t cast = 0;
        if (i < input_num) input_dim = input_shape.GetDim(input_num - i - 1);
        if (i < other_num) other_dim = other_shape.GetDim(other_num - i - 1);
        int64_t out_dim = out_shape.GetDim(other_num - i - 1);

        if (input_dim == out_dim) cast |= 1;
        if (other_dim == out_dim) cast |= 2;

        if (pre_cast != 0xff && cast != pre_cast) {
            shape[0][len] = cnt[0], shape[1][len] = cnt[1];
            for (int j = 0; j < 2; j++) {
                throughput[j][j] *= shape[j][len];
                if (!len) throughput[j][j ^ 1] *= shape[j][len];
                else throughput[j][j ^ 1] *= std::max(shape[j][len], shape[j ^ 1][len]);
            }
            cnt[0] = cnt[1] = 1;
            len++;
        }
        cnt[0] *= input_dim;
        cnt[1] *= other_dim;
        pre_cast = cast;
    }
    shape[0][len] = cnt[0];
    shape[1][len] = cnt[1];
    for (int j = 0; j < 2; j++) {
        throughput[j][j] *= shape[j][len];
        if (!len) throughput[j][j ^ 1] *= shape[j][len];
        else throughput[j][j ^ 1] *= std::max(shape[j][len], shape[j ^ 1][len]);
    }
    cnt[0] = cnt[1] = 1;
    len++;
    std::reverse(shape[0], shape[0] + MAX_SHAPE);
    std::reverse(shape[1], shape[1] + MAX_SHAPE);

    int iter_idx = 0;
    if (throughput[0][0] + throughput[1][0] > throughput[0][1] + throughput[1][1]) iter_idx = 1;

    int64_t vector_length = std::max(shape[0][DIM_LAST], shape[1][DIM_LAST]);
    int64_t vector_count  = 1;
    for (int i = 0; i < DIM_LAST; i++) vector_count *= std::max(shape[0][i], shape[1][i]);

    uint64_t ub_size;
    ascendcPlatform.GetCoreMemSize(platform_ascendc::CoreMemType::UB, ub_size);
    ub_size -= PRESERVED_UB;

    int64_t buffer_num       = (vector_length > 8192 ? 1 : 2);
    int64_t ub_per_length    = std::max(data_type_size, 2l) * 2 * buffer_num;
    int64_t length_per_block = FLOOR(BLOCK_SIZE, data_type_size);
    int64_t ub_per_block     = length_per_block * ub_per_length;

    int64_t block_per_iter    = FLOOR(ub_size, ub_per_block);
    int64_t block_per_vector  = CEIL(vector_length, length_per_block);
    int64_t length_per_iter   = length_per_block * block_per_iter;
    int64_t length_per_vector = length_per_block * block_per_vector;

    int64_t iter_per_vector = CEIL(block_per_vector, block_per_iter);
    int64_t iterations      = vector_count * iter_per_vector;
    int64_t real_residue    = RES(vector_length, length_per_iter);
    int64_t pad_residue     = RES(length_per_vector, length_per_iter);

    tiling.set_iterations(iterations);
    tiling.set_tile_length(length_per_iter);
    tiling.set_iter_per_vector(iter_per_vector);
    tiling.set_real_residue(real_residue);
    tiling.set_pad_residue(pad_residue);
    tiling.set_input_shape(shape[0]);
    tiling.set_other_shape(shape[1]);
    tiling.set_iter_idx(iter_idx);

    context->SetBlockDim(core_num);
    tiling.SaveToBuffer(context->GetRawTilingData()->GetData(),
                        context->GetRawTilingData()->GetCapacity());
    context->GetRawTilingData()->SetDataSize(tiling.GetDataSize());

    return ge::GRAPH_SUCCESS;
}
} // namespace optiling

namespace ge {
static ge::graphStatus InferShape(gert::InferShapeContext *context) {
    const gert::Shape *input_shape = context->GetInputShape(0);
    gert::Shape       *out_shape   = context->GetOutputShape(0);

    *out_shape = *input_shape;
    return GRAPH_SUCCESS;
}
static ge::graphStatus InferDataType(gert::InferDataTypeContext *context) {
    const auto inputDataType = context->GetInputDataType(0);
    context->SetOutputDataType(0, inputDataType);
    return ge::GRAPH_SUCCESS;
}
} // namespace ge

namespace ops {
class Fmax : public OpDef {
  public:
    explicit Fmax(const char *name) : OpDef(name) {
        this->Input("input")
            .ParamType(REQUIRED)
            .DataType({ge::DT_BOOL, ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_BF16, ge::DT_INT32,
                       ge::DT_INT8, ge::DT_INT64, ge::DT_INT16, ge::DT_UINT8})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND,
                     ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND,
                                 ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND,
                                 ge::FORMAT_ND});
        this->Input("other")
            .ParamType(REQUIRED)
            .DataType({ge::DT_BOOL, ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_BF16, ge::DT_INT32,
                       ge::DT_INT8, ge::DT_INT64, ge::DT_INT16, ge::DT_UINT8})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND,
                     ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND,
                                 ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND,
                                 ge::FORMAT_ND});
        this->Output("out")
            .ParamType(REQUIRED)
            .DataType({ge::DT_BOOL, ge::DT_FLOAT, ge::DT_FLOAT16, ge::DT_BF16, ge::DT_INT32,
                       ge::DT_INT8, ge::DT_INT64, ge::DT_INT16, ge::DT_UINT8})
            .Format({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND,
                     ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND})
            .UnknownShapeFormat({ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND,
                                 ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND, ge::FORMAT_ND,
                                 ge::FORMAT_ND});

        this->SetInferShape(ge::InferShape).SetInferDataType(ge::InferDataType);

        this->AICore().SetTiling(optiling::TilingFunc);
        // this->AICore().AddConfig("ascend310b");
        this->AICore().AddConfig("ascend910b");
    }
};

OP_ADD(Fmax);
} // namespace ops

