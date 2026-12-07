#!/bin/bash
# q_pair.sh <M> <K> <N> <r> <rlabel> <tagA> <tagB> [reps]
#   A/B 交替（A,B,B,A,...）以抵消窗口漂移；每发内部 reps 次取 median。
set +e
M=$1; K=$2; N=$3; R=$4; RD=$5; TA=$6; TB=$7; REPS=${8:-3}; INNER=${9:-3}
R_=/workspace/run_9502
L=$R_/logs/q2607
BIN=$R_/bin/driver3
mkdir -p $L
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
CANNLIB=/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64
FX=$R_/fix/c6m${M}k${K}n${N}r${R}
if [ ! -f $FX/ref.bin ]; then echo "MISSING $FX"; exit 9; fi
run_one() {
  TAG=$1
  I=$R_/inst/$TAG/install/vendors/customize
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB
  F=$L/p_${RD}_${TAG}_m${M}k${K}n${N}r${R}_$2.log
  timeout -k 2 90 $BIN $M $K $N 2 $R $INNER $FX fp32 0 > $F 2>&1
  RCV=$?
  echo "  r$RD $2 tag=$TAG rc=$RCV $(grep -E '^RUN' $F | head -1) $(grep -E '^TIMING' $F | head -1)"
}
i=1
while [ $i -le $REPS ]; do
  if [ $((i % 2)) -eq 1 ]; then
    run_one $TA r${i}A; run_one $TB r${i}B
  else
    run_one $TB r${i}B; run_one $TA r${i}A
  fi
  i=$((i + 1))
done
echo PAIR_${RD}_DONE
