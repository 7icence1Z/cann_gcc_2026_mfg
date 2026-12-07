#!/bin/bash
# c3 W 削减 · 第二轮：把「GridScan 返回 false 之前那段 106 µs」定位到具体语句
#   p1 = 进 RadiusGridScan 即 return true          （沿用）
#   p2 = 造表后（L1142 前）即 return true            （沿用）⇒ p2-p1 = 序言 + 8 点探针 + 造表
#   p3 = 每 chunk 扫完、空槽收尾前 continue           （沿用）
#   p4 = Process 第一行 return                       （沿用）= 地板
#   q1b = 进 RadiusVecGateScanHalf 即 return         （沿用）⇒ q1b-p1 = GridScan 全程（含 return false 前的一切）
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py
rx () {  # $1=pk $2=fx $3=b $4=procs
  local I2=$R/pinstall/$1/vendors/custom
  export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I2
  export RADIUS_RDIM=$3
  for i in $(seq 1 $4); do
    line=$(timeout 300 $R/driver3 $R/fx_$2 10 2>&1 | grep -m1 '^TIMING')
    echo "  $1 $2 b=$3 p$i $line"
  done
}
for fx in wA wB; do
  echo "=== $fx @20 分段 ==="
  rx p4  $fx 20 3
  rx p1  $fx 20 3
  rx p2  $fx 20 3
  rx p3  $fx 20 3
  rx q1b $fx 20 3
done
echo "== C3W2 DONE =="
