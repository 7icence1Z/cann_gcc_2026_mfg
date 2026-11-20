#!/bin/bash
set +e
REP=/workspace/dsh/reports
rm -f $REP/l_chain.done
setsid nohup bash /workspace/dsh/scripts/h9l_chain.sh > $REP/l_chain.nohup 2>&1 < /dev/null &
sleep 6
ps -eo pid,etime,args | grep h9l_chain | grep -v grep | head -2
echo OK
