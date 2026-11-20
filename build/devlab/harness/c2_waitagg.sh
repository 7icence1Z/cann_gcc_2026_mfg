#!/bin/bash
# c2 — wait for ab.done (max 240 s) then aggregate
set +e
S=/workspace/dsh/c2
for i in $(seq 1 48); do
  [ -f $S/ab.done ] && break
  sleep 5
done
echo "ab.done=$([ -f $S/ab.done ] && echo YES || echo no) at $(date +%H:%M:%S)"
tail -4 $S/logs/ab.progress 2>&1
echo
bash /workspace/dsh/scripts/c2_agg.sh 2>&1 | sed -n '1,40p'
