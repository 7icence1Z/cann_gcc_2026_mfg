#!/bin/bash
# v2603_mat.sh <tag> [reps] -- c6 matrix on 910B3
set +e
R=/workspace/run_9502
TAG=$1
REPS=${2:-10}
REP=$R/reports/v2603
mkdir -p $REP
LOG=$REP/$TAG.mat.log
: > $LOG
CELLS="n2048-k32-m15232-r0.1-g10 n2048-k32-m15232-r0.126-g10 n2048-k32-m15232-r2.0-g10 n2048-k32-m15232-r0.1-g0 n2048-k32-m15232-r2.0-g0"
for C in $CELLS; do
  bash $R/v2603_ab.sh $TAG $C $REPS >> $LOG 2>&1
done
echo "=== MAT DONE $TAG ===" >> $LOG
