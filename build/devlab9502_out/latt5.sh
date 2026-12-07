#!/bin/bash
# latt5.sh <tag> <part> -- K=64 judge-realistic shapes (per lead: c3/c4/c5 all K>=64)
set +e
TAG=${1:-v2136}
PART=${2:-a}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_latt5
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/latt5.$PART.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C dt=$DT D=$D K=$KK n=$NN m=$MM r=$RR ign=$IGN =====" >> $LOG
  $PY $R/oracle_int.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 10 $B $DT $IGN 2>&1 | grep -E "RUN|TIMING|MSG|ORACLE|ws_bytes" >> $LOG
}

if [ "$PART" = "a" ]; then
one c3k64  fp16 2 64 16384 4096 1.0 0
one m8k4096 fp32 2 64 8192 4096 1.0 0
fi
if [ "$PART" = "b" ]; then
one c4k64 fp32 2 64 20480 22272 1.0 1
fi
if [ "$PART" = "c" ]; then
one c5k64 fp16 3 64 61440 5120 1.0 0
fi
echo "=== latt5 $PART done ===" >> $LOG
