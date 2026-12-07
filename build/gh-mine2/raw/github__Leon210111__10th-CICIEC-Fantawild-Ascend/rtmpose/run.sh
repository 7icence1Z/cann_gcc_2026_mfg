#!/bin/bash
# RTMPose Ascend NPU - 一键启动脚本
# 用法: bash run.sh [test|server]

set -e

# 环境初始化
source /usr/local/Ascend/ascend-toolkit/set_env.sh
if [ -f "$HOME/miniconda3/etc/profile.d/conda.sh" ]; then
  source "$HOME/miniconda3/etc/profile.d/conda.sh"
elif [ -f "$HOME/anaconda3/etc/profile.d/conda.sh" ]; then
  source "$HOME/anaconda3/etc/profile.d/conda.sh"
else
  echo "[ERROR] conda.sh not found. Please check your Conda installation path."
  exit 1
fi
conda activate rtmpose

MODE=${1:-test}

case $MODE in
  test)
    echo "[INFO] Running image inference test..."
    python test_engines_image.py
    ;;
  thresh)
    echo "[INFO] Running RTMDet threshold comparison..."
    python test_rtmdet_thresh.py
    ;;
  server)
    echo "[INFO] Starting inference server..."
    python main.py
    ;;
  *)
    echo "Usage: bash run.sh [test|thresh|server]"
    exit 1
    ;;
esac
