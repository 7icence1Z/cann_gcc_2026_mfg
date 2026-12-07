// host_corecount — 只读探针：这台机器上 **框架报告的核数** 到底是多少。
//
// 为什么单独写一个 host 程序：`PlatformAscendC` 在 tiling 里用（host 申请=SetBlockDim 的依据），
//   用 `PlatformAscendCManager::GetInstance()` 可以在**不进算子构建**的情况下拿到同一个对象，
//   同一份 libplatform.so，省掉一次完整的 op 编译/安装。
//
// 输出（每行带前缀 CC_ 便于 grep）：
//   CC_ACL                 aclInit/SetDevice 的返回码
//   CC_PLATFORM            PlatformAscendCManager::GetInstance() 是否成功
//   CC_GETCORENUM          GetCoreNum()            —— 框架给（AIC，纯 vector 核时即 AIV 的一半或全部）
//   CC_GETCORENUMAIC       GetCoreNumAic()
//   CC_GETCORENUMAIV       GetCoreNumAiv()         —— **host 侧压核的上限来源**
//   CC_GETCORENUMVECTOR    GetCoreNumVector()
//   CC_GETSOCVERSION       GetSocVersion()
//   CC_DEVATTR_AICORE      aclrtGetDeviceInfo(ACL_DEV_ATTR_AICORE_CORE_NUM)
//   CC_DEVATTR_VECTOR      aclrtGetDeviceInfo(ACL_DEV_ATTR_VECTOR_CORE_NUM)
//   CC_DEVATTR_CUBE        aclrtGetDeviceInfo(ACL_DEV_ATTR_CUBE_CORE_NUM)
//   CC_SOC_ENV             getenv("ASCEND_SOC_VERSION") / 相关环境变量（诊断用）
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include "acl/acl.h"
#include "tiling/platform/platform_ascendc.h"

int main()
{
    const char* soc = getenv("ASCEND_SOC_VERSION");
    const char* soc2 = getenv("ASCEND_AICPU_OPP_PATH");
    printf("CC_SOC_ENV %s  AICPU_PATH=%s\n", soc ? soc : "(unset)", soc2 ? soc2 : "(unset)");

    aclError rc = aclInit(nullptr);
    printf("CC_ACL aclInit=%d\n", (int)rc);
    aclError rc2 = aclrtSetDevice(0);
    printf("CC_ACL aclrtSetDevice=%d\n", (int)rc2);

    aclrtRunMode mode = ACL_HOST;
    aclrtGetRunMode(&mode);
    printf("CC_ACL runmode=%s\n", mode == ACL_HOST ? "ACL_HOST" : "ACL_DEVICE");

    int64_t aicore = -1, vec = -1, cube = -1, l2 = -1;
    aclError e1 = aclrtGetDeviceInfo(0, ACL_DEV_ATTR_AICORE_CORE_NUM, &aicore);
    aclError e2 = aclrtGetDeviceInfo(0, ACL_DEV_ATTR_VECTOR_CORE_NUM, &vec);
    aclError e3 = aclrtGetDeviceInfo(0, ACL_DEV_ATTR_CUBE_CORE_NUM, &cube);
    aclError e4 = aclrtGetDeviceInfo(0, ACL_DEV_ATTR_L2_CACHE_SIZE, &l2);
    printf("CC_DEVATTR_AICORE    %lld  (err=%d)\n", (long long)aicore, (int)e1);
    printf("CC_DEVATTR_VECTOR    %lld  (err=%d)\n", (long long)vec, (int)e2);
    printf("CC_DEVATTR_CUBE      %lld  (err=%d)\n", (long long)cube, (int)e3);
    printf("CC_DEVATTR_L2        %lld  (err=%d)\n", (long long)l2, (int)e4);

    platform_ascendc::PlatformAscendC* p = platform_ascendc::PlatformAscendCManager::GetInstance();
    printf("CC_PLATFORM ptr=%p\n", (void*)p);
    if (p != nullptr) {
        printf("CC_GETCORENUM        %u\n", p->GetCoreNum());
        printf("CC_GETCORENUMAIC     %u\n", p->GetCoreNumAic());
        printf("CC_GETCORENUMAIV     %u\n", p->GetCoreNumAiv());
        printf("CC_GETCORENUMVECTOR  %u\n", p->GetCoreNumVector());
        printf("CC_GETSOCVERSION     %d\n", (int)p->GetSocVersion());
    }
    aclrtResetDevice(0);
    aclFinalize();
    return 0;
}
