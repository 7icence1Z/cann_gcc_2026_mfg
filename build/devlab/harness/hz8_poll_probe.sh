#!/bin/bash
# hz8 — poll hz6 probe build.
set +e
REP=/workspace/dsh/reports
echo "===== state ====="
[ -f $REP/tabprobe_build.done ] && echo DONE || echo RUNNING
ps -eo pid,etime,args | grep -E 'hz6|build\.sh|bisheng' | grep -v grep | head -4
echo "===== log ====="
tail -45 $REP/tabprobe_build.log 2>/dev/null
