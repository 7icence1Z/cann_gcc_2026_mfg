#!/bin/bash
# c2 — launch sweep2 detached
set +e
S=/workspace/dsh/c2
mkdir -p $S/logs
rm -f $S/sweep2.done
cd $S
setsid nohup bash /workspace/dsh/scripts/c2_sweep2.sh > $S/logs/nohup_sweep2.log 2>&1 &
echo "launched pid=$!"
sleep 25
echo "--- progress tail ---"; tail -8 $S/logs/sweep2.progress 2>&1
echo "--- nohup ---"; tail -5 $S/logs/nohup_sweep2.log 2>&1
