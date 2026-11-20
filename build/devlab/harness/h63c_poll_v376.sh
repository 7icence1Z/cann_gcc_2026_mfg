#!/bin/bash
# h63 — poll a detached build started by h61.
set +e
V=${1:-/workspace/dsh/variants/v376-tailfill}
echo "===== build state ====="
if [ -f $V/logs/build.done ]; then echo "DONE"; else echo "RUNNING (or died without touching build.done)"; fi
ps -ef | grep -E 'build\.sh|bisheng|cmake|make' | grep -v grep | head -5
echo "--- build.log tail ---"
tail -25 $V/logs/build.log 2>/dev/null
echo "--- errors ---"
grep -nE 'error:|Error [0-9]|undefined reference|No such file' $V/logs/build.log 2>/dev/null | head -12
echo "--- artifacts ---"
find $V/proj -name 'custom_opp_*.run' 2>/dev/null
grep BUILD_RC $V/logs/build.log 2>/dev/null
