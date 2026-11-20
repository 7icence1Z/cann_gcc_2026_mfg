#!/bin/bash
S=/workspace/dsh/c2
mkdir -p $S/logs
rm -f $S/s3ph.done
setsid nohup bash /workspace/dsh/scripts/c2_s3ph.sh > $S/logs/s3ph.out 2>&1 &
echo kicked pid=$!
sleep 12
cat $S/logs/s3ph.out
