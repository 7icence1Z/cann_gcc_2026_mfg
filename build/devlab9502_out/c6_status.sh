#!/bin/bash
# status for c6cells A/B coordination
echo "== status $(date +%H:%M:%S) =="
echo "-- whoami/uptime --"
whoami; uptime
echo "-- npu-smi --"
npu-smi info 2>&1 | head -20
echo "-- driver3 processes --"
ps -ef | grep -E 'driver3|build\.sh|msopgen' | grep -v grep
echo "-- recent progress mtimes --"
ls -lt /workspace/run_9502/logs/*.progress 2>/dev/null | head -10
ls -lt /workspace/run_9502/logs/*/*.progress 2>/dev/null | head -10
echo "-- tags installed --"
ls -1 /workspace/run_9502/inst 2>/dev/null
echo "-- fixes --"
ls -1 /workspace/run_9502/fix 2>/dev/null | tail -20
echo "-- disk --"
df -h /workspace | tail -1
