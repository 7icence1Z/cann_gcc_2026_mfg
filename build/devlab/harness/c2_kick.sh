#!/bin/bash
# c2 — launch the sweep detached (the sweep itself takes minutes; the port proxy caps one HTTP call)
set +e
S=/workspace/dsh/c2
mkdir -p $S/logs
rm -f $S/sweep.done
cd $S
setsid nohup bash /workspace/dsh/scripts/c2_sweep.sh > $S/logs/nohup_sweep.log 2>&1 &
echo "launched pid=$!"
sleep 20
echo "--- tsv so far ---"
cat $S/sweep.tsv 2>/dev/null
echo "--- progress tail ---"
tail -6 $S/logs/sweep.progress 2>/dev/null
