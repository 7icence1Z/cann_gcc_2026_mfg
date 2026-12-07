#!/bin/bash
# msprof_poll.sh <var_dir>
set +e
V=${1:-/workspace/msprof/v2323}
if [ -f $V/logs/build.done ]; then echo "DONE"; else echo "RUNNING"; fi
ps -ef | grep -E 'build\.sh|bisheng|ccec|cmake|make' | grep -v grep | head -4
tail -6 $V/logs/build.log 2>/dev/null
grep -nE 'error:|Error [0-9]|undefined reference|No such file' $V/logs/build.log 2>/dev/null | head -10
find $V/proj -name 'custom_opp_*.run' 2>/dev/null
grep BUILD_RC $V/logs/build.log 2>/dev/null
