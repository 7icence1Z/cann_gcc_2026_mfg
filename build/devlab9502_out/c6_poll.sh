#!/bin/bash
P=/workspace/run_9502/logs/c6cells/ab_r1.progress
echo "-- $(date +%H:%M:%S) --"
if [ -f $P ]; then wc -l < $P; tail -4 $P; else echo "NO PROGRESS FILE"; fi
echo "-- procs --"
ps -ef | grep -E 'driver3|c6bench' | grep -v grep | head -5
echo "-- run1.out --"
tail -5 /workspace/run_9502/logs/c6cells/run1.out 2>/dev/null
