#!/bin/bash
# pm0.sh — t0(B)：et0（空核 RUNG=0）的 mspow TaskDuration 梯，设备侧
set +e
L=/workspace/devlab1/logs/pm0.log
: > $L
echo "START $(date +%H:%M:%S)" >> $L
for b in 1 4 5 8 12 20 32 40 48
do
  c=t0b$b
  RUNG=0 BD=$b BIN=/workspace/entrytax/bins/c1 bash /workspace/run_9502/msprof.sh et0 $c fp32 3 32 1024 75 0.1 0 3 >> $L 2>&1
  echo "----- $c done $(date +%H:%M:%S)" >> $L
done
echo "END $(date +%H:%M:%S)" >> $L
