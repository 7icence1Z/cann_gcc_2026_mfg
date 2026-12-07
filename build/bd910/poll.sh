#!/bin/bash
# 远端轮询器：打印 phase 日志尾部；跑完则打印 DONE 行。
#   bash /workspace/dsh/wr/ab/bd910/poll.sh ab
cd /workspace/dsh/wr/ab/bd910 || exit 2
P=$1
if [ -f "$P.done" ] ; then echo "PHASE $P DONE" ; else echo "PHASE $P RUNNING" ; fi
tail -16 "$P.log" 2>/dev/null
