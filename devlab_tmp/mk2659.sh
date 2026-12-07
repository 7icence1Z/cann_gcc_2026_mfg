#!/bin/bash
R=/workspace/run_9502
rm -f $R/logs/build_p1v2659qtail.done
nohup bash -c "bash $R/build.sh $R/src2659 p1v2659qtail > $R/logs/mk2659.out 2>&1" > $R/logs/mk2659.run 2>&1 &
echo launched
