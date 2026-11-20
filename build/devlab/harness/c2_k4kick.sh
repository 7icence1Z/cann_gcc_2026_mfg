#!/bin/bash
S=/workspace/dsh/c2
mkdir -p $S/logs
rm -f $S/s3pk4.done
setsid nohup bash /workspace/dsh/scripts/c2_k4fix.sh > $S/logs/k4.out 2>&1 &
echo kicked pid=$!
sleep 10
cat $S/logs/k4.out
