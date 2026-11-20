#!/bin/bash
set +e
for N in v381-nb1024 v381-nb512; do
  V=/workspace/dsh/variants/$N
  echo "########## $N ##########"
  if [ -f $V/logs/build.done ]; then echo "DONE"; else echo "RUNNING"; fi
  grep BUILD_RC $V/logs/build.log 2>/dev/null
  tail -4 $V/logs/build.log 2>/dev/null
  ls -l $V/proj/build_out/custom_opp_*.run 2>/dev/null
  echo "--- errors:"
  grep -nE 'error:|Error [0-9]|undefined reference|No such file' $V/logs/build.log 2>/dev/null | head -6
done
echo "== procs =="; ps -eo pid,etime,args | grep -E 'build\.sh|bisheng|gmake' | grep -v grep | head -6
echo "== load =="; cat /proc/loadavg
echo "== date =="; date -u +%H:%M:%S
