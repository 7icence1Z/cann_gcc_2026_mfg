#!/bin/bash
# devlab1_bis3.sh — k%8!=0 缺陷的边界与普适性
set +e
source /workspace/devlab1/env.sh
D=/workspace/devlab1/bin/devlab1_driver
P=/usr/local/python3.12.16/bin/python3
G=/workspace/run_9502/oracle_gen.py
L=/workspace/devlab1/logs/bis3.log
: > $L
run() {  # run <m> <K> <n> <D> <r> <bd> <dt>
  T=/workspace/devlab1/bins/i_$1_$2_$4_$7
  mkdir -p $T
  $P $G $1 $2 $3 $4 $5 $T $7 1 1 0 global > /dev/null 2>&1
  NQ=$(( ($1 + 39) / 40 ))
  echo "== m=$1 k=$2 n=$3 D=$4 dt=$7 bd=$6 nq=$NQ perCore=$(( NQ * $2 ))" >> $L
  BD=$6 $D $1 $2 $3 $4 $5 3 $T $7 0 2>&1 | grep -E '^RUN' | cut -c1-90 >> $L
}
run 1600 20 1746 2 0.52 40 fp32
run 1746 20 1746 2 0.52 40 fp32
run 1900 20 1746 2 0.52 40 fp32
run 15232 20 1746 3 0.52 40 fp32
run 15232 20 1746 2 0.52 40 fp16
echo "END $(date +%H:%M:%S)" >> $L
