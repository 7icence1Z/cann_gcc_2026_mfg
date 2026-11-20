#!/bin/bash
# 后台跑配对（网关对长请求会 504，所以 detach + 轮询）。
set +e
mkdir -p /workspace/dsh/ab/logs
S=/workspace/dsh/scripts/paired.sh
setsid bash $S > /workspace/dsh/ab/logs/paired.log 2>&1 &
sleep 2
echo "LAUNCHED"
pgrep -a -f "paired.sh" | head -3
