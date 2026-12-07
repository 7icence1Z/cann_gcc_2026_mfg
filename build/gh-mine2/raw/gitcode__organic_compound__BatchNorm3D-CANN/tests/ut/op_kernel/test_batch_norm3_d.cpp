/*!
 * \file test_batch_norm3_d.cpp
 * \brief BatchNorm3D 算子 kernel UT 测试
 *
 * 参数化：从 batch_norm3_d_data/cases.txt 读取用例清单（由 gen_data.py 生成），
 * 每个用例读入 x/scale/offset bin，按 tiling 公式手工构造 tilingData，
 * 以 blocks 个 block 运行 kernel，写出 y/save_mean/save_variance 三个 output bin，
 * 供 compare_data.py 与 golden 比对。
 *
 * tilingData 构造与 op_host/batch_norm3_d_tiling.cpp 的公式保持一致
 * （channelsPerCore = ceil(C/blockDim)，ubFactor 来自 cases.txt）。
 */

#include "batch_norm3_d_tiling.h"
#include "../../../op_kernel/batch_norm3_d.cpp"

#include <array>
#include <vector>
#include <iostream>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <sstream>
#include <string>
#include "gtest/gtest.h"
#include "tikicpulib.h"

using namespace std;

// gen_data.py 输出目录（kernel UT 运行目录为 tests/ut/build/op_kernel）
static const std::string kDataDir = "../../op_kernel/batch_norm3_d_data";

struct KernelCase {
    std::string name;
    std::string dtype;   // "float16" | "float32"
    int64_t n, c, d, h, w;
    float eps;
    uint32_t blocks;
    int64_t ubFactor;
};

static bool ReadCases(std::vector<KernelCase>& cases)
{
    std::ifstream ifs(kDataDir + "/cases.txt");
    if (!ifs.is_open()) {
        cout << "[FATAL] cannot open " << kDataDir << "/cases.txt" << endl;
        return false;
    }
    std::string line;
    while (std::getline(ifs, line)) {
        if (line.empty()) {
            continue;
        }
        std::istringstream iss(line);
        KernelCase kc;
        if (!(iss >> kc.name >> kc.dtype >> kc.n >> kc.c >> kc.d >> kc.h >> kc.w >> kc.eps >> kc.blocks >> kc.ubFactor)) {
            cout << "[FATAL] bad manifest line: " << line << endl;
            return false;
        }
        cases.push_back(kc);
    }
    return true;
}

template <typename T>
static void WriteBin(const std::string& path, const T* hostData, size_t elems)
{
    std::ofstream ofs(path, std::ios::binary);
    ofs.write(reinterpret_cast<const char*>(hostData), elems * sizeof(T));
}

static void RunOneCase(const KernelCase& kc)
{
    const bool isFp16 = (kc.dtype == "float16");
    const int64_t total = kc.n * kc.c * kc.d * kc.h * kc.w;
    const int64_t dhw = kc.d * kc.h * kc.w;
    const int64_t s = kc.n * dhw;
    const size_t elemSize = isFp16 ? 2 : 4;
    const size_t xBytes = total * elemSize;
    const size_t yBytes = xBytes;
    const size_t statBytes = kc.c * sizeof(float);

    // ---- 读输入 bin ----
    std::vector<uint8_t> xIn(xBytes);
    std::vector<float> scaleIn(kc.c);
    std::vector<float> offsetIn(kc.c);
    {
        std::ifstream ifs(kDataDir + "/" + kc.name + "_input_x.bin", std::ios::binary);
        ASSERT_TRUE(ifs.is_open()) << "missing input x bin";
        ifs.read(reinterpret_cast<char*>(xIn.data()), xBytes);
        ASSERT_EQ(ifs.gcount(), static_cast<std::streamsize>(xBytes));
    }
    {
        std::ifstream ifs(kDataDir + "/" + kc.name + "_input_scale.bin", std::ios::binary);
        ASSERT_TRUE(ifs.is_open()) << "missing input scale bin";
        ifs.read(reinterpret_cast<char*>(scaleIn.data()), statBytes);
        ASSERT_EQ(ifs.gcount(), static_cast<std::streamsize>(statBytes));
    }
    {
        std::ifstream ifs(kDataDir + "/" + kc.name + "_input_offset.bin", std::ios::binary);
        ASSERT_TRUE(ifs.is_open()) << "missing input offset bin";
        ifs.read(reinterpret_cast<char*>(offsetIn.data()), statBytes);
        ASSERT_EQ(ifs.gcount(), static_cast<std::streamsize>(statBytes));
    }

    // ---- GM 分配 ----
    uint8_t* x = (uint8_t*)AscendC::GmAlloc(xBytes);
    uint8_t* scale = (uint8_t*)AscendC::GmAlloc(statBytes);
    uint8_t* offset = (uint8_t*)AscendC::GmAlloc(statBytes);
    uint8_t* y = (uint8_t*)AscendC::GmAlloc(yBytes);
    uint8_t* saveMean = (uint8_t*)AscendC::GmAlloc(statBytes);
    uint8_t* saveVar = (uint8_t*)AscendC::GmAlloc(statBytes);
    uint8_t* workspace = (uint8_t*)AscendC::GmAlloc(32);
    uint8_t* tiling = (uint8_t*)AscendC::GmAlloc(sizeof(BatchNorm3DTilingData));
    ASSERT_TRUE(x && scale && offset && y && saveMean && saveVar && workspace && tiling);

    memcpy(x, xIn.data(), xBytes);
    memcpy(scale, scaleIn.data(), statBytes);
    memcpy(offset, offsetIn.data(), statBytes);
    memset(y, 0, yBytes);
    memset(saveMean, 0, statBytes);
    memset(saveVar, 0, statBytes);

    // ---- tilingData 构造（与 op_host tiling 公式一致） ----
    BatchNorm3DTilingData* tilingData = reinterpret_cast<BatchNorm3DTilingData*>(tiling);
    tilingData->n = kc.n;
    tilingData->c = kc.c;
    tilingData->d = kc.d;
    tilingData->h = kc.h;
    tilingData->w = kc.w;
    tilingData->dhw = dhw;
    tilingData->nStride = kc.c * dhw;
    tilingData->s = s;
    tilingData->ubFactor = (kc.ubFactor > dhw) ? dhw : (kc.ubFactor < 1 ? 1 : kc.ubFactor);
    tilingData->channelsPerCore = (kc.c + kc.blocks - 1) / kc.blocks;
    tilingData->blockDim = kc.blocks;
    tilingData->eps = kc.eps;
    tilingData->pad = 0.0f;

    const uint32_t tilingKey = isFp16 ? 0 : 1;
    ICPU_SET_TILING_KEY(tilingKey);
    AscendC::SetKernelMode(KernelMode::AIV_MODE);

    if (isFp16) {
        ICPU_RUN_KF((batch_norm3_d<0>), kc.blocks, x, scale, offset, y, saveMean, saveVar, workspace, tiling);
    } else {
        ICPU_RUN_KF((batch_norm3_d<1>), kc.blocks, x, scale, offset, y, saveMean, saveVar, workspace, tiling);
    }

    // ---- 输出 bin（写 CWD，由 run.sh 拷回 data 目录比对） ----
    if (isFp16) {
        WriteBin<uint16_t>(kc.name + "_output_0.bin", reinterpret_cast<const uint16_t*>(y), total);
    } else {
        WriteBin<float>(kc.name + "_output_0.bin", reinterpret_cast<const float*>(y), total);
    }
    WriteBin<float>(kc.name + "_output_1.bin", reinterpret_cast<const float*>(saveMean), kc.c);
    WriteBin<float>(kc.name + "_output_2.bin", reinterpret_cast<const float*>(saveVar), kc.c);

    AscendC::GmFree(x);
    AscendC::GmFree(scale);
    AscendC::GmFree(offset);
    AscendC::GmFree(y);
    AscendC::GmFree(saveMean);
    AscendC::GmFree(saveVar);
    AscendC::GmFree(workspace);
    AscendC::GmFree(tiling);
}

class BatchNorm3DKernelTest : public testing::Test {
protected:
    static void SetUpTestCase()
    {
        cout << "BatchNorm3DKernelTest SetUp" << endl;
    }
    static void TearDownTestCase()
    {
        cout << "BatchNorm3DKernelTest TearDown" << endl;
    }
};

TEST_F(BatchNorm3DKernelTest, test_kernel_run_all_cases)
{
    std::vector<KernelCase> cases;
    ASSERT_TRUE(ReadCases(cases));
    ASSERT_FALSE(cases.empty());
    for (const auto& kc : cases) {
        cout << "[RUN] case=" << kc.name << " dtype=" << kc.dtype
             << " shape=(" << kc.n << "," << kc.c << "," << kc.d << "," << kc.h << "," << kc.w << ")"
             << " blocks=" << kc.blocks << " ubFactor=" << kc.ubFactor << endl;
        RunOneCase(kc);
    }
}
