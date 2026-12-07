#!/bin/bash
# p1_ab.sh <tag> <cell> <D> <dtype> [reps] -- one cell on 910B2 for the P1 merge
#   cell = n<N>-k<K>-m<M>-r<R>-g<G>
set +e
R=/workspace/run_9502
TAG=$1
CELL=$2
D=$3
DT=${4:-fp32}
REPS=${5:-5}
REP=$R/reports/p1merge
mkdir -p $REP
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
V=$R/inst/$TAG
I=$V/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
IFS='-' read -r A B C E F <<< "$CELL"
NN=${A#n}; KK=${B#k}; MM=${C#m}; RRR=${E#r}; GG=${F#g}
if [ -z "$NN" ] || [ -z "$KK" ] || [ -z "$MM" ] || [ -z "$RRR" ] || [ -z "$GG" ]; then echo "bad cell $CELL"; exit 1; fi
B=$REP/bins/${CELL}-d${D}-${DT}
if [ ! -d "$B" ]; then
  mkdir -p $B
  $PY $R/oracle_int.py $MM $KK $NN $D $RRR $B $DT 1 1 0 batch $GG > $B/gen.log 2>&1
fi
OUT=$REP/$TAG.$CELL.d${D}.$DT.out
timeout 400 $R/bin/driver3 $MM $KK $NN $D $RRR $REPS $B $DT 0 > $OUT 2>&1
RC=$?
echo "=== $TAG $CELL D=$D $DT reps=$REPS rc=$RC ==="
grep -E "^RUN|^TIMING|^shape" $OUT
grep -c "MISMATCH" $OUT
