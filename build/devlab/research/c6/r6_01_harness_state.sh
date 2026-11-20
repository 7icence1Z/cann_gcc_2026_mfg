#!/bin/bash
# r6_01 — harness 现状（只读；别动别人的目录）
set +e
B=/workspace/dsh/builds/harness-addcustom
echo "===== tree (maxdepth 3) ====="
find $B -maxdepth 3 2>/dev/null | head -60
echo
echo "===== install? ====="
ls -la $B/install/vendors/customize 2>&1 | head -20
echo
echo "===== 最近改动时间 ====="
find /workspace/dsh -newermt '-30 minutes' -type f 2>/dev/null | head -30
echo
echo "===== harness/addcustom ====="
ls -la /workspace/dsh/harness/addcustom 2>&1
echo
echo "===== kernels ====="
find /workspace/dsh/kernels -maxdepth 3 2>/dev/null | head -40
echo "----- rc=0 -----"
