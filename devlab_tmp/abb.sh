#!/bin/bash
# abb.sh <tag> <unit> <m> <K> <n> <D> <r> <dt> <reps> [<unit> ...]  -- several fixtures, one env setup
set +e
R=/workspace/run_9502
TAG=$1; shift
I=$R/inst/$TAG/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
while [ $# -ge 8 ]; do
  U=$1; M=$2; K=$3; N=$4; D=$5; RR=$6; DT=$7; RP=$8; shift 8
  echo "### $TAG $U m=$M K=$K n=$N D=$D r=$RR $DT reps=$RP"
  $R/bin/driver4 $M $K $N $D $RR $RP $R/reports/bench9/$U $DT 0 0 2>&1 | grep -E "^(RUN|TIMING|STAT)"
done
