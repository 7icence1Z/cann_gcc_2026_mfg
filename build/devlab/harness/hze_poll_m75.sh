#!/bin/bash
set +e
REP=/workspace/dsh/reports
echo "M75 $([ -f $REP/m75.done ] && echo DONE || echo RUNNING)"
tail -8 $REP/m75.log 2>/dev/null
echo "--- tsv ---"; cat $REP/m75.tsv 2>/dev/null
echo "--- lock ---"; ps -eo pid,etime,args | grep -E 'npu_acquire|driver2|hzj' | grep -v grep | head -4
