#!/bin/bash
# r10 — 逐字调研 `Gather` 在 dav_c220 上的偏移口径：是否有「元素域 offset」变体 / GatherOffsetParams。
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "########## 1) 所有 gather 相关头文件 ##########"
find $AH/asc/include -iname '*gather*' | sort | xargs -r ls -l | awk '{print $5, $9}'
echo
for F in $(find $AH/asc/include -iname '*gather*' | sort); do
  echo "########## FILE: $F ##########"
  echo "----- 所有含 Gather 的声明/定义行（带行号） -----"
  grep -n 'Gather' "$F" | head -80
  echo "----- GatherOffsetParams / Offset / dav_c220 / v220 / byte 相关 -----"
  grep -n -iE 'struct .*OffsetParams|srcOffsetUnit|offsetUnit|dav_c220|__CCE_AICORE__|byteOffset|elemOffset' "$F" | head -40
  echo
done
