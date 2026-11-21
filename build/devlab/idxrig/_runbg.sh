#!/bin/bash
rm -f /workspace/dsh/harness/idxrig/run.done
setsid nohup env ROUNDS=2 REPS=5 bash /workspace/dsh/scripts/_idxrig_run.sh \
  > /workspace/dsh/harness/idxrig/bg.log 2>&1 &
echo launched
