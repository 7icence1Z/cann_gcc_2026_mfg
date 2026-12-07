#!/bin/bash
set +e
source /workspace/devlab1/env.sh
D=/workspace/devlab1/bin/devlab1_driver
P=/usr/local/python3.12.16/bin/python3
G=/workspace/run_9502/oracle_gen.py
L=/workspace/devlab1/logs/bis4.log
: > $L
run() {
  T=/workspace/devlab1/bins/j_$1_$3_$2
  mkdir -p $T
  $P $G $1 $2 $3 2 0.52 $T fp32 1 1 0 global > /dev/null 2>&1
  echo "== m=$1 k=$2 n=$3" >> $L
  BD=40 $D $1 $2 $3 2 0.52 3 $T fp32 0 2>&1 | grep -E '^RUN' | cut -c1-90 >> $L
}
run 1745 20 1746
run 1747 20 1746
run 1746 20 2050
run 4000 20 2050
run 1746 16 1746
echo "END $(date +%H:%M:%S)" >> $L
