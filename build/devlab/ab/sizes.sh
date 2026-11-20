#!/bin/bash
# 关键一问：B 是不是真的少了一份 kernel 实例？
set +e
R=/workspace/dsh/ab
for T in A B; do
  echo "===== $T install kernel .o ====="
  ls -l $R/install$T/vendors/custom/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null
  echo "----- json/meta -----"
  ls -l $R/install$T/vendors/custom/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.json 2>/dev/null
  echo "----- libcust_opsproto / op_api sizes -----"
  find $R/install$T/vendors/custom -name "*.so" -exec ls -l {} \; 2>/dev/null | awk '{print $5, $9}'
done
echo "===== build 目录里的 ascendc_kernels ====="
for T in A B; do
  echo "----- $T -----"
  find $R/$T/build/op_kernel/ascendc_kernels -type f 2>/dev/null | head -20
  du -sk $R/$T/build/op_kernel/ascendc_kernels 2>/dev/null
done
echo "===== 入口符号数 ====="
for T in A B; do
  N=$(nm -C $R/install$T/vendors/custom/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | grep -c -i "radius")
  echo "$T radius-symbols=$N"
done
echo "===== SIZES DONE ====="
