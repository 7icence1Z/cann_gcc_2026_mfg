#!/bin/bash
# ab2657.sh -- phase1 correctness (9 shapes x 2 tags) + phase2 interleaved same-window A/B (c6/c3/c4, 3 reps)
set +e
R=/workspace/run_9502
REP=$R/reports/bench9
LOG=$R/logs/ab2657.log
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
: > $LOG
source /usr/local/Ascend/ascend-toolkit/set_env.sh > /dev/null 2>&1

run_one () {
  TAG=$1; U=$2; M=$3; K=$4; N=$5; D=$6; RR=$7; DT=$8; RP=$9
  I=$R/inst/$TAG/install/vendors/customize
  source $I/bin/set_env.bash > /dev/null 2>&1
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  echo "### $TAG $U m=$M K=$K n=$N D=$D r=$RR $DT reps=$RP" >> $LOG
  $R/bin/driver4 $M $K $N $D $RR $RP $REP/$U $DT 0 0 >> $LOG 2>&1
}

echo "=== PHASE1 correctness ===" >> $LOG
for TAG in p1v2648wb p1v2657q2x; do
  run_one $TAG c1 75 32 65 3 1.0 fp32 3
  run_one $TAG c2 40 8 4097 2 0.126 fp32 3
  run_one $TAG c8 40 8 4097 2 0.126 fp16 3
  run_one $TAG c3 346 64 16385 2 0.126 fp16 3
  run_one $TAG c4 2048 64 20480 2 0.126 fp32 3
  run_one $TAG c5 5120 64 61440 3 0.126 fp16 3
  run_one $TAG c6 4096 32 8192 2 0.126 fp32 3
  run_one $TAG c4d 2048 64 20480 2 2.0 fp32 3
  run_one $TAG c6d 4096 32 8192 2 2.0 fp32 3
done

echo "=== PHASE2 interleaved A/B ===" >> $LOG
for RPI in 1 2 3; do
  echo "--- rep $RPI ---" >> $LOG
  for TAG in p1v2648wb p1v2657q2x; do
    run_one $TAG c6 4096 32 8192 2 0.126 fp32 5
    run_one $TAG c3 346 64 16385 2 0.126 fp16 5
    run_one $TAG c4 2048 64 20480 2 0.126 fp32 5
  done
done
echo "=== DONE" >> $LOG
