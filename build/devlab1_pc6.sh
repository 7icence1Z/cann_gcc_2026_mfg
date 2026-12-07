#!/bin/bash
set +e
source /workspace/devlab1/env.sh
D=/workspace/devlab1/bin/devlab1_driver
P=/usr/local/python3.12.16/bin/python3
G=/workspace/run_9502/oracle_gen.py
L=/workspace/devlab1/logs/pc6.log
: > $L
echo "=== seg arm k%8 test" >> $L
T=/workspace/devlab1/bins/seg2
mkdir -p $T
$P $G 15232 20 1746 2 0.52 $T fp32 2 2 0 batch > /dev/null 2>&1
BD=40 $D 15232 20 1746 2 0.52 3 $T fp32 0 2>&1 | grep -E '^RUN|^nb' | cut -c1-120 >> $L
echo "=== msprof c6-like k16" >> $L
BD=40 BIN=/workspace/devlab1/bins/i_15232_16_2_40 bash /workspace/run_9502/msprof.sh dev1p0 c6k16 fp32 2 16 1746 15232 0.52 0 5 >> $L 2>&1
echo "=== msprof c6-like k24" >> $L
BD=40 BIN=/workspace/devlab1/bins/i_15232_24_2_40 bash /workspace/run_9502/msprof.sh dev1p0 c6k24 fp32 2 24 1746 15232 0.52 0 5 >> $L 2>&1
echo "END $(date +%H:%M:%S)" >> $L
