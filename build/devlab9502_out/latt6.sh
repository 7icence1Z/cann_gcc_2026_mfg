#!/bin/bash
# latt6.sh <tag> <part> -- c6 kW probe (lead's v2151 preflight shapes)
set +e
TAG=${1:-v2151}
PART=${2:-a}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_latt6
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/latt6.$PART.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8; G=${9:-10}
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C dt=$DT D=$D K=$KK n=$NN m=$MM r=$RR ign=$IGN G=$G =====" >> $LOG
  $PY $R/oracle_int.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch $G >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 5 $B $DT $IGN 2>&1 | grep -E "RUN|TIMING|MSG|ws_bytes|shape" >> $LOG
}

if [ "$PART" = "a" ]; then
one c6k3 fp32 2 3 4096 21846 0.1 0
fi
if [ "$PART" = "b" ]; then
one c6k5 fp32 2 5 8192 21846 0.1 0
fi
if [ "$PART" = "c" ]; then
one c6k3w fp32 2 3 4096 21846 0.1 0 100
fi
if [ "$PART" = "d" ]; then
one c6k3r1 fp32 2 3 4096 21846 1.0 0 10
fi
if [ "$PART" = "e" ]; then
one c6k9 fp32 2 9 4096 21846 0.1 0 10
one c6k15 fp32 2 15 8192 21846 0.1 0 10
fi
echo "=== latt6 $PART done ===" >> $LOG
