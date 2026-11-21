#!/bin/bash
# bl_a2.sh -- 在「积压尺」模式下单独跑一个臂（默认 A2），自己带日志与还原
#   setsid bash bl_a2.sh A2      ⇒ 立刻返回，进程在新会话里活过网关 504
set +e
ARM=${1:-A2}
S=/workspace/dsh/scripts
HBK=${HBK:-8}
RUNS=${RUNS:-6}
LOG=/tmp/bl_${ARM}.log
: > $LOG
echo "===== START arm=$ARM HBK=$HBK RUNS=$RUNS $(date) =====" >> $LOG
HBK=$HBK RUNS=$RUNS bash $S/entry_arms.sh $ARM >> $LOG 2>&1
echo "===== END rc=$? $(date) =====" >> $LOG
md5sum /workspace/dsh/c6/proj/op_kernel/radius.cpp >> $LOG 2>&1
