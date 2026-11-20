#!/bin/bash
set +e
REP=/workspace/dsh/reports
[ -f $REP/entry_split.done ] && echo SPLIT_DONE || echo SPLIT_RUNNING
ps -eo pid,etime,args | grep -E 'hzf|driver2' | grep -v grep | head -3
echo "===== log tail ====="
tail -22 $REP/entry_split.log 2>/dev/null
echo "===== tsv ====="
cat $REP/entry_split.tsv 2>/dev/null
