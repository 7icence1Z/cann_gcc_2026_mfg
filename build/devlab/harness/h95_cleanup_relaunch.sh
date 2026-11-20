#!/bin/bash
# h95 — kill the wedged 3-arm run (its n=8192 data is already captured), reclaim the lock,
#       check device health, then relaunch the v378 A/B with the P0 byte verdict first.
set +e
REP=/workspace/dsh/reports
echo '===== 1. stop the wedged r3 run ====='
grep -E 'G=C|v373-ntab rc' $REP/ab377r3.progress | tail -2
pkill -f h89_ab3arm.sh
pkill -f 'driver2 3720'
sleep 2
ps -eo pid,etime,args | grep -E 'h89_ab3arm|driver2' | grep -v grep | head -3
echo
echo '===== 2. reclaim the lock ====='
echo "stale owner: $(cat /workspace/dsh/npu.lock/owner 2>/dev/null)"
rm -rf /workspace/dsh/npu.lock
mkdir -p /workspace/dsh/npu.lock && echo "reclaimed|$(date +%s)|h95" > /workspace/dsh/npu.lock/owner
cat /workspace/dsh/npu.lock/owner
echo
echo '===== 3. device health after the wedge ====='
timeout 30 npu-smi info 2>&1 | sed -n '1,14p'
echo "health_rc=$?"
timeout 20 npu-smi info -t health -i 0 2>&1 | head -12
echo
echo '===== 4. is the h93 that was waiting still alive? ====='
ps -eo pid,etime,args | grep h93_ab_v378 | grep -v grep | head -3
pkill -f h93_ab_v378.sh
sleep 1
echo 'relaunching...'
rm -rf /workspace/dsh/npu.lock
rm -f $REP/ab378.done $REP/ab378.stopped
setsid nohup bash /workspace/dsh/scripts/h93_ab_v378.sh > $REP/ab378.nohup 2>&1 < /dev/null &
sleep 20
echo '--- h93 running ---'
ps -eo pid,etime,args | grep h93_ab_v378 | grep -v grep | head -2
echo '--- progress ---'
head -12 $REP/ab378.progress 2>/dev/null
