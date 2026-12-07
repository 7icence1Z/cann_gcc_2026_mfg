#!/bin/bash
# 远端健康 + 卡死排查
echo "== date"; date
echo "== driver/vec procs"; ps -eo pid,etime,stat,rss,cmd 2>/dev/null | grep -E 'driver3|c3vec' | grep -v grep
echo "== npu-smi"; npu-smi info 2>&1 | sed -n '1,40p'
echo "== dmesg tail"; dmesg 2>/dev/null | grep -iE 'aicore|aclnn|error|timeout' | sed -n '$!d;p' | tail -5
echo "== progress"; grep . /workspace/run_9502/logs/c3ab/vec.progress 2>/dev/null | tail -8
