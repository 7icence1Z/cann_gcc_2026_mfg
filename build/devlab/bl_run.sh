#!/bin/bash
# bl_run.sh -- 在「积压尺」模式下跑任意臂（可多个）：setsid bash bl_run.sh A3 A1
set +e
S=/workspace/dsh/scripts
HBK=${HBK:-8}
RUNS=${RUNS:-6}
ARMS=${*:-A2}
LOG=/tmp/bl_run_$(echo $ARMS | tr ' ' '_').log
: > $LOG
echo "===== START arms=[$ARMS] HBK=$HBK RUNS=$RUNS $(date) =====" >> $LOG
HBK=$HBK RUNS=$RUNS bash $S/entry_arms.sh $ARMS >> $LOG 2>&1
echo "===== END rc=$? $(date) =====" >> $LOG
md5sum /workspace/dsh/c6/proj/op_kernel/radius.cpp >> $LOG 2>&1
