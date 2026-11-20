#!/bin/bash
# 00c —— 偷看 harness subagent 在远端的产出（只读）
set +e
echo "===== /workspace/dsh 最近 45 分钟的产物 ====="
find /workspace/dsh -type f -newermt '-45 minutes' -printf '%TY-%Tm-%Td %TH:%TM  %8s  %p\n' 2>/dev/null | sort | tail -50

echo
echo "===== 名字里带 radius / repro / prologue / main 的文件 ====="
find /workspace/dsh -type f \( -name '*radius*' -o -name '*repro*' -o -name '*prologue*' -o -name 'main*' \) -printf '%8s  %p\n' 2>/dev/null | sort -k2 | head -30

echo
echo "===== 每个 .log 的尾部（最多 12 行）====="
for L in $(find /workspace/dsh -type f -name '*.log' -newermt '-45 minutes' 2>/dev/null | head -8); do
  echo "----- $L -----"
  tail -12 "$L"
  echo
done
