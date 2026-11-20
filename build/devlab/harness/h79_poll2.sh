#!/bin/bash
set +e
V=/workspace/dsh/variants/v373-ntab
echo "=== poll2 $(date +%H:%M:%S) ==="
echo "--- c3sweep2.tsv ---"
cat $V/logs/c3sweep2.tsv 2>/dev/null
echo "--- h76b.log tail ---"
tail -8 /workspace/dsh/scripts/h76b.log 2>/dev/null
echo "--- running h76 procs: $(ps -ef | grep -c '[h]76_c3sweep2') ---"
