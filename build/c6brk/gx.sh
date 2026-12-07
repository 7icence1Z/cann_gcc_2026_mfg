#!/bin/bash
# gx.sh <tag|gen> <cell> [reps] -- c6-class cells on 910B3 (n=1960 K m=15232 D=2 fp32)
#   cell = k<KK>-r<R>-g<G>    G=10 integer lattice (judge-like), G=0 uniform float [0,10)
set +e
R=/workspace/run_9502
REP=$R/reports/gx
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
mkdir -p $REP/bins
CELL=$2
REPS=${3:-5}
NN=1960; MM=15232; DT=fp32; D=2
IFS='-' read -r A B C <<< "$CELL"
KK=${A#k}; RRR=${B#r}; GG=${C#g}
if [ -z "$KK" ] || [ -z "$RRR" ] || [ -z "$GG" ]; then echo "bad cell $CELL"; exit 1; fi
BB=$REP/bins/$CELL
if [ "$1" = "gen" ]; then
  rm -rf $BB; mkdir -p $BB
  $PY $R/oracle_int.py $MM $KK $NN $D $RRR $BB $DT 1 1 0 batch $GG
  echo "GEN $CELL rc=$?"
  exit 0
fi
TAG=$1
V=$R/inst/$TAG; I=$V/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
echo "--- $TAG $CELL k=$KK r=$RRR G=$GG n=$NN m=$MM reps=$REPS ---"
$R/bin/driver3 $MM $KK $NN $D $RRR $REPS $BB $DT 0 > $REP/$TAG.$CELL.out 2>&1
grep -E "^RUN|^TIMING|^shape|^MISMATCH" $REP/$TAG.$CELL.out
grep -c "MISMATCH" $REP/$TAG.$CELL.out
