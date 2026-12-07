#!/bin/bash
# lattE.sh <tag> -- is it "GatherMask path dead" or "all-true mask degenerate"? sparse fixture test
set +e
TAG=${1:-v2136}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_lattE
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/lattE.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8; G=${9:-100}
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C K=$KK m=$MM n=$NN r=$RR G=$G =====" >> $LOG
  $PY $R/oracle_int.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch $G >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 5 $B $DT $IGN 2>&1 | grep -E "RUN|TIMING|MM i=0 |MM i=1 " >> $LOG
}

one k12sparse fp32 2 12 4096 1024 0.15 0 100
one k24sparse fp32 2 24 4096 1024 0.15 0 100
one k12half   fp32 2 12 2048 512  0.15 0 100
echo "=== lattE done ===" >> $LOG
