#!/bin/bash
# p1_recon — v435-pretable 前置侦察：tiling 容量到底由谁定
set +e
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
echo "===== 0. host / dirs ====="
ls -d /workspace/dsh 2>/dev/null
ls -lt /workspace/dsh/variants 2>/dev/null | head -12
echo "--- v431* ---"
ls -d /workspace/dsh/variants/*431* 2>/dev/null
ls -l /workspace/dsh/variants/v431-pairnb 2>/dev/null
ls -l /workspace/dsh/variants/v431-pairnb/src/op_host /workspace/dsh/variants/v431-pairnb/src/op_kernel 2>/dev/null

echo
echo "===== 1. TilingData 类定义在哪 ====="
grep -rln "class TilingData" $AH/include 2>/dev/null | head -10
grep -rln "GetCapacity" $AH/include 2>/dev/null | head -20

echo
echo "===== 2. GetCapacity / SetDataSize / capacity_ 的实现 ====="
for f in $(grep -rln "GetCapacity" $AH/include 2>/dev/null | head -5); do
  echo "--- ${f#$AH/}"
  grep -n "GetCapacity\|SetDataSize\|capacity\|GetDataSize" "$f" | head -20
done

echo
echo "===== 3. 容量从哪来（kDefaultTilingDataSize / TILING_DATA_SIZE / tilingDataSize）====="
grep -rn "kDefaultTilingDataSize\|TILING_DATA_SIZE\|SetCapacity\|tiling_data_size" $AH/include 2>/dev/null | head -30

echo
echo "===== 4. 已建变体的 proj 里生成的 tiling 相关性 ====="
for p in /workspace/dsh/variants/v431-pairnb /workspace/dsh/variants/v373-ntab; do
  echo "--- $p/proj"
  find $p/proj -maxdepth 3 -type f -name '*.h' 2>/dev/null | grep -i tiling | head -5
  grep -rn "TILING_DATA_SIZE\|GetCapacity\|SetDataSize" $p/proj/op_host 2>/dev/null | head -10
  find $p/proj -maxdepth 2 -type d | head -12
done

echo
echo "===== 5. op_host CMakeLists（生成物从哪来）====="
cat $AH/../*/include 2>/dev/null | head -0
sed -n '1,40p' /workspace/dsh/variants/v431-pairnb/proj/op_host/CMakeLists.txt 2>/dev/null

echo
echo "===== 6. h70 / 驱动脚本现状 ====="
ls /workspace/dsh/scripts 2>/dev/null | head -60
echo "--- reports ---"
ls -lt /workspace/dsh/reports 2>/dev/null | head -10
echo "=== p1 done ==="
