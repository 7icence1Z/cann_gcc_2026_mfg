#!/bin/bash
# diag3.sh <tag> -- is the fault driven by n (per-core point count)?
set +e
TAG=${1:-v2125}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_diag3
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/diag3.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C dt=$DT D=$D K=$KK n=$NN m=$MM r=$RR ign=$IGN =====" >> $LOG
  $PY $R/oracle_gen.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 3 $B $DT $IGN >> $LOG 2>&1
}

one n3072_m64 fp32 2 32 3072 64 0.1 0
one n4096_m64 fp32 2 32 4096 64 0.1 0
one n8192_m64 fp32 2 32 8192 64 0.1 0
one m4096_n256 fp32 2 32 256 4096 0.1 0
echo "=== diag3 done ===" >> $LOG
