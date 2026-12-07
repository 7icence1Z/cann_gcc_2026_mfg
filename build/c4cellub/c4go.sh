#!/bin/bash
# c4go.sh -- launch c4ab.sh detached, log to reports/c4ab/ab.log, return at once
set +e
R=/workspace/run_9502
REP=$R/reports/c4ab
mkdir -p $REP
export REPS=${REPS:-20}
setsid nohup bash $R/c4ab.sh > $REP/ab.log 2>&1 &
echo "launched pid=$!"
sleep 1
ls -l $REP/ab.log
