#!/bin/bash
# mc4.sh <tag> -- c4 shape family with m swept (n=20480 fixed)
set +e
TAG=${1:-v2136}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_mc4
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/mc4.$2.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C dt=$DT D=$D K=$KK n=$NN m=$MM r=$RR ign=$IGN =====" >> $LOG
  $PY $R/oracle_gen.py $MM $KK $NN $D $RR $B $DT 1 1 $IGN batch >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 5 $B $DT $IGN >> $LOG 2>&1
}

if [ "$2" = "a" ]; then
one m256  fp32 2 32 20480 256  0.1 1
one m512  fp32 2 32 20480 512  0.1 1
one m1024 fp32 2 32 20480 1024 0.1 1
fi
if [ "$2" = "b" ]; then
one m2048 fp32 2 32 20480 2048 0.1 1
one m4096 fp32 2 32 20480 4096 0.1 1
fi
echo "=== mc4 $2 done ===" >> $LOG
