#!/bin/bash
set +e
REP=/workspace/dsh/reports
rm -f $REP/ab377r3.done $REP/ab377r3.tsv
setsid nohup bash /workspace/dsh/scripts/h89_ab3arm.sh > $REP/ab377r3.nohup 2>&1 < /dev/null &
sleep 8
ps -ef | grep h89_ab3arm | grep -v grep | head -2
echo '--- lock ---'
cat /workspace/dsh/npu.lock/owner 2>/dev/null
echo
echo '--- progress ---'
head -6 $REP/ab377r3.progress 2>/dev/null
echo
echo '--- v376 identity (must differ from v373/v377) ---'
for V in v373-ntab v377-x0cut v376-tailfill; do
  echo "$V pkg=$(cut -d' ' -f1 /workspace/dsh/variants/$V/MD5.txt) ko=$(md5sum /workspace/dsh/variants/$V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | cut -c1-8 | tr '\n' ',')"
done
