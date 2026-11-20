#!/bin/bash
set +e
REP=/workspace/dsh/reports
setsid nohup bash /workspace/dsh/scripts/h9e_tax.sh > $REP/e1e2.nohup 2>&1 < /dev/null &
sleep 30
ps -eo pid,etime,args | grep -E 'h9e_tax' | grep -v grep | head -2
tail -12 $REP/e1e2.log 2>/dev/null
