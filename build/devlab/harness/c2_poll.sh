#!/bin/bash
set +e
S=/workspace/dsh/c2
echo "--- done? ---"; ls -l $S/sweep.done 2>&1
echo "--- nohup log ---"; tail -30 $S/logs/nohup_sweep.log 2>&1
echo "--- progress ---"; tail -12 $S/logs/sweep.progress 2>&1
echo "--- tsv ---"; cat $S/sweep.tsv 2>&1
echo "--- procs ---"; ps -eo pid,etime,cmd | grep -E 'c2_sweep|driver3|oracle_c2' | grep -v grep
