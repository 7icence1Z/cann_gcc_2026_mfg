#!/bin/bash
set +e
R=/workspace/run_9502
echo "== ascend log tree =="
ls -lat /root/ascend/log/plog 2>/dev/null | head -8
echo "== judge_fix ls =="
ls -la $R/reports/judge_fix
echo "== msprof_j =="
ls -la $R/reports/msprof_j
