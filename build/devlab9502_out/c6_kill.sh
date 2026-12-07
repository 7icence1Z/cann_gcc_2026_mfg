#!/bin/bash
echo "-- before --"
ps -ef | grep -E 'c6bench|fix/c6m' | grep -v grep
pkill -f 'c6bench.sh run' 2>/dev/null
sleep 1
pkill -f 'fix/c6m' 2>/dev/null
sleep 1
echo "-- after --"
ps -ef | grep -E 'c6bench|fix/c6m' | grep -v grep
echo "-- npu --"
npu-smi info 2>&1 | sed -n '12,20p'
