#!/bin/bash
set +e
R=/workspace/run_9502
echo "== head agent.log =="; head -c 300 /tmp/agent.log; echo
echo "== ascend log tree =="
find /root/ascend/log -maxdepth 3 -type d | head -20
ls -lat /root/ascend/log/plog 2>/dev/null | head -8
echo "== judge_fix ls =="
ls -la $R/reports/judge_fix
echo "== msprof_j =="
ls -la $R/reports/msprof_j
