/*!
 * \file test_aclnn_batch_norm3_d_verify.cpp
 * \brief BatchNorm3D 上板数值验证：读 gen_data.py 生成的输入 bin，逐用例执行
 *        aclnnBatchNorm3D，输出写 {name}_output_{0,1,2}.bin 到 outDir，
 *        由 compare_data.py --output-dir 完成与 golden 的比对。
 *
 * 用法: ./test_aclnn_batch_norm3_d_verify <dataDir> <outDir>
 * dataDir 需含 cases.txt 与 {name}_input_{x,scale,offset}.bin
 */

#include <iostream>
#include <fstream>
#include <sstream>
#include <vector>
#include <cstring>
#include <cstdint>
#include <filesystem>
#include "acl/acl.h"
#include "aclnn_batch_norm3_d.h"

namespace fs = std::filesystem;

#define CHECK_RET(cond, msg)          \
    do {                              \
        if (!(cond)) {                \
            std::cout << msg << std::endl; \
            return -1;                \
        }                             \
    } while (0)

struct CaseInfo {
    std::string name;
    std::string dtype;  // float16 | float32
    int64_t n, c, d, h, w;
    float eps;
};

static bool ReadCases(const std::string& dataDir, std::vector<CaseInfo>& cases)
{
    std::ifstream ifs(dataDir + "/cases.txt");
    if (!ifs.is_open()) {
        return false;
    }
    std::string line;
    while (std::getline(ifs, line)) {
        if (line.empty()) {
            continue;
        }
        std::istringstream iss(line);
        CaseInfo ci;
        uint32_t blocks;
        int64_t ubFactor;
        if (!(iss >> ci.name >> ci.dtype >> ci.n >> ci.c >> ci.d >> ci.h >> ci.w >> ci.eps >> blocks >> ubFactor)) {
            return false;
        }
        cases.push_back(ci);
    }
    return true;
}

static std::vector<uint8_t> ReadBin(const std::string& path, size_t size)
{
    std::vector<uint8_t> buf(size);
    std::ifstream ifs(path, std::ios::binary);
    if (!ifs.is_open()) {
        std::cout << "[FATAL] cannot open " << path << std::endl;
        return {};
    }
    ifs.read(reinterpret_cast<char*>(buf.data()), size);
    if (ifs.gcount() != static_cast<std::streamsize>(size)) {
        std::cout << "[FATAL] short read " << path << std::endl;
        return {};
    }
    return buf;
}

static void WriteBin(const std::string& path, const void* data, size_t bytes)
{
    std::ofstream ofs(path, std::ios::binary);
    ofs.write(reinterpret_cast<const char*>(data), bytes);
}

static int CreateTensor(const std::vector<uint8_t>& hostData, const std::vector<int64_t>& shape,
                        aclDataType dataType, void** deviceAddr, aclTensor** tensor)
{
    int64_t elemCount = 1;
    for (auto s : shape) {
        elemCount *= s;
    }
    size_t size = hostData.size();
    auto ret = aclrtMalloc(deviceAddr, size, ACL_MEM_MALLOC_HUGE_FIRST);
    CHECK_RET(ret == ACL_SUCCESS, "[ERROR] aclrtMalloc failed");
    ret = aclrtMemcpy(*deviceAddr, size, hostData.data(), size, ACL_MEMCPY_HOST_TO_DEVICE);
    CHECK_RET(ret == ACL_SUCCESS, "[ERROR] aclrtMemcpy failed");

    std::vector<int64_t> strides(shape.size(), 1);
    for (int64_t i = shape.size() - 2; i >= 0; i--) {
        strides[i] = shape[i + 1] * strides[i + 1];
    }
    *tensor = aclCreateTensor(shape.data(), shape.size(), dataType, strides.data(), 0,
                              aclFormat::ACL_FORMAT_ND, shape.data(), shape.size(), *deviceAddr);
    CHECK_RET(*tensor != nullptr, "[ERROR] aclCreateTensor failed");
    return 0;
}

int main(int argc, char** argv)
{
    if (argc < 3) {
        std::cout << "Usage: " << argv[0] << " <dataDir> <outDir>" << std::endl;
        return -1;
    }
    const std::string dataDir = argv[1];
    const std::string outDir = argv[2];
    fs::create_directories(outDir);

    int32_t deviceId = 0;
    aclrtStream stream;
    auto ret = aclInit(nullptr);
    CHECK_RET(ret == ACL_SUCCESS, "[ERROR] aclInit failed");
    ret = aclrtSetDevice(deviceId);
    CHECK_RET(ret == ACL_SUCCESS, "[ERROR] aclrtSetDevice failed");
    ret = aclrtCreateStream(&stream);
    CHECK_RET(ret == ACL_SUCCESS, "[ERROR] aclrtCreateStream failed");

    std::vector<CaseInfo> cases;
    CHECK_RET(ReadCases(dataDir, cases), "[FATAL] read cases.txt failed");

    int failCount = 0;
    for (const auto& ci : cases) {
        const bool isFp16 = (ci.dtype == "float16");
        const int64_t dhw = ci.d * ci.h * ci.w;
        const int64_t total = ci.n * ci.c * dhw;
        const size_t elemSize = isFp16 ? 2 : 4;
        std::vector<int64_t> xShape = {ci.n, ci.c, ci.d, ci.h, ci.w};
        std::vector<int64_t> cShape = {ci.c};
        const aclDataType xDtype = isFp16 ? aclDataType::ACL_FLOAT16 : aclDataType::ACL_FLOAT;

        // 输入
        auto xData = ReadBin(dataDir + "/" + ci.name + "_input_x.bin", total * elemSize);
        auto scaleData = ReadBin(dataDir + "/" + ci.name + "_input_scale.bin", ci.c * 4);
        auto offsetData = ReadBin(dataDir + "/" + ci.name + "_input_offset.bin", ci.c * 4);
        CHECK_RET(!xData.empty() && !scaleData.empty() && !offsetData.empty(), "[FATAL] read input failed");

        void *xDev = nullptr, *scaleDev = nullptr, *offsetDev = nullptr;
        void *yDev = nullptr, *meanDev = nullptr, *varDev = nullptr;
        aclTensor *x = nullptr, *scale = nullptr, *offset = nullptr;
        aclTensor *y = nullptr, *saveMean = nullptr, *saveVar = nullptr;

        ret = CreateTensor(xData, xShape, xDtype, &xDev, &x);
        CHECK_RET(ret == 0, "[ERROR] create x failed");
        ret = CreateTensor(scaleData, cShape, aclDataType::ACL_FLOAT, &scaleDev, &scale);
        CHECK_RET(ret == 0, "[ERROR] create scale failed");
        ret = CreateTensor(offsetData, cShape, aclDataType::ACL_FLOAT, &offsetDev, &offset);
        CHECK_RET(ret == 0, "[ERROR] create offset failed");
        ret = CreateTensor(std::vector<uint8_t>(total * elemSize, 0), xShape, xDtype, &yDev, &y);
        CHECK_RET(ret == 0, "[ERROR] create y failed");
        ret = CreateTensor(std::vector<uint8_t>(ci.c * 4, 0), cShape, aclDataType::ACL_FLOAT, &meanDev, &saveMean);
        CHECK_RET(ret == 0, "[ERROR] create save_mean failed");
        ret = CreateTensor(std::vector<uint8_t>(ci.c * 4, 0), cShape, aclDataType::ACL_FLOAT, &varDev, &saveVar);
        CHECK_RET(ret == 0, "[ERROR] create save_variance failed");

        uint64_t workspaceSize = 0;
        aclOpExecutor* executor = nullptr;
        ret = aclnnBatchNorm3DGetWorkspaceSize(x, scale, offset, ci.eps, y, saveMean, saveVar,
                                               &workspaceSize, &executor);
        CHECK_RET(ret == 0, "[ERROR] GetWorkspaceSize failed");
        void* workspaceAddr = nullptr;
        if (workspaceSize > 0) {
            ret = aclrtMalloc(&workspaceAddr, workspaceSize, ACL_MEM_MALLOC_HUGE_FIRST);
            CHECK_RET(ret == ACL_SUCCESS, "[ERROR] workspace malloc failed");
        }
        ret = aclnnBatchNorm3D(workspaceAddr, workspaceSize, executor, stream);
        CHECK_RET(ret == 0, "[ERROR] aclnnBatchNorm3D failed");
        ret = aclrtSynchronizeStream(stream);
        CHECK_RET(ret == ACL_SUCCESS, "[ERROR] sync failed");

        // 读回并写输出 bin
        std::vector<uint8_t> yOut(total * elemSize);
        std::vector<uint8_t> meanOut(ci.c * 4);
        std::vector<uint8_t> varOut(ci.c * 4);
        ret = aclrtMemcpy(yOut.data(), yOut.size(), yDev, yOut.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        CHECK_RET(ret == ACL_SUCCESS, "[ERROR] read y failed");
        ret = aclrtMemcpy(meanOut.data(), meanOut.size(), meanDev, meanOut.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        CHECK_RET(ret == ACL_SUCCESS, "[ERROR] read save_mean failed");
        ret = aclrtMemcpy(varOut.data(), varOut.size(), varDev, varOut.size(), ACL_MEMCPY_DEVICE_TO_HOST);
        CHECK_RET(ret == ACL_SUCCESS, "[ERROR] read save_variance failed");

        WriteBin(outDir + "/" + ci.name + "_output_0.bin", yOut.data(), yOut.size());
        WriteBin(outDir + "/" + ci.name + "_output_1.bin", meanOut.data(), meanOut.size());
        WriteBin(outDir + "/" + ci.name + "_output_2.bin", varOut.data(), varOut.size());
        std::cout << "[OK] " << ci.name << " (dtype=" << ci.dtype << ")" << std::endl;

        aclDestroyTensor(x); aclrtFree(xDev);
        aclDestroyTensor(scale); aclrtFree(scaleDev);
        aclDestroyTensor(offset); aclrtFree(offsetDev);
        aclDestroyTensor(y); aclrtFree(yDev);
        aclDestroyTensor(saveMean); aclrtFree(meanDev);
        aclDestroyTensor(saveVar); aclrtFree(varDev);
        if (workspaceSize > 0) {
            aclrtFree(workspaceAddr);
        }
    }

    aclrtDestroyStream(stream);
    aclrtResetDevice(deviceId);
    aclFinalize();
    std::cout << "verify done: " << cases.size() << " cases" << std::endl;
    return failCount == 0 ? 0 : -1;
}
