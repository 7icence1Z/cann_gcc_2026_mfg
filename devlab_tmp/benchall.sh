#!/bin/bash
# benchall.sh <tag>  -- full 10-fixture census on 910B2
set +e
R=/workspace/run_9502
TAG=${1:-p1v2644t4}
I=$R/inst/$TAG/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
echo "=== ALL $TAG ==="
run1() {
  U=$1; M=$2; K=$3; N=$4; D=$5; RR=$6; DT=$7
  echo "### $U"
  $R/bin/driver4 $M $K $N $D $RR 15 $R/reports/bench9/$U $DT 0 1 2>&1 | grep -E "^(RUN|TIMING)"
}
run1 c1  75   32 65     3 1     fp32
run1 c2  40   8  4097   2 0.126 fp32
run1 c2b 40   8  4097   2 0.126 fp32
run1 c3  346  64 16385  2 0.126 fp16
run1 c8  40   8  4097   2 0.126 fp16
run1 c4  2048 64 20480  2 0.126 fp32
run1 c6  4096 32 8192   2 0.126 fp32
run1 c5  5120 64 61440  3 0.126 fp16
echo "=== DONE $TAG ==="
