#!/bin/bash
set +e
R=/workspace/run_9502
run1() {
  TAG=$1; U=$2; M=$3; K=$4; NN=$5; D=$6; RR=$7; DT=$8
  I=$R/inst/$TAG/install/vendors/customize
  source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
  source $I/bin/set_env.bash 2>/dev/null
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH
  echo "### $TAG $U"
  $R/bin/driver4 $M $K $NN $D $RR 15 $R/reports/bench9/$U $DT 0 0
}
for TG in p1v2646f16 p1v2647prep p1v2647nr; do
  run1 $TG c6 4096 32 8192 2 0.126 fp32
  run1 $TG c4 2048 64 20480 2 0.126 fp32
  run1 $TG c3 346 64 16385 2 0.126 fp16
done
run1 p1v2646f16 c5 5120 64 61440 3 0.126 fp16
echo "=== PROBES DONE"
