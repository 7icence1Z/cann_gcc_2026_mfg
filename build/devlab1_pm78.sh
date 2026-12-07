#!/bin/bash
# pm78.sh — c7/c8 形状（fp16,K=8,n=2048）在 910B2 上的 verify + msprof B 梯
set +e
L=/workspace/devlab1/logs/pm78.log
: > $L
D=/workspace/devlab1/bin/devlab1_driver
echo "=== phase A verify" >> $L
BD=12 $D 75 8 2048 3 2.08 30 /workspace/us4/fx_c7 fp16 0 >> $L 2>&1
BD=12 $D 75 8 2048 2 2.88 30 /workspace/us4/fx_c8 fp16 0 >> $L 2>&1
echo "=== phase B msprof c7" >> $L
for b in 4 5 6 8 12 20 32
do
  BD=$b BIN=/workspace/us4/fx_c7 bash /workspace/run_9502/msprof.sh dev1p0 c7b$b fp16 3 8 2048 75 2.08 0 3 >> $L 2>&1
done
echo "=== phase B msprof c8" >> $L
for b in 4 5 6 8 12 20 32
do
  BD=$b BIN=/workspace/us4/fx_c8 bash /workspace/run_9502/msprof.sh dev1p0 c8b$b fp16 2 8 2048 75 2.88 0 3 >> $L 2>&1
done
echo "END $(date +%H:%M:%S)" >> $L
