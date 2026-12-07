#!/bin/bash
set +e
R=/workspace/run_9502
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
# --- create P1 / P2 source trees from the b4 (bn=40) tree ---
rm -rf $R/src_dbgP1 $R/src_dbgP2
cp -r $R/src_v2325_b4 $R/src_dbgP1
cp -r $R/src_v2325_b4 $R/src_dbgP2
# P1: return right after Adds(A, src, 0.0f, n8)
sed -i 's|^    Adds(A, src, 0.0f, n8);$|    Adds(A, src, 0.0f, n8);\n    if (C > 0) { return; }|' $R/src_dbgP1/op_kernel/radius.cpp
# P2: return right before the Gather loop (after the int doubling loop)
sed -i 's|^    for (int32_t s = 1; s <= 4; s <<= 1) {$|    if (C > 0) { return; }\n    for (int32_t s = 1; s <= 4; s <<= 1) {|' $R/src_dbgP2/op_kernel/radius.cpp
grep -n "if (C > 0) { return; }" $R/src_dbgP1/op_kernel/radius.cpp
grep -n "if (C > 0) { return; }" $R/src_dbgP2/op_kernel/radius.cpp
bash $R/build.sh $R/src_dbgP1 dbgP1 > /tmp/bP1.log 2>&1
tail -3 /tmp/bP1.log
bash $R/build.sh $R/src_dbgP2 dbgP2 > /tmp/bP2.log 2>&1
tail -3 /tmp/bP2.log
# --- test both on the smallest CSR shape (m=512) and on c4_j ---
F=$R/reports/dbgB
for T in dbgP1 dbgP2; do
  I=$R/inst/$T/install/vendors/customize
  (
    source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
    source $I/bin/set_env.bash 2>/dev/null
    export ASCEND_CUSTOM_OPP_PATH=$I
    export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
    $R/bin/driver3 512 64 16384 2 0.26 3 $F/s2 fp32 0 > /tmp/$T.s2.log 2>&1
    $R/bin/driver3 16384 64 16384 2 0.26 3 $R/reports/judge_fix/c4_j fp32 0 > /tmp/$T.c4j.log 2>&1
  )
  echo "$T :: s2 $(grep -a -E '^RUN' /tmp/$T.s2.log)"
  echo "$T :: c4j $(grep -a -E '^RUN' /tmp/$T.c4j.log)"
done
