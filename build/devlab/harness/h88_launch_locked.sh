#!/bin/bash
# h88 — launch the locked A/B detached (each launch is seconds but the whole matrix is minutes).
set +e
REP=/workspace/dsh/reports
mkdir -p $REP
rm -f $REP/ab377r2.done $REP/ab377r2.tsv
setsid nohup bash /workspace/dsh/scripts/h87_ab4_locked.sh > $REP/ab377r2.nohup 2>&1 < /dev/null &
sleep 5
ps -ef | grep h87_ab4 | grep -v grep | head -2
echo '--- lock ---'
ls -d /workspace/dsh/npu.lock 2>/dev/null && cat /workspace/dsh/npu.lock/owner 2>/dev/null
echo
echo '--- progress ---'
head -8 $REP/ab377r2.progress 2>/dev/null
echo
echo '--- who else holds the device (they may not obey the lock yet) ---'
ps -ef | grep -E 'driver|sweep' | grep -v grep | grep -v h87_ab4 | head -6
