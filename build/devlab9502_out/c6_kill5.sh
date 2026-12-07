#!/bin/bash
pkill -9 -f 'fix/c6m' 2>/dev/null
pkill -9 -f c6_candmat.sh 2>/dev/null
pkill -9 -f c6_pair.sh 2>/dev/null
pkill -9 -f c6_candonly.sh 2>/dev/null
pkill -9 -f c6bench.sh 2>/dev/null
sleep 2
ps -ef | grep -E 'fix/c6m|c6_' | grep -v grep
echo "-- health --"
npu-smi info -t health -i 2 2>&1 | sed -n '5,20p'
npu-smi info 2>&1 | sed -n '12,20p'
