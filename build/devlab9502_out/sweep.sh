#!/bin/bash
# sweep.sh <tag> <reps> <part:1|2>  -- proxy kills requests after ~120 s, so split
set +e
TAG=${1:-v2125}
REPS=${2:-5}
PART=${3:-1}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_sweep
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/sweep$PART.log
rm -f $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C dt=$DT D=$D K=$KK n=$NN m=$MM r=$RR ign=$IGN =====" >> $LOG
  $PY $R/oracle_gen.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR $REPS $B $DT $IGN >> $LOG 2>&1
}

if [ "$PART" = "1" ]; then
one s1k  fp32 2 32 1024  1024  0.1 1
one s2k  fp32 2 32 2048  2048  0.1 1
one s4k  fp32 2 32 4096  4096  0.1 1
one c3sm fp16 2 64 4096  1024  0.1 0
one c6sm fp32 2 2  4096  4096  0.1 0
fi
if [ "$PART" = "2" ]; then
one s8k  fp32 2 32 8192  8192  0.1 1
one nx20k_m2k fp32 2 32 20480 2048 0.1 1
one n2k_m20k fp32 2 32 2048  20480 0.1 1
one c4exact fp32 2 32 20480 22272 0.1 1
fi
echo "=== sweep part $PART done ===" >> $LOG
