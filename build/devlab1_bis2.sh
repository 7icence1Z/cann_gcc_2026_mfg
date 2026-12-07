#!/bin/bash
# devlab1_bis2.sh — 定位 507035 的闸门边界
set +e
source /workspace/devlab1/env.sh
D=/workspace/devlab1/bin/devlab1_driver
P=/usr/local/python3.12.16/bin/python3
G=/workspace/run_9502/oracle_gen.py
L=/workspace/devlab1/logs/bis2.log
: > $L
run() {
  T=/workspace/devlab1/bins/h_$1_$2_$3
  mkdir -p $T
  $P $G $1 $2 $3 $4 $5 $T fp32 1 1 0 global > /dev/null 2>&1
  NQ=$(( ($1 + 39) / 40 ))
  echo "== m=$1 k=$2 n=$3 bd=$6 nq=$NQ perCore=$(( NQ * $2 ))" >> $L
  BD=$6 $D $1 $2 $3 $4 $5 3 $T fp32 0 2>&1 | grep -E '^RUN' | cut -c1-90 >> $L
}
run 2000 20 1746 2 0.52 40
run 2040 20 1746 2 0.52 40
run 15232 16 1746 2 0.52 40
run 15232 28 1746 2 0.52 40
run 15232 20 1746 2 0.52 1
echo "END $(date +%H:%M:%S)" >> $L
