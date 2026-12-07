#!/bin/bash
# v2603_mat2.sh <tag> [reps]  -- c6 (+c3/c4 控制格) A/B matrix on 910B3
#   每格调 v2603_ab.sh；日志汇总到 reports/v2603/<tag>.mat2.log
set +e
R=/workspace/run_9502
TAG=$1
REPS=${2:-10}
LOG=$R/reports/v2603/$TAG.mat2.log
mkdir -p $R/reports/v2603
: > $LOG
CELLS="n2048-k32-m15232-r0.1-g10 n2048-k32-m15232-r0.126-g10 n2048-k32-m15232-r2.0-g10 n2048-k32-m15232-r0.1-g0 n8192-k64-m5120-r0.1-g10-f16 n16384-k64-m5120-r0.1-g10"
for c in $CELLS; do
  bash $R/v2603_ab.sh "$TAG" "$c" "$REPS" >> $LOG 2>&1
done
echo "=== MAT2 DONE $TAG ===" >> $LOG
