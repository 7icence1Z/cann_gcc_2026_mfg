#!/bin/bash
set +e
REP=/workspace/dsh/reports
rm -f $REP/mirror_build.done
setsid nohup bash /workspace/dsh/scripts/h9h_build_mirror.sh > $REP/mirror_build.nohup 2>&1 < /dev/null &
sleep 25
ps -eo pid,etime,args | grep h9h_build | grep -v grep | head -2
grep -v '^$' $REP/mirror_build.log 2>/dev/null | tail -12
