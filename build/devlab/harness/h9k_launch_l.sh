#!/bin/bash
set +e
REP=/workspace/dsh/reports
rm -f $REP/l_mirror.done
setsid nohup bash /workspace/dsh/scripts/h9j_l_mirror.sh > $REP/l_mirror.nohup 2>&1 < /dev/null &
sleep 8
ps -eo pid,etime,args | grep h9j_l_mirror | grep -v grep | head -2
echo '--- build log tail ---'
grep -v '^$' $REP/mirror_build.log 2>/dev/null | tail -16
