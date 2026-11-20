#!/bin/bash
# c2 — kick the sequential build of wv1 + wvoff, detached
set +e
S=/workspace/dsh/c2
mkdir -p $S/logs
rm -f $S/build_all.done $S/logs/build_all.progress
cd $S
export NAMES="wv1 wvoff"
setsid nohup bash /workspace/dsh/scripts/c2_build2.sh > $S/logs/nohup_build2.log 2>&1 < /dev/null &
echo "build launched pid=$!"
sleep 8
tail -3 $S/logs/build_all.progress 2>&1
ls -l /workspace/dsh/variants/wv1/pkg.tar.gz /workspace/dsh/variants/wvoff/pkg.tar.gz
