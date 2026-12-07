#!/bin/bash
# corecount.sh —— 这台机器**到底报几个核**（三条独立证据），外加芯片型号。
#   ① npu-smi info 的芯片型号（910B1/B2 = 48 AIV，B3/B4 = 40 AIV 的口径要靠它判）
#   ② aclrtGetDeviceInfo 的设备属性 ACL_DEV_ATTR_AICORE_CORE_NUM / VECTOR_CORE_NUM（驱动侧）
#   ③ platform_ascendc::PlatformAscendC 的 GetCoreNum / Aic / Aiv / Vector（框架侧 = tiling 里看到的）
# 三者若互相矛盾，就是"API 说 48、硬件 40"的错配，必须自己钳。
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
ASC=$AH/asc

echo "===== ① npu-smi info ====="
npu-smi info 2>&1 | head -40
echo
echo "===== ①b /proc 驱动版本 ====="
cat /usr/local/Ascend/driver/version.info 2>/dev/null | head -10

echo
echo "===== ② / ③ 编译并运行 host_corecount ====="
g++ -O2 -std=c++17 -o $R/host_corecount $R/host_corecount.cpp \
    -I$ASC/include -I$AH/include \
    -L$AH/devlib -lplatform -L$AH/lib64 -lascendcl -ldl -lpthread \
    -Wl,-rpath,$AH/devlib:$AH/lib64 2>&1 | head -30
echo "g++ rc=$?"
if [ -x $R/host_corecount ]; then
  LD_LIBRARY_PATH=$AH/devlib:$AH/lib64:$LD_LIBRARY_PATH $R/host_corecount 2>&1
  echo "host_corecount rc=$?"
else
  echo "host_corecount 没编出来"
fi
