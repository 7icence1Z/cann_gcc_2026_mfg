#!/bin/bash
# 6.7 µs 地板的构成：空核探针 × 块数 7 档
#   p4b = `radius()` 第一行 return（不做 tiling 搬运）
#   p4  = `Process()` 第一行 return（已做 KERNEL_TASK_TYPE + REGISTER_TILING + GET_TILING_DATA + Init + SetTiling）
#   ⇒ min 随 b 线性时：p4 的截距/斜率 = 地板；p4 − p4b = tiling 那条链的单价（每块）。
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py
cp $R/vsrc/p4b.cpp $R/proj_qq/op_kernel/radius.cpp
bash $R/build_priv.sh p4b bg | grep -E 'build rc=|install rc=|BUILD DONE|error:' | head -6
echo "  p4b inst_md5=$(cat $R/pinstall/p4b/kernel_md5.txt 2>/dev/null | cut -c1-16)"
rx () {   # $1=pk $2=b
  local I2=$R/pinstall/$1/vendors/custom
  export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I2
  export RADIUS_RDIM=$2
  for i in 1 2 3 4 5; do
    line=$(timeout 300 $R/driver3 $R/fx_c1n1024 20 2>&1 | grep -m1 '^TIMING')
    echo "  $1 b=$2 p$i $line"
  done
}
for b in 1 2 4 8 12 20 40; do
  echo "=== b=$b ==="
  rx p4b $b
  rx p4  $b
done
echo "== FLOORB DONE =="
