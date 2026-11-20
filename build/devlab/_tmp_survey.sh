#!/bin/bash
set +e
echo "===== host ====="
hostname
echo "===== /workspace/dsh ====="
ls /workspace/dsh 2>&1
echo "===== bin ====="
ls /workspace/dsh/bin 2>&1 | head -20
echo "===== toolchain ====="
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export PATH=/usr/local/Ascend/cann-9.2.1/aarch64-linux/bin:/usr/local/Ascend/cann-9.2.1/aarch64-linux/compiler/bin:$PATH
which bisheng ccec msopgen atc 2>&1
bisheng --version 2>&1 | head -3
echo "===== Ascend root ====="
ls /usr/local/Ascend/ 2>&1
echo "===== npu ====="
ls /dev/davinci* 2>&1
echo "===== builds 目录（上一轮产物） ====="
ls /workspace/dsh/builds 2>&1 | head -20
echo "===== kernels 目录 ====="
ls /workspace/dsh/kernels 2>&1 | head -20
echo "===== 磁盘 ====="
df -h /workspace 2>&1 | tail -2
