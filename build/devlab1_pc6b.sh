#!/bin/bash
set +e
L=/workspace/devlab1/logs/pc6b.log
: > $L
BD=40 BIN=/workspace/devlab1/bins/h_15232_16_1746 bash /workspace/run_9502/msprof.sh dev1p0 c6k16 fp32 2 16 1746 15232 0.52 0 5 >> $L 2>&1
echo "== k16 done" >> $L
BD=40 BIN=/workspace/devlab1/bins/h_15232_24_1746 bash /workspace/run_9502/msprof.sh dev1p0 c6k24 fp32 2 24 1746 15232 0.52 0 5 >> $L 2>&1
echo "== k24 done" >> $L
bash /workspace/devlab1/c78v.sh >> $L 2>&1
echo "END $(date +%H:%M:%S)" >> $L
