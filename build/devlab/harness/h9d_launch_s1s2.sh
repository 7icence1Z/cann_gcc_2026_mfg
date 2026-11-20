#!/bin/bash
set +e
REP=/workspace/dsh/reports
rm -f $REP/s1s2.done
setsid nohup bash /workspace/dsh/scripts/h9c_s1s2.sh > $REP/s1s2.nohup 2>&1 < /dev/null &
sleep 40
echo '--- alive? ---'
ps -eo pid,etime,args | grep -E 'h9c_s1s2|driver2' | grep -v grep | head -3
echo '--- log ---'
tail -20 $REP/s1s2.log 2>/dev/null
