#!/bin/bash
# 派发冒烟：A/B × fp32/fp16，各一个全新进程（首次调用即计时）。
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
R=/workspace/dsh/ab
for T in A B; do
  I=$R/install$T/vendors/custom
  for F in 0 1; do
    echo "##### $T fp16=$F #####"
    LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
    ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
      timeout 300 $R/coldab_$T $T onekey $F 75 32 1024 40
    echo "rc=$?"
  done
done
echo "===== SMOKE DONE ====="
