#!/bin/bash
set +e
echo "== plog listing =="
ls -lat /root/ascend/log/plog 2>/dev/null | head -12
echo "== all ascend log files modified today =="
find /root/ascend/log -type f -newermt "2026-12-03 06:00" 2>/dev/null | head -20
echo "== grep pc start in today plog =="
for f in $(find /root/ascend/log -type f -name "plog-*.log" -newermt "2026-12-03 06:00" 2>/dev/null); do
  echo "--- $f"
  grep -h "pc start" "$f" | tail -6
done
echo "== judge_fix ls =="
ls -la /workspace/run_9502/reports/judge_fix | head -20
echo "== msprof_j =="
ls -la /workspace/run_9502/reports/msprof_j | head -20
