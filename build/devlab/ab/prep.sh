#!/bin/bash
# 编译 coldab 驱动（A/B 各一份），并列出内核产物。
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
R=/workspace/dsh/ab
for T in A B; do
  I=$R/install$T/vendors/custom
  g++ -O2 -std=c++17 -ffp-contract=off $R/coldab.cpp -o $R/coldab_$T \
      -I$AH/include -I$I/op_api/include \
      -L$I/op_api/lib -L$AH/lib64 \
      -lcust_opapi -lnnopbase -lascendcl \
      -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -25
  echo "$T bin=$(stat -c %s $R/coldab_$T 2>/dev/null || echo NONE) B"
done
echo "===== kernel artifacts ====="
for T in A B; do
  echo "----- $T -----"
  find $R/install$T -name "*.o" | head -10
  du -sk $R/install$T/vendors/custom 2>/dev/null
  du -sk $R/$T/build/op_kernel 2>/dev/null
  ls $R/$T/build/op_kernel 2>/dev/null | head -10
done
echo "===== PREP DONE ====="
