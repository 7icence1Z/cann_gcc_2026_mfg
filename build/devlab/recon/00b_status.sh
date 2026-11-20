#!/bin/bash
# 00b —— 迁移后状态核查
set +e
echo "===== /workspace/dsh 是否存在 ====="
if [ -d /workspace/dsh ]; then find /workspace/dsh -maxdepth 2 | sort | head -40; else echo "MISSING"; fi

echo
echo "===== 代理进程 ====="
ps -eo pid,etimes,cmd | grep -E 'agent\.py' | grep -v grep

echo
echo "===== 谁在听 9502 ====="
ss -ltnp 2>/dev/null | grep 9502 || netstat -ltnp 2>/dev/null | grep 9502

echo
echo "===== 文件计数 ====="
for d in bin scripts kernels builds harness logs notes; do
  printf '  %-10s %s files\n' "$d" "$(ls -1 /workspace/dsh/$d 2>/dev/null | wc -l)"
done

echo
echo "===== agent 日志尾部 ====="
tail -5 /workspace/dsh/logs/agent.log 2>/dev/null
