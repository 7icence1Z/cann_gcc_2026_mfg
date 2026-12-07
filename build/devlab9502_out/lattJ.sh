#!/bin/bash
# lattJ.sh <tag|gen> -- r=0.1 (judge-baseline) fixtures for c1/c2/c7/c8, same shapes as run_cells.sh
set +e
R=/workspace/run_9502
REP=$R/reports/lattJ
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
mkdir -p $REP/bins
gen() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; BX=$7; BY=$8
  B=$REP/bins/$C; rm -rf $B; mkdir -p $B
  $PY $R/oracle_int.py $MM $KK $NN $D 0.1 $B $DT $BX $BY 0 batch | sed "s/^/[$C] /"
}
runone() {
  TAG=$1; V=$R/inst/$TAG; I=$V/install/vendors/customize
  source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
  source $I/bin/set_env.bash 2>/dev/null
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  echo "--- $TAG ---"
  $R/bin/driver3 75  32 1024 3 0.1 10 $REP/bins/c1r01 fp32 0 2>&1 | grep -E "^RUN"
  $R/bin/driver3 75  32 1024 3 0.1 10 $REP/bins/c7r01 fp16 0 2>&1 | grep -E "^RUN"
  $R/bin/driver3 160 32 1024 2 0.1 10 $REP/bins/c2r01 fp32 0 2>&1 | grep -E "^RUN"
  $R/bin/driver3 160 32 1024 2 0.1 10 $REP/bins/c8r01 fp16 0 2>&1 | grep -E "^RUN"
}
if [ "$1" = "gen" ]; then
  gen c1r01 fp32 3 32 1024 75  1 1
  gen c7r01 fp16 3 32 1024 75  1 1
  gen c2r01 fp32 2 32 1024 160 4 4
  gen c8r01 fp16 2 32 1024 160 1 4
  echo "=== gen done ==="
  exit 0
fi
runone $1
