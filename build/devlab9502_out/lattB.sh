#!/bin/bash
# lattB.sh <tag> <part> -- c6 UbDirect shape probes (n=4096, m=1024, D=2, fp32)
set +e
TAG=${1:-v2136}
PART=${2:-a}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_lattB
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/lattB.$PART.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8; G=${9:-10}
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C dt=$DT D=$D K=$KK n=$NN m=$MM r=$RR ign=$IGN G=$G kw=$((KK&7)) =====" >> $LOG
  $PY $R/oracle_int.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch $G >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 10 $B $DT $IGN 2>&1 | grep -E "RUN|TIMING|MSG" >> $LOG
}

if [ "$PART" = "a" ]; then
one k12r008 fp32 2 12 4096 1024 0.08 0
one k12r015 fp32 2 12 4096 1024 0.15 0
one k12r040 fp32 2 12 4096 1024 0.40 0
fi
if [ "$PART" = "b" ]; then
one k12r010i fp32 2 12 4096 1024 0.10 1
one k13r010 fp32 2 13 4096 1024 0.10 0
one k12r010 fp32 2 12 4096 1024 0.10 0
fi
echo "=== lattB $PART done ===" >> $LOG
