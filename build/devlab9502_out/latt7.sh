#!/bin/bash
# latt7.sh <tag> <part> -- isolate m vs K in the c6 (kW) envelope
set +e
TAG=${1:-v2136}
PART=${2:-a}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_latt7
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/latt7.$PART.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C dt=$DT D=$D K=$KK n=$NN m=$MM r=$RR =====" >> $LOG
  $PY $R/oracle_int.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch 10 >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 5 $B $DT $IGN 2>&1 | grep -E "RUN|TIMING|MSG|ws_bytes" >> $LOG
}

if [ "$PART" = "a" ]; then
one k32m21k fp32 2 32 4096 21846 0.1 0
one k32m2k  fp32 2 32 4096 2048  0.1 0
fi
if [ "$PART" = "b" ]; then
one k16m2k  fp32 2 16 4096 2048  0.1 0
one k9m2k   fp32 2 9  4096 2048  0.1 0
fi
echo "=== latt7 $PART done ===" >> $LOG
