#!/bin/bash
set +e
R=/workspace/dsh/reports/det
[ -f $R/r12.done ] && echo "r12.done YES" || echo "r12.done NO"
echo "=== log ==="; cat $R/r12.log 2>/dev/null | tail -40
echo "=== procs ==="; ps -ef | grep -E 'driver2|r12_' | grep -v grep | head -3
echo "=== lock ==="; cat /workspace/dsh/npu.lock/owner 2>/dev/null || echo "lock free"
