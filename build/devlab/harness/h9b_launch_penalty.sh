#!/bin/bash
set +e
REP=/workspace/dsh/reports
rm -f $REP/penalty.done
setsid nohup bash /workspace/dsh/scripts/h9a_penalty.sh > $REP/penalty.nohup 2>&1 < /dev/null &
sleep 45
echo '--- running? ---'
ps -eo pid,etime,args | grep -E 'h9a_penalty|driver2' | grep -v grep | head -3
echo '--- log so far ---'
cat $REP/penalty.log 2>/dev/null | tail -20
