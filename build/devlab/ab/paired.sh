#!/bin/bash
# 配对：3 轮 × (A,B) × (fp32,fp16)，每臂一个全新进程。
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
R=/workspace/dsh/ab
for RD in 1 2 3; do
  for F in 0 1; do
    for T in A B; do
      I=$R/install$T/vendors/custom
      O=$(LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \
          ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \
            timeout 300 $R/coldab_$T $T onekey $F 75 32 1024 30 2>&1)
      echo "RD=$RD $O" | grep -E "RESULT|FAIL" | sed "s/^/RD=$RD /"
    done
  done
done
echo "===== PAIRED DONE ====="
