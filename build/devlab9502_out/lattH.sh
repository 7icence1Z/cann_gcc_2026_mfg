#!/bin/bash
# lattH.sh <tag> <part> -- v2154 us4-turbo: mu-s four cells precision (+ k%8!=0 variants)
set +e
TAG=${1:-v2154}
PART=${2:-a}
R=/workspace/run_9502
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
PY=/usr/local/python3.12.16/bin/python3
REP=$R/reports/${TAG}_lattH
mkdir -p $REP/bins
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
LOG=$REP/lattH.$PART.log
: > $LOG

one() {
  C=$1; DT=$2; D=$3; KK=$4; NN=$5; MM=$6; RR=$7; IGN=$8; BX=${9:-1}; BY=${10:-1}
  B=$REP/bins/$C
  rm -rf $B; mkdir -p $B
  echo "===== $C dt=$DT D=$D K=$KK(k%8=$((KK%8))) n=$NN m=$MM r=$RR ign=$IGN bx=$BX by=$BY =====" >> $LOG
  $PY $R/oracle_int.py $MM $KK $NN $D $RR $B $DT $BX $BY $IGN batch >> $LOG 2>&1
  $R/bin/driver3 $MM $KK $NN $D $RR 10 $B $DT $IGN 2>&1 | grep -E "RUN|TIMING" >> $LOG
}

if [ "$PART" = "a" ]; then
one c1 fp32 3 32 1024  75    1.0 0
one c7 fp16 3 32 1024  75    1.0 0
one c8 fp16 2 32 1024  160   1.0 0 1 4
one c2 fp32 2 32 1024  160   1.0 0 4 4
fi
if [ "$PART" = "b" ]; then
one c1k9  fp32 3 9  1024 75   1.0 0
one c2k12 fp32 2 12 1024 160  1.0 0 4 4
one c8k9  fp16 2 9  1024 160  1.0 0 1 4
one c1i   fp32 2 32 1024 75   1.0 1
fi
echo "=== lattH $PART done ===" >> $LOG
