#!/bin/bash
pkill -9 -f c6_candmat.sh 2>/dev/null
pkill -9 -f c6_pair.sh 2>/dev/null
pkill -9 -f c6bench.sh 2>/dev/null
pkill -9 -f 'fix/c6m' 2>/dev/null
sleep 3
echo "-- after --"
ps -ef | grep -E 'c6_|fix/c6m' | grep -v grep
echo "-- npu --"
npu-smi info 2>&1 | sed -n '12,20p'
