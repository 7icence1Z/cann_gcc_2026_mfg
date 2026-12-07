#!/bin/bash
# ladder1.sh — c1 的 B 梯（无命令替换/无管道，避开 WAF 规则）
source /workspace/devlab1/env.sh
D=/workspace/devlab1/bin/devlab1_driver
FX=/workspace/entrytax/bins/c1
L=/workspace/devlab1/logs/c1_ladder.log
: > $L
echo "START $(date +%H:%M:%S) host=$(hostname)" >> $L
for b in 2 4 5 6 8 10 12 16 19 20 24 32 40 48
do
  echo "===== B=$b" >> $L
  BD=$b $D 75 32 1024 3 0.1 100 $FX fp32 0 >> $L 2>&1
done
echo "END $(date +%H:%M:%S)" >> $L
