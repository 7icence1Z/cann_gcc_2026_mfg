#!/bin/bash
# ab2660.sh -- 9 interleaved pairs (order alternated) on c6/c4/c3, reps=7 each
# baseline = p1v2648wb, candidate = p1v2660qhoist (gated Q2x + paired tail + hoisted paired loop)
set +e
R=/workspace/run_9502
REP=$R/reports/bench9
LOG=$R/logs/ab2660.log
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
  timeout 150 $R/bin/driver4 $M $K $N $D $RR $RP $REP/$U $DT 0 0 >> $LOG 2>&1
  echo "### rc=$?" >> $LOG
}

pairs () {  # $1=unit $2..=$shape
  U=$1; M=$2; K=$3; N=$4; D=$5; RR=$6; DT=$7
  for I2 in 1 2 3 4 5 6 7 8 9; do
    echo "--- $U pair $I2 ---" >> $LOG
    if [ $((I2 % 2)) -eq 1 ]; then
      run_one p1v2648wb $U $M $K $N $D $RR $DT 7
      run_one p1v2660qhoist $U $M $K $N $D $RR $DT 7
    else
      run_one p1v2660qhoist $U $M $K $N $D $RR $DT 7
      run_one p1v2648wb $U $M $K $N $D $RR $DT 7
    fi
  done
}

pairs c6 4096 32 8192 2 0.126 fp32
pairs c4 2048 64 20480 2 0.126 fp32
pairs c3 346 64 16385 2 0.126 fp16
echo "=== DONE" >> $LOG
