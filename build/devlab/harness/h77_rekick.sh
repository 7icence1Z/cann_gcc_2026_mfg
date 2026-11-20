#!/bin/bash
# h77 — kill duplicate h76 runs, report, then relaunch exactly one
set +e
echo "=== before ==="
ps -ef | grep '[h]76_c3sweep2' | awk '{print $2, $8, $9}'
pkill -f 'h76_c3sweep2' 2>/dev/null
sleep 2
pkill -9 -f 'h76_c3sweep2' 2>/dev/null
sleep 1
echo "=== after kill ==="
ps -ef | grep -c '[h]76_c3sweep2'
V=/workspace/dsh/variants/v373-ntab
echo "--- tsv so far (will be reset) ---"
cat $V/logs/c3sweep2.tsv 2>/dev/null
: > $V/logs/c3sweep2.tsv
echo "=== relaunch single ==="
cd /workspace/dsh/scripts
DETACHED=1 setsid nohup bash /workspace/dsh/scripts/h76_c3sweep2.sh > /workspace/dsh/scripts/h76b.log 2>&1 &
sleep 1
echo "relaunched pid=$!"
ps -ef | grep -c '[h]76_c3sweep2'
