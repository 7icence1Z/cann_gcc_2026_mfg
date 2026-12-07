#!/bin/bash
tail -8 /workspace/run_9502/logs/c6cells/gen.progress
echo "-- count --"
ls -1 /workspace/run_9502/fix | grep -c '^c6m'
echo "-- sample --"
ls -l /workspace/run_9502/fix/c6m2048k32n2048r0.1
echo "-- active procs --"
ps -ef | grep -E 'driver3|build\.sh|msopgen|oracle' | grep -v grep
echo "-- npu --"
npu-smi info 2>&1 | sed -n '1,14p'
