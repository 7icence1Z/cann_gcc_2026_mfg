#!/bin/bash
# lattG.sh <tag> <part> -- v2153 fixed: three-density precision at n=2048 (k=12/13) + k=24 control
set +e
TAG=${1:-v2153}
PART=${2:-a}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_lattG
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/lattG.$PART.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8; G=${9:-30}; S=${10:-0.1}
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C K=$KK n=$NN m=$MM r=$RR G=$G s=$S =====" >> $LOG
  $PY $R/oracle_s.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch $G $S >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 10 $B $DT $IGN 2>&1 | grep -E "RUN|TIMING|MM i=0 " >> $LOG
}

if [ "$PART" = "a" ]; then
one k12r003  fp32 2 12 2048 512 0.03 0
one k12r015  fp32 2 12 2048 512 0.15 0
one k12r050  fp32 2 12 2048 512 0.50 0
fi
if [ "$PART" = "b" ]; then
one k13r003  fp32 2 13 2048 512 0.03 0
one k13r015  fp32 2 13 2048 512 0.15 0
one k13r050  fp32 2 13 2048 512 0.50 0
fi
if [ "$PART" = "c" ]; then
one k24n4m1k fp32 2 24 4096 1024 0.1 0 10 1.0
fi
echo "=== lattG $PART done ===" >> $LOG
