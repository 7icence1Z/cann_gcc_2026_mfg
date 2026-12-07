#!/bin/bash
set +e
L=/workspace/devlab1/logs/pc6c.log
: > $L
P=/usr/local/python3.12.16/bin/python3
G=/workspace/run_9502/oracle_gen.py
mkdir -p /workspace/devlab1/bins/h_15232_8_1746
mkdir -p /workspace/devlab1/bins/g_k16_r0
mkdir -p /workspace/devlab1/bins/g_k16_r3
$P $G 15232 8 1746 2 0.52 /workspace/devlab1/bins/h_15232_8_1746 fp32 1 1 0 global > /dev/null 2>&1
$P $G 15232 16 1746 2 0.001 /workspace/devlab1/bins/g_k16_r0 fp32 1 1 0 global > /dev/null 2>&1
$P $G 15232 16 1746 2 3.0 /workspace/devlab1/bins/g_k16_r3 fp32 1 1 0 global > /dev/null 2>&1
echo "== fixtures done" >> $L
BD=40 BIN=/workspace/devlab1/bins/h_15232_8_1746 bash /workspace/run_9502/msprof.sh dev1p0 c6k8 fp32 2 8 1746 15232 0.52 0 5 >> $L 2>&1
echo "== k8 done" >> $L
BD=40 BIN=/workspace/devlab1/bins/g_k16_r0 bash /workspace/run_9502/msprof.sh dev1p0 c6r0 fp32 2 16 1746 15232 0.001 0 5 >> $L 2>&1
echo "== r0 done" >> $L
BD=40 BIN=/workspace/devlab1/bins/g_k16_r3 bash /workspace/run_9502/msprof.sh dev1p0 c6r3 fp32 2 16 1746 15232 3.0 0 5 >> $L 2>&1
echo "== r3 done $(date +%H:%M:%S)" >> $L
