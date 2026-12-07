#!/bin/bash
# dbg.sh <tag> <unit> <m> <k> <n> <d> <r> <dt>
set +e
R=/workspace/run_9502
TAG=$1; U=$2; M=$3; K=$4; NN=$5; D=$6; RR=$7; DT=$8
I=$R/inst/$TAG/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
$R/bin/driver4 $M $K $NN $D $RR 1 $R/reports/bench9/$U $DT 0 1 2>&1 | grep -E "^(ROW|STAT|RUN|TIMING|GEO)"
