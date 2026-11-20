#!/bin/bash
# r22 — 停我自己的 r19（lead 指示：bdim A/B 由 c5-research 跑；FIFO 锁必须立刻让出）
set +e
echo "=== before ==="; cat /workspace/dsh/npu.lock/owner 2>/dev/null || echo "lock free"
pkill -f 'r19_bdim_ab.sh'
pkill -f 'bins/R19'
sleep 3
ps -ef | grep -E 'r19_|bins/R19' | grep -v grep | head -3
echo "=== release ==="
source /workspace/dsh/bin/npu.sh 2>/dev/null
OWN=$(cat /workspace/dsh/npu.lock/owner 2>/dev/null)
echo "owner now: ${OWN:-free}"
case "$OWN" in
  *det19*) npu_release; echo "released by me" ;;
  "") echo "already free" ;;
  *) echo "held by someone else — 不动" ;;
esac
sleep 1
echo "=== after ==="; cat /workspace/dsh/npu.lock/owner 2>/dev/null || echo "lock free"
echo "=== r19 结果（被截断前的有效行）==="
grep -E '^  ==>' /workspace/dsh/reports/det/r19.log 2>/dev/null
echo "=== time ==="; date +%H:%M:%S
