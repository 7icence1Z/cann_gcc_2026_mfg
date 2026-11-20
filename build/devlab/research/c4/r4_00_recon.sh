#!/bin/bash
# r4_00 — c4 调研：远端容器现状侦察（只读；不改任何别人的目录）
set +e
echo "===== 0. who/where ====="
hostname 2>/dev/null | head -1
ls -d /workspace/dsh 2>&1
echo
echo "===== 1. /workspace/dsh ====="
ls -la /workspace/dsh 2>&1 | head -30
echo
echo "===== 2. scripts (别人已放了什么) ====="
ls -la /workspace/dsh/scripts 2>&1 | tail -25
echo
echo "===== 3. builds ====="
ls -la /workspace/dsh/builds 2>&1 | head -20
echo
echo "===== 4. harness ====="
ls -la /workspace/dsh/harness 2>&1 | head -30
echo
echo "===== 5. 已装好的 custom op / aclnn header ====="
find /workspace/dsh/builds -maxdepth 5 -name 'set_env.bash' 2>/dev/null | head
find /workspace/dsh/builds -maxdepth 5 -name 'libcust_opapi.so' 2>/dev/null | head
find /workspace/dsh/builds -maxdepth 6 -name 'aclnn_*.h' 2>/dev/null | head
echo
echo "===== 6. 现成的 driver 二进制 ====="
find /workspace/dsh -maxdepth 4 -name 'driver' -type f 2>/dev/null | head
echo
echo "===== 7. npu-smi ====="
npu-smi info 2>&1 | head -10
echo
echo "===== 8. tools ====="
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
for t in msopgen opc atc bisheng ascendc g++ python3; do printf '  %-10s %s\n' $t "$(command -v $t || echo -)"; done
echo
echo "===== 9. notes ====="
ls -la /workspace/dsh/notes 2>&1 | head -20
echo "----- rc=0 -----"
