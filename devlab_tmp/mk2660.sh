#!/bin/bash
R=/workspace/run_9502
rm -f $R/logs/build_p1v2660qhoist.done
nohup bash -c "bash $R/build.sh $R/src2660 p1v2660qhoist > $R/logs/mk2660.out 2>&1" > $R/logs/mk2660.run 2>&1 &
echo launched
