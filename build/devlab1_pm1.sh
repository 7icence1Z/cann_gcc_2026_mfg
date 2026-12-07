#!/bin/bash
# pm1.sh — c1 的 B 梯用 msprof 打（设备侧 TaskDuration + PipeUtilization）
set +e
L=/workspace/devlab1/logs/pm1.log
: > $L
echo "START $(date +%H:%M:%S)" >> $L
for b in 4 5 6 8 12 20 32
do
  c=c1b$b
  BD=$b BIN=/workspace/entrytax/bins/c1 bash /workspace/run_9502/msprof.sh dev1p0 $c fp32 3 32 1024 75 0.1 0 3 >> $L 2>&1
  echo "----- $c done $(date +%H:%M:%S)" >> $L
done
echo "END $(date +%H:%M:%S)" >> $L
