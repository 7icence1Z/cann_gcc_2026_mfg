#!/bin/bash
# c4h.sh -- health snapshot; writes to reports/c4ab/health.log and prints it
set +e
R=/workspace/run_9502
REP=$R/reports/c4ab
mkdir -p $REP
OUT=$REP/health.log
: > $OUT
npu-smi info >> $OUT 2>&1
echo "---- proc ----" >> $OUT
ps -eo pid,etime,stat,args >> $OUT 2>&1
echo "---- ab.log tail ----" >> $OUT
tail -40 $REP/ab.log >> $OUT 2>&1
sed -n 1,90p $OUT
