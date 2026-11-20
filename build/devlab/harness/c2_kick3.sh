#!/bin/bash
# c2 — launch sweep3 (floor ladder + dense bx=20/8/4 points) detached, only after sweep2 is done
set +e
S=/workspace/dsh/c2
if [ ! -f $S/sweep2.done ]; then echo "SWEEP2 NOT DONE YET"; tail -3 $S/logs/sweep2.progress; exit 0; fi
mkdir -p $S/logs
rm -f $S/sweep3.done
cd $S
setsid nohup bash /workspace/dsh/scripts/c2_sweep3.sh > $S/logs/nohup_sweep3.log 2>&1 &
echo "launched pid=$!"
sleep 25
echo "--- progress tail ---"; tail -8 $S/logs/sweep3.progress 2>&1
echo "--- sweep2 summary ---"; sort -t$'\t' -k2,2 -k16,16n $S/sweep2.tsv 2>/dev/null | awk -F'\t' 'NR==1 || 1 {print}' | head -70
