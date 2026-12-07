#!/bin/bash
echo "-- before --"
ps -ef | grep -E 'c6bench|c6_pair|fix/c6m' | grep -v grep
pkill -9 -f 'c6bench.sh' 2>/dev/null
pkill -9 -f 'c6_pair.sh' 2>/dev/null
pkill -9 -f 'fix/c6m' 2>/dev/null
sleep 2
echo "-- after --"
ps -ef | grep -E 'c6bench|c6_pair|fix/c6m' | grep -v grep
for p in $(pgrep -f 'fix/c6m'); do echo "PID $p $(awk '{print $3}' /proc/$p/stat) $(cat /proc/$p/wchan 2>/dev/null)"; done
echo "-- npu --"
npu-smi info 2>&1 | sed -n '12,24p'
