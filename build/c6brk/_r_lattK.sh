#!/bin/bash
# lattK.sh <tag|gen> <cell> -- c4/c5-class baselines on 910B3
set +e
R=/workspace/run_9502
REP=$R/reports/lattK
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
mkdir -p $REP/bins
CELL=$2
if [ "$CELL" = "c4lite" ]; then DT=fp32; D=2; KK=64; NN=4096;  MM=1024; fi
if [ "$CELL" = "c4b" ];    then DT=fp32; D=2; KK=64; NN=8192;  MM=1024; fi
if [ "$CELL" = "c4c" ];    then DT=fp32; D=2; KK=64; NN=16384; MM=1024; fi
if [ "$CELL" = "c5a" ];    then DT=fp16; D=3; KK=32; NN=16384; MM=1024; fi
if [ "$CELL" = "c5b" ];    then DT=fp16; D=3; KK=64; NN=16384; MM=1024; fi
if [ -z "$KK" ]; then echo "unknown cell $CELL"; exit 1; fi
RR=1.0
B=$REP/bins/$CELL
if [ "$1" = "gen" ]; then
  rm -rf $B; mkdir -p $B
  $PY $R/oracle_int.py $MM $KK $NN $D $RR $B $DT 1 1 0 batch
  exit 0
fi
TAG=$1
V=$R/inst/$TAG; I=$V/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
echo "--- $TAG $CELL dt=$DT D=$D K=$KK n=$NN m=$MM ---"
$R/bin/driver3 $MM $KK $NN $D $RR 3 $B $DT 0 > $REP/$TAG.$CELL.out 2>&1
grep -E "^RUN|^TIMING" $REP/$TAG.$CELL.out
grep -c "MM i=" $REP/$TAG.$CELL.out
head -3 $REP/$TAG.$CELL.out
