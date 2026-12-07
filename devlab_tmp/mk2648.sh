#!/bin/bash
R=/workspace/run_9502
rm -f $R/logs/build_p1v2648entry.done $R/logs/build_p1v2648wb.done
nohup bash -c "bash $R/build.sh $R/src2648entry p1v2648entry > /dev/null 2>&1; bash $R/build.sh $R/src2648wb p1v2648wb > /dev/null 2>&1" > $R/logs/mk2648.run 2>&1 &
echo launched
