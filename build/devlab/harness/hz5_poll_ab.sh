#!/bin/bash
# hz5 — poll the c3pack A/B chain.
set +e
REP=/workspace/dsh/reports
echo "===== state ====="
[ -f $REP/c3pack_ab.done ] && echo DONE || echo RUNNING
ps -eo pid,etime,args | grep -E 'hz3_ab|driver2|oracle4' | grep -v grep | head -4
echo "===== log tail ====="
tail -40 $REP/c3pack_ab.log 2>/dev/null
echo "===== nohup tail ====="
tail -5 $REP/c3pack.nohup 2>/dev/null
echo "===== tsv rows ====="
wc -l $REP/c3pack_ab.tsv 2>/dev/null
