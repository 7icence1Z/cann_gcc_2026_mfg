#!/bin/bash
# h94 — install v378-p6tail, print identity, then launch the big A/B detached
#       (it blocks on the NPU lock until the 3-arm run releases it).
set +e
REP=/workspace/dsh/reports
V=/workspace/dsh/variants/v378-p6tail
echo '########## install v378-p6tail ##########'
bash /workspace/dsh/scripts/h64_install.sh $V 2>&1 | grep -E 'install rc|\.so$|Radius_|MISSING|SUCCESS'
echo
echo '########## identity ##########'
echo "pkg md5 = $(cut -d' ' -f1 $V/MD5.txt)"
md5sum $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null
echo
echo '########## launch A/B ##########'
mkdir -p $REP
rm -f $REP/ab378.done $REP/ab378.tsv
setsid nohup bash /workspace/dsh/scripts/h93_ab_v378.sh > $REP/ab378.nohup 2>&1 < /dev/null &
sleep 6
ps -ef | grep -E 'h93_ab_v378' | grep -v grep | head -2
echo '--- lock owner (may still be the 3-arm run) ---'
cat /workspace/dsh/npu.lock/owner 2>/dev/null
echo
echo '--- r3 state ---'
ls $REP/ab377r3.done 2>/dev/null && echo 'r3 DONE' || echo 'r3 running (v378 will wait)'
