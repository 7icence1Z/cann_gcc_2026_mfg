#!/bin/bash
# /workspace/entrytax/ms.sh <rung> <bd> [reps]  -- msprof TaskDuration，判题机同源指标
set +e
RUNG=$1; BD=$2; REPS=${3:-20}
export RUNG BD
export BIN=/workspace/entrytax/bins/c1
bash /workspace/run_9502/msprof.sh et0 r${RUNG}b${BD} fp32 3 32 1024 75 0.1 0 $REPS
PY=/usr/local/python3.12.16/bin/python3
$PY /workspace/run_9502/_sum.py /workspace/run_9502/reports/msprof/et0/r${RUNG}b${BD}
