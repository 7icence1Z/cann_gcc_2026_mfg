#!/bin/bash
for RR in 0.1 0.126 2.0; do
  bash /workspace/run_9502/c6_candonly.sh 2048 32 512 $RR 1
  bash /workspace/run_9502/c6_candonly.sh 2048 16 512 $RR 1
done
