#!/bin/bash
# launch.sh <script> <tag> [log]
S=$1
T=$2
L=${3:-/workspace/run_9502/logs/$T.log}
pkill -f "$S" >/dev/null 2>&1
sleep 1
cd /workspace/run_9502 || exit 1
nohup bash "$S" "$T" > "$L" 2>&1 &
sleep 2
echo "launched $S $T -> $L"
