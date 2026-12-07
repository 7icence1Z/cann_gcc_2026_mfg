#!/bin/bash
# gxr.sh gen <m> <k> <n> <r> <G>        -> fixture dir reports/gx/bins/m..k..n..r..g..
# gxr.sh <tag> <m> <k> <n> <r> <G> [reps]  -> run driver3 (D=2, fp32, bx=by=1, ign=0)
set +e
R=/workspace/run_9502
REP=$R/reports/gx
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
D=2
MODE=$1; shift
MM=$1; KK=$2; NN=$3; RRR=$4; GG=$5
REPS=${6:-5}
CELL=m${MM}k${KK}n${NN}r${RRR}g${GG}
BB=$REP/bins/$CELL
mkdir -p $REP/bins
if [ "$MODE" = "gen" ]; then
  rm -rf $BB; mkdir -p $BB
  $PY $R/oracle_int.py $MM $KK $NN $D $RRR $BB fp32 1 1 0 batch $GG
  echo "GEN $CELL rc=$?"
  exit 0
fi
TAG=$MODE
V=$R/inst/$TAG; I=$V/install/vendors/customize
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
echo "--- $TAG $CELL reps=$REPS ---"
$R/bin/driver3 $MM $KK $NN $D $RRR $REPS $BB fp32 0 > $REP/$TAG.$CELL.out 2>&1
grep -E "^RUN|^TIMING|^shape" $REP/$TAG.$CELL.out
grep -m2 "^MM " $REP/$TAG.$CELL.out
