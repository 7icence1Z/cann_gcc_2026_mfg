#!/bin/bash
# h75 — poll the c3 sweep: progress file, tsv, and binary presence
set +e
V=/workspace/dsh/variants/v373-ntab
echo "=== poll $(date +%H:%M:%S) ==="
echo "binary: $(ls -l $V/run/sweep3 2>/dev/null || echo NONE)"
echo "--- c3sweep.tsv ---"
cat $V/logs/c3sweep.tsv 2>/dev/null
echo "--- h73.log tail ---"
tail -25 /workspace/dsh/scripts/h73.log 2>/dev/null
echo "--- procs ---"
ps -ef 2>/dev/null | grep -c sweep3
echo "=== poll end ==="
