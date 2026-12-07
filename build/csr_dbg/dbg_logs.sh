#!/bin/bash
set +e
R=/workspace/run_9502
echo "== head agent.log =="; head -c 300 /tmp/agent.log; echo
echo "== ascend log tree =="
find /root/ascend/log -maxdepth 3 -type d | head -20
ls -lat /root/ascend/log/plog 2>/dev/null | head -8
ls -lat /root/ascend/log 2>/dev/null | head -12
echo "== grep 472f98 / 89d854 / 507035 in all ascend logs =="
grep -rl "0x12c042472f98\|0x12c04189d854" /root/ascend/log 2>/dev/null | head
grep -rh "0x12c042472f98\|0x12c04189d854" /root/ascend/log 2>/dev/null | head -6
echo "== judge_fix ls =="
ls -la $R/reports/judge_fix
echo "== any *.log in reports/judge_fix, msprof_j =="
find $R/reports/judge_fix $R/reports/msprof_j -name "*.log" -o -name "*.txt" | head -20
echo "== msprof_j tree depth2 =="
ls -la $R/reports/msprof_j
