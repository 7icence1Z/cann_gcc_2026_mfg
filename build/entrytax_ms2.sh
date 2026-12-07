#!/bin/bash
# ms_sweep2.sh <rung> <bd1,bd2,...> [reps] -- 只跑 msprof，不解析；CSV 由本机 get 回来解析
set +e
RUNG=$1
BDS=$2
REPS=${3:-12}
export RUNG
export BIN=/workspace/entrytax/bins/c1
for BD in $(echo $BDS | tr ',' ' '); do
  export BD
  bash /workspace/run_9502/msprof.sh et0 r${RUNG}b${BD} fp32 3 32 1024 75 0.1 0 $REPS > /dev/null 2>&1
  echo "done rung=$RUNG bd=$BD"
done
touch /workspace/entrytax/flag_r${RUNG}
