#!/bin/bash
L=${1:-/workspace/run_9502/logs/bench8_m.log}
grep -a -E '###|^RUN|^TIMING|^ORACLE|^MM' "$L" | tail -40
echo "--- alive: $(pgrep -cf bench8.sh)"
