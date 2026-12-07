#!/bin/bash
# lattF.sh <tag> -- nail the k%8!=0 capacity boundary (sparse fixture, hits visible)
set +e
TAG=${1:-v2136}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_lattF
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/lattF.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8; G=${9:-100}
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C K=$KK (k%8=$((KK%8))) n=$NN m=$MM rows/core=$(( (MM+39)/40 )) r=$RR G=$G =====" >> $LOG
  $PY $R/oracle_int.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch $G >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 5 $B $DT $IGN 2>&1 | grep -E "RUN|TIMING" >> $LOG
}

one k12n4m512 fp32 2 12 4096 512 0.15 0 100
one k12n4m768 fp32 2 12 4096 768 0.15 0 100
one k13n2m512 fp32 2 13 2048 512 0.15 0 100
one k13n4m512 fp32 2 13 4096 512 0.15 0 100
echo "=== lattF done ===" >> $LOG
