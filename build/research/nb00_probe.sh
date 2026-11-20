#!/bin/bash
set +e
echo "== date =="; date -u +"%H:%M:%S UTC"; date +"%H:%M:%S %Z"
echo "== npu (timeout 8) =="; timeout 8 npu-smi info 2>&1 | head -14
echo "== lock files =="; ls -la /workspace/dsh/*.lock /workspace/dsh/*lock* /tmp/npu* /workspace/dsh/reports/*.lock 2>&1 | head -20
echo "== bin =="; ls -l /workspace/dsh/bin/driver2 /workspace/dsh/bin/oracle3.py /workspace/dsh/bin/npu.sh 2>&1
echo "== variants =="
for v in v373-ntab v381-nb1024 v381-nb512; do
  echo "-- $v"
  ls /workspace/dsh/variants/$v 2>&1 | head -8
  ls -l /workspace/dsh/variants/$v/install/vendors/customize/op_api/lib/libcust_opapi.so 2>&1
  ls -l /workspace/dsh/variants/$v/MD5.txt 2>&1
done
echo "== running procs =="; ps -eo pid,etime,args 2>/dev/null | grep -E 'driver2|build\.sh|hz|h89|bisheng' | grep -v grep | head -10
echo "== load =="; cat /proc/loadavg
echo "== README head =="; head -30 /workspace/dsh/README 2>&1
echo "== npu.sh =="; head -50 /workspace/dsh/bin/npu.sh 2>&1
echo "== variants dir =="; ls /workspace/dsh/variants 2>&1
