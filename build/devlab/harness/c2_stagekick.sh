#!/bin/bash
# c2 — kick staging (install wv1/wvoff, build+install wvu/wv64), and print the A/B readiness
set +e
S=/workspace/dsh/c2
mkdir -p $S/logs
rm -f $S/stage_all.done
cd $S
setsid nohup bash /workspace/dsh/scripts/c2_stage_all.sh > $S/logs/nohup_stage.log 2>&1 < /dev/null &
echo "stage launched pid=$!"
sleep 20
echo "--- stage progress ---"; cat $S/logs/stage.progress 2>&1
echo "--- stage tail ---"; tail -5 $S/logs/nohup_stage.log 2>&1
