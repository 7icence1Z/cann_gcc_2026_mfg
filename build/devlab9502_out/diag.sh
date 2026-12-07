#!/bin/bash
# diag.sh <tag> -- tiny dense cases + platform facts
set +e
TAG=${1:-v2125}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_diag
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/diag.log
: > $LOG

echo "--- platform ini ---" >> $LOG
grep -iE 'core|ub_size|vector' $AH/data/platform_config/Ascend910B3.ini >> $LOG 2>&1
echo "--- npu-smi ---" >> $LOG
npu-smi info -t board -i 7 >> $LOG 2>&1

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C dt=$DT D=$D K=$KK n=$NN m=$MM r=$RR ign=$IGN =====" >> $LOG
  $PY $R/oracle_gen.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 5 $B $DT $IGN >> $LOG 2>&1
}

one d1 fp32 2 32 64   64  1.0  0
one d2 fp32 2 32 256  256 0.1  0
one d3 fp32 2 32 64   64  1.0  1
echo "=== diag done ===" >> $LOG
