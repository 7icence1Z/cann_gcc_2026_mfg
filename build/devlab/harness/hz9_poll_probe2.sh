#!/bin/bash
# hz9 — poll hz7.
set +e
REP=/workspace/dsh/reports
echo "===== state ====="
[ -f $REP/probe2.done ] && echo DONE || echo RUNNING
ps -eo pid,etime,args | grep -E 'hz7|driver2|oracle4' | grep -v grep | head -3
echo "===== log tail ====="
tail -50 $REP/probe2.log 2>/dev/null
echo "===== rows ====="
wc -l $REP/probe2_tab.tsv $REP/probe2_abg.tsv 2>/dev/null
