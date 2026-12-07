#!/bin/bash
# bench3.sh <tag> -- repeat c5 / c4d / c6d with reps=15 from cached bench9 fixtures
set +e
R=/workspace/run_9502
TAG=$1
REP=$R/reports/bench9
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$R/inst/$TAG/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
echo "=== TAG $TAG reps=15 ==="
while read -r N M K NN D RR BX BY IG GG DT RP; do
  B=$REP/$N
  echo "### $N"
  timeout 1200 $R/bin/driver3 $M $K $NN $D $RR 15 $B $DT $IG 2>&1 | grep -E '^RUN|^TIMING' | head -2
done <<< "c4d 2048 64 20480 2 2.0 1 1 0 0 fp32 15
c6d 4096 32 8192 2 2.0 1 1 0 0 fp32 15
c5 5120 64 61440 3 0.126 1 1 0 0 fp16 15
c6 4096 32 8192 2 0.126 1 1 0 0 fp32 15
c4 2048 64 20480 2 0.126 1 1 0 0 fp32 15"
echo "=== DONE $TAG ==="
