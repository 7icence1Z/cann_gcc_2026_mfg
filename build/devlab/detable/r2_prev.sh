#!/bin/bash
# r2 — remote state recon: variants, installs, bin scripts, npu lock.
set +e
S=/workspace/dsh/bin
echo "=== variants ==="
ls -d /workspace/dsh/variants/* 2>/dev/null
echo
echo "=== install libs present ==="
for v in v373-ntab; do
  echo "-- $v"
  ls /workspace/dsh/variants/$v/install/vendors/customize/op_api/lib 2>/dev/null | head -5
  cat /workspace/dsh/variants/$v/MD5.txt 2>/dev/null
done
echo
echo "=== bin ==="
ls $S | head -50
echo
echo "=== npu.sh ==="
cat $S/npu.sh
echo
echo "=== oracle4.py head ==="
head -35 $S/oracle4.py
echo
echo "=== driver2 source head ==="
head -30 $S/driver2.cpp 2>/dev/null
echo
echo "=== locks ==="
ls -la /workspace/dsh/locks 2>/dev/null
cat /workspace/dsh/locks/*.info 2>/dev/null | head
echo "=== load ==="
uptime
