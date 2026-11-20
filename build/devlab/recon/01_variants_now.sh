#!/bin/bash
echo "=== USTC/UTC now ==="
date -u
echo
echo "=== /workspace/dsh 顶层 ==="
ls -la /workspace/dsh 2>/dev/null
echo
echo "=== /workspace/dsh/variants ==="
if [ -d /workspace/dsh/variants ]; then
  ls -la /workspace/dsh/variants
  echo "--- 每个变体的 src 是否已到 ---"
  for d in /workspace/dsh/variants/*/ ; do
    [ -d "$d" ] || continue
    echo "[$d]"
    ls -la "$d" 2>/dev/null
    if [ -f "$d/src/op_kernel/radius.cpp" ]; then
      md5sum "$d/src/op_kernel/radius.cpp"
      wc -c "$d/src/op_kernel/radius.cpp"
    else
      echo "  (no src/op_kernel/radius.cpp)"
    fi
  done
else
  echo "NO variants DIR"
fi
echo
echo "=== /workspace/dsh/builds ==="
ls -la /workspace/dsh/builds 2>/dev/null
echo
echo "=== /workspace/dsh/notes ==="
ls -la /workspace/dsh/notes 2>/dev/null
echo
echo "=== 最近改动过的文件（/workspace/dsh 下，15 分钟内） ==="
find /workspace/dsh -mmin -15 -type f 2>/dev/null
echo
echo "=== 目标 md5 对照 ==="
echo "v373-ntab  kernel md5 期望 7CB9B829557423C8F0D011D845853ACA"
echo "v376-tailfill kernel md5 期望 (本地重算)"
echo "v377-x0cut kernel md5 期望 708C2CC809A30765DEEBCF189F8040C2"
