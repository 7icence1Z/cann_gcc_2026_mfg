#!/bin/bash
# devlab1_bis.sh — c6 形状 507035 触发点定位
set +e
source /workspace/devlab1/env.sh
D=/workspace/devlab1/bin/devlab1_driver
P=/usr/local/python3.12.16/bin/python3
G=/workspace/run_9502/oracle_gen.py
L=/workspace/devlab1/logs/bis.log
: > $L
run() {  # run <m> <K> <n> <D> <r> <bd>
  T=/workspace/devlab1/bins/g_$1_$2_$3_$4
  mkdir -p $T
  $P $G $1 $2 $3 $4 $5 $T fp32 1 1 0 global > /dev/null 2>&1
  echo "==" $1 $2 $3 $4 bd=$6 >> $L
  BD=$6 $D $1 $2 $3 $4 $5 3 $T fp32 0 2>&1 | grep -E '^RUN|^MSG' | cut -c1-160 >> $L
}
run 1523 20 1746 2 0.52 40
run 7600 20 1746 2 0.52 40
run 15232 20 2048 2 0.52 40
run 15232 24 1746 2 0.52 40
run 15232 20 1746 2 0.52 20
echo "END $(date +%H:%M:%S)" >> $L
