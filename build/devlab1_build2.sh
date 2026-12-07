#!/bin/bash
set +e
L=/workspace/devlab1/logs/build_$2.log
: > $L
bash /workspace/run_9502/build.sh $1 $2 >> $L 2>&1
echo "build_rc=$?" >> $L
