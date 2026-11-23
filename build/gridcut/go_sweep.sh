#!/bin/bash
cd /workspace/dsh/wr/ab
mkdir -p logs_ub
nohup bash /workspace/dsh/wr/ab/sweep_run.sh > /workspace/dsh/wr/ab/logs_ub/sweep_run.out 2>&1 &
echo "launched pid $!"