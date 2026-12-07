#!/bin/bash
R=/workspace/run_9502
rm -f $R/logs/build_p1v2658q2x.done
nohup bash -c "bash $R/build.sh $R/src2658q2x p1v2658q2x > $R/logs/mk2658.out 2>&1" > $R/logs/mk2658.run 2>&1 &
echo launched
