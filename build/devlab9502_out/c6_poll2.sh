#!/bin/bash
P=/workspace/run_9502/logs/c6cells/ab_r1.progress
echo "-- $(date +%H:%M:%S) lines=$(wc -l < $P) --"
cat $P
echo "-- current driver --"
ps -ef | grep '[d]river3' | head -3
echo "-- newest logs --"
ls -lt /workspace/run_9502/logs/c6cells/r1_*.log | head -4
for f in $(ls -t /workspace/run_9502/logs/c6cells/r1_*.log | head -2); do
  echo "## $f"; tail -4 $f
done
