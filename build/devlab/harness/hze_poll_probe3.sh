#!/bin/bash
set +e
REP=/workspace/dsh/reports
[ -f $REP/probe3.done ] && echo MEASURE_DONE || echo MEASURE_RUNNING
ps -eo pid,etime,args | grep -E 'hzd|driver2|oracle4' | grep -v grep | head -3
echo "===== log tail ====="
tail -26 $REP/probe3.log 2>/dev/null
echo "===== rows: $(wc -l < $REP/probe3.tsv 2>/dev/null) ====="
head -3 $REP/probe3.tsv 2>/dev/null
