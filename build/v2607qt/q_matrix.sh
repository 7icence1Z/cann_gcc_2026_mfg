#!/bin/bash
# q_matrix.sh <tagA> <tagB> [outerReps] [innerReps] —— 4 个 fixture 的交替 A/B
set +e
TA=$1; TB=$2; OUT_R=${3:-3}; IN_R=${4:-8}
Q=/workspace/run_9502/bin/q_pair.sh
bash $Q 4096 32 2048 0.126 s32 $TA $TB $OUT_R $IN_R
bash $Q 4096 32 2048 2.0   d32 $TA $TB $OUT_R $IN_R
bash $Q 4096 16 1536 0.1   s16 $TA $TB $OUT_R $IN_R
bash $Q 4096 16 1536 2.0   d16 $TA $TB $OUT_R $IN_R
echo MATRIX_DONE
