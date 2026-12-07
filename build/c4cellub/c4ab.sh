#!/bin/bash
# c4ab.sh -- interleaved A/B on 9502: v2571yub (parent) vs c4cellub, 3 densities, bn=40 shape
set +e
R=/workspace/run_9502
PY=/usr/local/python3.12.16/bin/python3
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REPS=${REPS:-20}
REP=$R/reports/c4ab
mkdir -p $REP/bins
M=7587
K=64
N=20480
D=2
for RR in 0.1 0.126 2.0; do
  B=$REP/bins/r$RR
  if [ ! -f $B/case.txt ] && [ ! -f $B/done ]; then
    rm -rf $B
    mkdir -p $B
    $PY $R/oracle_gen.py $M $K $N $D $RR $B fp32 1 1 0 batch > $REP/gen_r$RR.log 2>&1
    echo "gen rc=$? r=$RR" >> $REP/gen.log
  fi
done
ls $REP/bins/r0.1 | head -8
runone() {
  TAG=$1
  RR=$2
  V=$R/inst/$TAG
  I=$V/install/vendors/customize
  source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
  source $I/bin/set_env.bash 2>/dev/null
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  echo "### TAG=$TAG r=$RR reps=$REPS $(date +%H:%M:%S)"
  $R/bin/driver3 $M $K $N $D $RR $REPS $REP/bins/r$RR fp32 0 2>&1 | grep -E "ws_bytes|TIMING|mismatches|RUN "
}
for IT in 1 2; do
  for RR in 0.1 0.126 2.0; do
    runone v2571yub $RR
    runone c4cellub $RR
  done
done
echo C4AB_DONE
