#!/bin/bash
# sweep1.sh — 在 910B2 上用 dev1p0（v2335-us4-fma + BD 覆盖 + P0 探针）扫 blockDim。
#   sweep1.sh <m> <K> <n> <D> <r> <dt> <fixture_dir> <reps> <B1> <B2> ...
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/run_9502/inst/dev1p0/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
M=$1; KK=$2; NN=$3; DD=$4; RR=$5; DT=$6; FX=$7; REPS=$8; shift 8
echo "SHAPE m=$M K=$KK n=$NN D=$DD r=$RR dt=$DT fx=$FX reps=$REPS host=$(hostname) $(date +%H:%M:%S)"
for b in "$@"; do
  out=$(BD=$b /workspace/devlab1/bin/devlab1_driver $M $KK $NN $DD $RR $REPS $FX $DT 0 2>&1)
  echo "B=$b $(echo "$out" | grep -E '^RUN')"
  echo "    $(echo "$out" | grep -E '^TIMING')"
  echo "    $(echo "$out" | grep -E '^DBGSUM')"
  echo "    $(echo "$out" | grep -E '^DBGPERM')"
  echo "$out" | grep -E '^MM |^MSG' | head -2
done
echo "SWEEP_DONE $(date +%H:%M:%S)"
