#!/usr/bin/env bash
# 环境体检第一棒：把"这台机器能不能编我们的 4 文件包"一次问清。
# CANNLab 实测坐标（refs: D:\cann2026\CANNJudge-总库\05-真机与W15-20261019）：
#   CANN 在 /home/developer/Ascend（不是 /usr/local/Ascend）；镜像号在 /home/developer/image-version.txt
#   CPU 实例无 NPU（npu-smi 缺失正常）；NPU 实例为 1*910B3 / a2 / cann_9_0_0-py3.11-a2-arm
# 用法：bash harness/env_dump.sh
# 产物：logs/env_dump.log（贴回来即可）
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
OUT="$ROOT/logs"; mkdir -p "$OUT"
LOG="$OUT/env_dump.log"; : > "$LOG"

run() { echo "--- \$ $1" >> "$LOG"; bash -c "$1" >> "$LOG" 2>&1; echo "  [rc=$?]" >> "$LOG"; }

{
  echo "########## RADIUS ENV DUMP ##########"
  echo "boot_utc=$(date -u +%FT%TZ)  local=$(date)"
  echo "HOME=$HOME  PWD=$(pwd)"
} >> "$LOG"

echo "=== 1. 机器 / 镜像 ===" >> "$LOG"
run "uname -a; nproc; free -g | head -2; df -h /mnt/workspace 2>/dev/null | tail -1"
run "cat /home/developer/image-version.txt 2>/dev/null | head -10"

echo "=== 2. 昇腾 toolchain ===" >> "$LOG"
ls -d /home/developer/Ascend >/dev/null 2>&1 && echo "FOUND_DIR=/home/developer/Ascend" >> "$LOG"
for se in /home/developer/Ascend/ascend-toolkit/set_env.sh \
          /usr/local/Ascend/ascend-toolkit/set_env.sh \
          "$HOME/Ascend/ascend-toolkit/set_env.sh"; do
  [ -f "$se" ] && echo "FOUND_SET_ENV=$se" >> "$LOG"
done
run "cat /home/developer/Ascend/ascend-toolkit/latest/version.cfg 2>/dev/null | head -8"
run "ls /home/developer/Ascend/ascend-toolkit/latest 2>/dev/null | head -20"
run "source /home/developer/Ascend/ascend-toolkit/set_env.sh 2>/dev/null || source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null; echo ASCEND_HOME_PATH=\${ASCEND_HOME_PATH:-<unset>}"
run "command -v ccec bisheng cmake python3 npu-smi msopgen msopprof g++ 2>&1"
run "cmake --version 2>&1 | head -1; g++ --version 2>&1 | head -1"
run "npu-smi info 2>&1 | head -20"

echo "=== 3. ASC cmake 包（find_package(ASC) 靠它）===" >> "$LOG"
run "timeout 120 find /home/developer/Ascend -maxdepth 9 -name 'ASCConfig.cmake' 2>/dev/null | head"
run "timeout 120 find /home/developer/Ascend -maxdepth 9 -name 'npu_op_package*.cmake' 2>/dev/null | head -3"
run "timeout 120 find /home/developer/Ascend -maxdepth 10 -name 'tikicpulib.h' 2>/dev/null | head"

echo "=== 4. 仿真器（CPU 环境最值钱的能力）===" >> "$LOG"
run "ls \${ASCEND_HOME_PATH:-/home/developer/Ascend/ascend-toolkit/latest}/tools 2>/dev/null | head -20"
run "ls \${ASCEND_HOME_PATH:-/home/developer/Ascend/ascend-toolkit/latest}/tools/simulator 2>/dev/null | head"
run "ls \${ASCEND_HOME_PATH:-/home/developer/Ascend/ascend-toolkit/latest}/tools/simulator/*/lib/*.so 2>/dev/null | head -5"
run "msopprof --version 2>&1 | head -3"

echo "=== 5. python / gtest ===" >> "$LOG"
run "python3 -V; python3 -c 'import numpy,sys; print(\"numpy\", numpy.__version__)' 2>&1"
run "ls -l /usr/include/gtest/gtest.h 2>&1 | head -2"

echo "=== 6. 我们的包 ===" >> "$LOG"
run "find $ROOT/code -maxdepth 2 | sort"

echo "ENV_DUMP_DONE" >> "$LOG"
echo "ENV_DUMP_DONE -> $LOG"
