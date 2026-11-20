#!/bin/bash
# r6_00 — c6 调研：远端容器现状侦察（只读）
set +e
echo "===== 1. /workspace/dsh ====="
ls -la /workspace/dsh 2>&1 | head -40
echo
echo "===== 2. builds ====="
ls -la /workspace/dsh/builds 2>&1 | head -20
echo
echo "===== 3. harness dir ====="
ls -la /workspace/dsh/harness 2>&1 | head -40
echo
echo "===== 4. 已装好的 custom op? ====="
find /workspace/dsh/builds -maxdepth 4 -name 'set_env.bash' 2>/dev/null | head
find /workspace/dsh/builds -maxdepth 5 -name 'libcust_opapi.so' 2>/dev/null | head
echo
echo "===== 5. notes ====="
ls -la /workspace/dsh/notes 2>&1 | head -20
echo
echo "===== 6. npu-smi ====="
npu-smi info 2>&1 | head -12
echo
echo "===== 7. ascendc / msopgen ====="
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
for t in msopgen opc atc bisheng ascendc; do printf '  %-10s %s\n' $t "$(command -v $t || echo -)"; done
echo
echo "===== 8. kernel direct-run tools? ====="
ls /usr/local/Ascend/cann-9.2.1/aarch64-linux/tools 2>&1 | head -20
echo "----- rc=0 -----"
