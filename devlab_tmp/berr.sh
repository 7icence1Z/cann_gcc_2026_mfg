#!/bin/bash
S=$1
T=$2
cd /workspace/run_9502
bash build.sh "$S" "$T" > /tmp/berr_$T.log 2>&1
echo "rc=$?"
grep -n -E "error:|Error|error" /tmp/berr_$T.log | head -30
