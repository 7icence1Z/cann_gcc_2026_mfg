#!/bin/bash
echo "-- before --"
ps -ef | grep -E 'c6bench|fix/c6m' | grep -v grep
pkill -9 -f 'c6bench.sh' 2>/dev/null
pkill -9 -f 'fix/c6m' 2>/dev/null
sleep 2
echo "-- after --"
ps -ef | grep -E 'c6bench|fix/c6m' | grep -v grep
echo "-- state --"
for p in $(pgrep -f 'fix/c6m'); do awk '{print $1,$3,$2}' /proc/$p/stat 2>/dev/null; done
echo "-- npu --"
npu-smi info 2>&1 | sed -n '12,22p'
echo "-- logs of n1536 r2.0 --"
ls -l /workspace/run_9502/logs/c6cells/r1_*n1536r2.0.log
for f in /workspace/run_9502/logs/c6cells/r1_*n1536r2.0.log; do echo "## $f"; cat $f; done
