#!/bin/bash
set +e
REP=/workspace/dsh/reports
echo "C1PIN $([ -f $REP/c1pin.done ] && echo DONE || echo RUNNING)"
tail -14 $REP/c1pin.log 2>/dev/null
echo "--- tsv ---"; cat $REP/c1pin.tsv 2>/dev/null
echo "--- procs ---"; ps -eo pid,etime,args | grep -E 'driver2|npu_acquire|hzl' | grep -v grep | head -4
