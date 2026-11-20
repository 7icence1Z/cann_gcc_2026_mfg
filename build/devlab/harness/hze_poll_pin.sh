#!/bin/bash
set +e
REP=/workspace/dsh/reports
echo "PIN20 $([ -f $REP/pin20.done ] && echo DONE || echo RUNNING)"
tail -6 $REP/pin20.log 2>/dev/null
echo "--- npu procs ---"; ps -eo pid,etime,args | grep -E 'driver2|npu_acquire' | grep -v grep | head -3
