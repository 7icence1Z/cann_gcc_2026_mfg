#!/bin/bash
set +e
REP=/workspace/dsh/reports
rm -f $REP/ab378s.done $REP/ab378s.tsv
setsid nohup bash /workspace/dsh/scripts/h96_ab_v378_sparse.sh > $REP/ab378s.nohup 2>&1 < /dev/null &
sleep 5
ps -eo pid,etime,args | grep h96_ab_v378 | grep -v grep | head -2
echo '--- lock ---'
cat /workspace/dsh/npu.lock/owner 2>/dev/null || echo free
echo '--- ab378 state ---'
ls $REP/ab378.done 2>/dev/null && echo DONE || echo 'still running -> h96 waits'
