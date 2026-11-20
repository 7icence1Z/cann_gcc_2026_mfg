#!/bin/bash
# 01 —— DevLab 容器侦察：我们到底能在这里做什么
echo "===== 1. 主机 ====="
uname -a
echo "nproc=$(nproc)  mem=$(free -g | awk 'NR==2{print $2"G total / "$7"G avail"}')"
echo "disk: $(df -h /workspace 2>/dev/null | tail -1)"

echo
echo "===== 2. NPU ====="
if command -v npu-smi >/dev/null 2>&1; then
  npu-smi info 2>&1 | head -22
else
  ls /dev/davinci* 2>&1 | head
fi

echo
echo "===== 3. CANN 安装 ====="
ls -d /usr/local/Ascend/* 2>/dev/null
echo "--- set_env.sh ? ---"
ls /usr/local/Ascend/ascend-toolkit/set_env.sh /usr/local/Ascend/nnal/atb/set_env.sh 2>/dev/null
echo "--- version ---"
cat /usr/local/Ascend/ascend-toolkit/latest/version.cfg 2>/dev/null \
  || cat /usr/local/Ascend/ascend-toolkit/latest/aarch64-linux/ascend_toolkit_install.info 2>/dev/null \
  || echo "(no version file at the usual places)"

echo
echo "===== 4. 编译器 ====="
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
for b in bisheng bishengir-compile ccec ascendc; do
  printf '%-20s %s\n' "$b" "$(command -v $b 2>/dev/null || echo -)"
done
echo "ASCEND_HOME_PATH=$ASCEND_HOME_PATH"
echo "--- bisheng 版本 ---"
bisheng --version 2>&1 | head -5

echo
echo "===== 5. python ====="
python3 -V
python3 -c "import sys;print('prefix',sys.prefix)"

echo
echo "===== 6. 工作目录 ====="
ls -la /workspace | head -20
