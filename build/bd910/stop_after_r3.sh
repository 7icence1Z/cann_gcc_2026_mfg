#!/bin/bash
# 让正在跑的 ab 阶段**跑完第 3 轮就停**（3 轮 = 第 2 步要求的轮数），然后释放 NPU 锁。
# 为什么不是立刻 pkill：第 3 轮只差几十秒，而 2 轮的 min 不足以给出可引用的读数。
cd /workspace/dsh/wr/ab/bd910 || exit 2
for i in $(seq 1 60) ; do
  if grep -q "r=4 " ab.log 2>/dev/null ; then break ; fi
  sleep 2
done
pkill -TERM -f "bash run.sh ab"
sleep 3
pkill -TERM -f "bd910/run.sh"
pkill -TERM -f driver3
sleep 2
echo "--- tail ---"
tail -6 ab.log
echo "--- procs ---"
pgrep -af "run.sh ab|driver3"
echo "--- npu lock ---"
cat /workspace/dsh/npu.lock/owner 2>/dev/null || echo "npu lock free"
