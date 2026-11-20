#!/bin/bash
S=/workspace/dsh/c2
mkdir -p $S/logs
rm -f $S/nsweep.done
setsid nohup bash /workspace/dsh/scripts/c2_nsweep.sh > $S/logs/nsweep.out 2>&1 &
echo kicked pid=$!
sleep 20
cat $S/logs/nsweep.out
